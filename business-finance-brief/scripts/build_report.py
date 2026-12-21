# -*- coding: utf-8 -*-
"""商业财经简报 · HTML 渲染器

把一份 brief.json（新闻条目 + 关键时点 + 行情数据）渲染成单文件、零外部依赖的
响应式报告，文件名与标题按报告类型自动生成。

用法：
    python build_report.py --data brief.json                      # 按 json 的 mode，缺省日报
    python build_report.py --data brief.json --mode 周报
    python build_report.py --data brief.json --preset recent_2d   # 近一日/近两日/近一周/近一月
    python build_report.py --data brief.json --start 2026-12-01 --end 2026-12-05
    python build_report.py --data brief.json --date 2026-12-10 --out-dir ./out
    python build_report.py --data brief.json --dry                # 只打印规划，不写文件

输出：商业财经简报 {日报|周报|月报|近一日|近两日|近一周|近一月|区间} {统计窗口起始日 yyyyMMdd}.html
（文件名各段之间用空格分隔，不使用下划线）
同时在产物旁写一份同名 .json（便于复现与增量更新），--no-emit-data 可关闭。
默认严格校验（分类白名单、四维必填），--lax 降级为告警。
成功时最后一行打印 REPORT_OK <json>，供调用方校验条目数、分级分布、重复 id 与告警。
"""
import argparse
import datetime
import difflib
import html
import json
import math
import os
import re
import sys

MAX_ITEMS_DEFAULT = 64
CATS = ("宏观政策", "海外市场", "资本市场", "公司动态", "产业科技", "消费地产", "机构观点")

# preset -> 名义检索时效（搜索过滤档位，与实际统计跨度分开）
NOMINAL_FRESHNESS = {
    "today": "d1", "this_week": "d7", "this_month": "d30",
    "recent_1d": "d2", "recent_2d": "d3", "recent_1w": "d8", "recent_1m": "d31",
}

# preset -> (文件名/标题后缀, 副标题前缀, kicker, 关键时点标题)
PRESET_DEF = {
    "today":      ("日报",   "今日",   "Daily Business &amp; Finance Brief",   "今日待发布"),
    "this_week":  ("周报",   "本周",   "Weekly Business &amp; Finance Brief",  "本周日程"),
    "this_month": ("月报",   "当月",   "Monthly Business &amp; Finance Brief", "本月日程"),
    "recent_1d":  ("近一日", "近一日", "Rolling Business &amp; Finance Brief", "后续关注"),
    "recent_2d":  ("近两日", "近两日", "Rolling Business &amp; Finance Brief", "后续关注"),
    "recent_1w":  ("近一周", "近一周", "Rolling Business &amp; Finance Brief", "后续关注"),
    "recent_1m":  ("近一月", "近一月", "Rolling Business &amp; Finance Brief", "后续关注"),
    "custom":     ("区间",   "所选区间", "Rolling Business &amp; Finance Brief", "后续关注"),
}

# 兼容 --mode、json.mode / json.preset 的多种写法
PRESET_ALIAS = {
    "日报": "today", "daily": "today", "d": "today", "日": "today", "today": "today",
    "周报": "this_week", "weekly": "this_week", "w": "this_week", "周": "this_week",
    "本周": "this_week", "this_week": "this_week",
    "月报": "this_month", "monthly": "this_month", "m": "this_month", "月": "this_month",
    "本月": "this_month", "this_month": "this_month",
    "近一日": "recent_1d", "最近一天": "recent_1d", "recent_1d": "recent_1d", "1d": "recent_1d",
    "近两日": "recent_2d", "最近两天": "recent_2d", "recent_2d": "recent_2d", "2d": "recent_2d",
    "近一周": "recent_1w", "最近一周": "recent_1w", "recent_1w": "recent_1w", "1w": "recent_1w",
    "近一月": "recent_1m", "最近一月": "recent_1m", "recent_1m": "recent_1m", "1m": "recent_1m",
}
_WD = "一二三四五六日"
_WS = " \t\r\n\u3000"


# ---------------------------------------------------------------- 参数与窗口
def parse_args():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--data", required=True, help="brief.json 路径")
    ap.add_argument("--mode", default=None, help="日报 / 周报 / 月报，缺省读 json 的 mode")
    ap.add_argument("--preset", default=None,
                    help="today / recent_1d / recent_2d / this_week / recent_1w / this_month / recent_1m")
    ap.add_argument("--start", default=None, help="自定义区间起点 YYYY-MM-DD（配合 --end）")
    ap.add_argument("--end", default=None, help="自定义区间终点 YYYY-MM-DD 或 YYYY-MM-DD HH:MM")
    ap.add_argument("--date", default=None, help="统计基准日 YYYY-MM-DD，缺省读 json 的 as_of 或今天")
    ap.add_argument("--out-dir", default=None, help="输出目录，缺省为当前工作目录")
    ap.add_argument("--dry", action="store_true", help="只打印规划，不写文件")
    ap.add_argument("--lax", action="store_true",
                    help="宽松模式：非法分类归入「其他」、缺评分按 50 分，并输出告警")
    ap.add_argument("--no-emit-data", action="store_true", help="不在产物旁写出同名 .json")
    return ap.parse_args()


def parse_dt(s):
    if not s:
        return None
    s = str(s).strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def cn_date(d, with_weekday=False):
    s = "%d年%d月%d日" % (d.year, d.month, d.day)
    return s + ("（周%s）" % _WD[d.weekday()] if with_weekday else "")


def resolve_preset(args, data):
    """--start/--end > --preset > --mode > json.preset > json.mode > today。"""
    if args.start or args.end:
        return "custom"
    raw = args.preset or args.mode or data.get("preset") or data.get("mode")
    if not raw:
        return "today"
    key = str(raw).strip().lower()
    preset = PRESET_ALIAS.get(key) or PRESET_ALIAS.get(str(raw).strip())
    if preset is None:
        sys.exit("未知报告类型：%s　可选：日报 / 周报 / 月报 / 近一日 / 近两日 / 近一周 / 近一月，"
                 "或用 --start --end 指定区间" % raw)
    return preset


def preset_start(preset, today):
    """统计窗口起点（当日 00:00）。custom 由 --start 单独处理。"""
    if preset == "this_week":
        return datetime.datetime.combine(today - datetime.timedelta(days=today.weekday()),
                                         datetime.time(0, 0))
    if preset == "this_month":
        return datetime.datetime.combine(today.replace(day=1), datetime.time(0, 0))
    if preset == "recent_1d":
        return datetime.datetime.combine(today - datetime.timedelta(days=1), datetime.time(0, 0))
    if preset == "recent_2d":
        return datetime.datetime.combine(today - datetime.timedelta(days=2), datetime.time(0, 0))
    if preset == "recent_1w":
        return datetime.datetime.combine(today - datetime.timedelta(days=today.weekday() + 7),
                                         datetime.time(0, 0))
    if preset == "recent_1m":
        last_month_end = today.replace(day=1) - datetime.timedelta(days=1)
        return datetime.datetime.combine(last_month_end.replace(day=1), datetime.time(0, 0))
    return datetime.datetime.combine(today, datetime.time(0, 0))


def nominal_freshness(preset, window_days):
    """名义检索时效：预设固定档位；custom 按实际跨度推算。"""
    if preset != "custom":
        return NOMINAL_FRESHNESS[preset]
    if window_days <= 1:
        return "d1"
    if window_days <= 2:
        return "d2"
    if window_days <= 3:
        return "d3"
    if window_days <= 7:
        return "d7"
    if window_days <= 8:
        return "d8"
    if window_days <= 31:
        return "d31"
    return "d%d" % int(math.ceil(window_days))


def time_key(tm):
    """把「12月10日 03:00」之类的时点转成可比较的元组，无法解析时取最小值。"""
    m = re.match(r"(\d{1,2})月(\d{1,2})日(?:\s+(\d{1,2}):(\d{2})(?::(\d{2}))?)?", str(tm))
    if not m:
        return (0, 0, 0, 0, 0)
    return tuple(int(m.group(i) or 0) for i in range(1, 6))


def main():
    args = parse_args()
    with open(args.data, encoding="utf-8") as f:
        data = json.load(f)

    warnings = []
    now = datetime.datetime.now()
    preset = resolve_preset(args, data)
    label, scope, kicker, keytime = PRESET_DEF[preset]

    # ---- 统计窗口与截止时点：保证「数据截至」与「统计区间」始终自洽
    if preset == "custom":
        s, e = parse_dt(args.start), parse_dt(args.end)
        if not s or not e:
            sys.exit("--start / --end 需同时给出，格式 YYYY-MM-DD 或 YYYY-MM-DD HH:MM")
        if e.hour == 0 and e.minute == 0 and e.second == 0 and ":" not in str(args.end):
            e = e.replace(hour=23, minute=59, second=59)  # 只给日期时取当日 23:59:59
        if e <= s:
            sys.exit("--end 必须晚于 --start")
        start = s.replace(hour=0, minute=0, second=0, microsecond=0)
        cutoff = e
        today = cutoff.date()
    else:
        as_of = parse_dt(args.date) or parse_dt(data.get("as_of")) or now
        today = as_of.date()
        start = preset_start(preset, today)
        gen = parse_dt(data.get("generated_at"))
        if gen is None and today != now.date():
            cutoff = datetime.datetime.combine(today, datetime.time(23, 59, 59))
            warnings.append("未提供 generated_at，已按统计基准日 %s 23:59:59 回填截止时间"
                            % cn_date(today))
        else:
            cutoff = gen or now
        if cutoff.date() != today:
            conflict = ("generated_at（%s）与统计基准日（%s）不一致，「数据截至」会与统计区间矛盾"
                        % (cn_date(cutoff.date()), cn_date(today)))
            if args.lax:
                cutoff = datetime.datetime.combine(today, datetime.time(23, 59, 59))
                warnings.append(conflict + "，已按基准日 23:59:59 回填")
            else:
                sys.exit("参数冲突：" + conflict + "；请改 generated_at，或去掉 --date / as_of")

    now_hms = "%02d:%02d:%02d" % (cutoff.hour, cutoff.minute, cutoff.second)
    now_full = "%d年%d月%d日 %s" % (cutoff.year, cutoff.month, cutoff.day, now_hms)

    stamp = "%04d%02d%02d" % (start.year, start.month, start.day)
    title = "商业财经简报 %s" % label
    filename = "商业财经简报 %s %s.html" % (label, stamp)
    try:
        max_items = int(data.get("max_items") or MAX_ITEMS_DEFAULT)
    except (TypeError, ValueError):
        sys.exit("max_items 必须是整数：%r" % data.get("max_items"))
    if max_items <= 0:
        sys.exit("max_items 必须大于 0：%r" % max_items)
    if max_items > MAX_ITEMS_DEFAULT:
        warnings.append("max_items=%d 超过上限 %d，已夹到 %d，多余条目不会渲染"
                        % (max_items, MAX_ITEMS_DEFAULT, MAX_ITEMS_DEFAULT))
        max_items = MAX_ITEMS_DEFAULT

    if preset == "today":
        window_text = ("%s 00:00 至 %s，覆盖隔夜欧美市场、今日亚洲交易时段与盘前盘后公司事件。"
                       % (cn_date(today), now_hms))
        period_key, period_val = "报告日期", cn_date(today, True)
    elif preset in ("this_week", "this_month"):
        window_text = ("%s 00:00 至 %d月%d日 %s，覆盖区间内全部交易日的关键事件、盘面变化与政策发布，"
                       "已剔除日间重复报道与纯行情播报。"
                       % (cn_date(start.date(), preset == "this_week"), today.month, today.day, now_hms))
        period_key, period_val = "统计区间", "%s — %s" % (
            cn_date(start.date(), preset == "this_week"), cn_date(today))
    else:
        window_text = ("%s 00:00 至 %s，覆盖区间内全部交易日的关键事件、盘面变化与政策发布，"
                       "已剔除重复报道与纯行情播报。"
                       % (cn_date(start.date(), True), cn_date(cutoff.date()) + " " + now_hms))
        period_key, period_val = "统计区间", "%s — %s" % (
            cn_date(start.date(), True), cn_date(cutoff.date()))
    start_date_str = cn_date(start.date())
    custom_window = str(data.get("window_text") or "").strip()
    if custom_window:
        if start_date_str in custom_window and now_hms in custom_window:
            window_text = custom_window
        else:
            warnings.append("window_text 缺少窗口起始日 %s 或数据截至时刻 %s，已回退为自动描述"
                            % (start_date_str, now_hms))
    else:
        window_text = window_text.strip()

    # ------------------------------------------------------------ 条目处理
    items, seen_title, dropped = [], {}, []
    score_fields = (("impact", "imp"), ("attention", "att"),
                    ("timeliness", "tim"), ("heat", "heat"))

    def dup_quality(it):
        """同题择优：摘要更长 → 时点更新 → 链接非占位；全同则保留先出现的。"""
        return (len(it["sm"]), time_key(it["tm"]), 0 if "example.com" in it["u"] else 1)

    def norm_title(t):
        return "".join(ch for ch in str(t) if ch not in _WS and ch not in "，,。.、；;：:！!？?·—-_（）()【】[]“”\"'‘’")

    def pick(d, *names, default=None):
        for n in names:
            if n in d and d[n] not in (None, ""):
                return d[n]
        return default

    raw_items = data.get("items") or []
    if not raw_items:
        sys.exit("brief.json 缺少 items")

    for i, raw in enumerate(raw_items, 1):
        if not isinstance(raw, dict):
            sys.exit("第 %d 条不是对象：%r" % (i, raw))
        it = {
            "t": str(pick(raw, "title", "t", default="")).strip(),
            "tm": str(pick(raw, "time", "tm", default="")).strip(),
            "s": str(pick(raw, "source", "s", default="")).strip(),
            "c": str(pick(raw, "category", "c", default="")).strip(),
            "sm": str(pick(raw, "summary", "sm", default="")).strip(),
            "v": str(pick(raw, "value", "v", default="")).strip(),
            "u": str(pick(raw, "url", "u", default="")).strip(),
            "imp": pick(raw, "impact", "imp"),
            "att": pick(raw, "attention", "att"),
            "tim": pick(raw, "timeliness", "tim"),
            "heat": pick(raw, "heat"),
        }
        for k in ("t", "sm", "v", "u"):
            if not it[k]:
                sys.exit("第 %d 条缺少必填字段：%s" % (i, {"t": "title", "sm": "summary",
                                                          "v": "value", "u": "url"}[k]))

        if not it["c"]:
            sys.exit("第 %d 条缺少必填字段：category（%s）" % (i, " / ".join(CATS)))
        if it["c"] not in CATS:
            if args.lax:
                warnings.append("第 %d 条分类「%s」不在七类内，已归入「其他」" % (i, it["c"]))
                it["c"] = "其他"
            else:
                sys.exit("第 %d 条分类「%s」不在七类内：%s（确认要归入「其他」时加 --lax）"
                         % (i, it["c"], " / ".join(CATS)))

        missing = [name for name, k in score_fields if it[k] is None]
        if missing:
            if args.lax:
                warnings.append("第 %d 条缺少 %s，已按 50 分计入" % (i, "、".join(missing)))
                for _, k in score_fields:
                    if it[k] is None:
                        it[k] = 50
            else:
                sys.exit("第 %d 条缺少评分字段：%s（会让排序失真；确认要用默认分时加 --lax）"
                         % (i, "、".join(missing)))
        for name, k in score_fields:
            try:
                it[k] = max(0, min(100, int(round(float(it[k])))))
            except (TypeError, ValueError):
                sys.exit("第 %d 条的 %s 不是数字：%r" % (i, name, it[k]))

        nk = norm_title(it["t"])
        it["sc"] = round(it["imp"] * 0.4 + it["att"] * 0.25 + it["tim"] * 0.15 + it["heat"] * 0.2, 1)
        if nk in seen_title:
            pos, old, old_i = seen_title[nk]
            if dup_quality(it) > dup_quality(old):
                dropped.append({"index": old_i, "title": old["t"], "kept": it["t"]})
                items[pos] = it
                seen_title[nk] = (pos, it, i)
            else:
                dropped.append({"index": i, "title": it["t"], "kept": old["t"]})
            continue
        seen_title[nk] = (len(items), it, i)
        items.append(it)

    items.sort(key=lambda x: (-x["sc"], -x["imp"], -x["att"]))
    items = items[:max_items]

    def tier_of(sc):
        if sc >= 90:
            return "S"
        if sc >= 80:
            return "A"
        if sc >= 70:
            return "B"
        return "C"

    for idx, it in enumerate(items, 1):
        it["rank"] = idx
        it["tier"] = tier_of(it["sc"])

    # 近似标题只告警、不自动合并：确认后再决定删哪条
    norms = [norm_title(i["t"]) for i in items]
    near = []
    for a in range(len(items)):
        for b in range(a + 1, len(items)):
            x, y = norms[a], norms[b]
            if not x or not y:
                continue
            if x[:12] == y[:12] or difflib.SequenceMatcher(None, x, y).ratio() >= 0.9:
                near.append("第 %d 条「%s」与第 %d 条「%s」"
                            % (items[a]["rank"], items[a]["t"],
                               items[b]["rank"], items[b]["t"]))
    for line in near[:10]:
        warnings.append("疑似重复：" + line + "（仅提示，未自动合并）")
    if len(near) > 10:
        warnings.append("另有 %d 组近似标题未逐条列出，请人工过一遍" % (len(near) - 10))

    total = len(items)
    s_cnt = sum(1 for i in items if i["tier"] == "S")
    a_cnt = sum(1 for i in items if i["tier"] == "A")
    b_cnt = sum(1 for i in items if i["tier"] == "B")
    c_cnt = sum(1 for i in items if i["tier"] == "C")
    sa_ratio = round((s_cnt + a_cnt) * 100.0 / total, 1) if total else 0.0
    cats = []
    for i in items:
        if i["c"] not in cats:
            cats.append(i["c"])
    sources = set()
    for i in items:
        for p in i["s"].replace("、", "/").replace("；", "/").replace(";", "/").split("/"):
            if p.strip():
                sources.add(p.strip())
    sources = len(sources)
    window_days = max(1, (cutoff.date() - start.date()).days + 1)
    freshness = nominal_freshness(preset, window_days)
    placeholders = sum(1 for i in items if "example.com" in i["u"])
    if placeholders:
        warnings.append("%d 条 url 仍指向 example.com 占位域名，发布前务必替换" % placeholders)

    if args.dry:
        print("preset   ", preset, "|", label)
        print("title    ", title)
        print("filename ", filename)
        print("scope    ", scope, "|", keytime)
        print("window   ", window_text)
        print("period   ", period_key, period_val)
        print("cutoff   ", now_full, "| freshness", freshness, "| window_days", window_days)
        print("total    ", total, "S", s_cnt, "A", a_cnt, "B", b_cnt, "C", c_cnt,
              "| S+A %.1f%%" % sa_ratio)
        print("dropped  ", len(dropped), "| warnings", len(warnings))
        for w in warnings:
            print("WARN     ", w)
        return 0

    # ------------------------------------------------------------ 片段渲染
    def esc(x):
        return html.escape(str(x), quote=True)

    cards = []
    for it in items:
        bars = "".join(
            '<div class="bar"><span>%s</span><div class="track"><i style="width:%d%%"></i></div><b>%d</b></div>'
            % (lbl, val, val)
            for lbl, val in (("影响力", it["imp"]), ("关注度", it["att"]),
                             ("时效性", it["tim"]), ("热度", it["heat"]))
        )
        cards.append('''
      <article class="card t-{tier}" id="r{rank}" data-tier="{tier}" data-cat="{cat}" data-key="{key}">
        <div class="rankbox">
          <div class="rank">{rank:02d}</div>
          <div class="tier">{tier}</div>
        </div>
        <div class="main">
          <h3>{t}</h3>
          <div class="meta">
            <span class="time">{tm}</span>
            <span class="dot">·</span>
            <span class="src">{s}</span>
            <span class="tag">{c}</span>
          </div>
          <p class="sm">{sm}</p>
          <div class="value">
            <span class="vlabel">热点价值</span>
            <p>{v}</p>
          </div>
          <a class="go" href="{u}" target="_blank" rel="noopener noreferrer">查看原文<span aria-hidden="true">↗</span></a>
        </div>
        <aside class="score">
          <div class="sc-wrap">
            <div class="sc-num">{sc:.1f}</div>
            <div class="sc-lbl">综合热度</div>
          </div>
          <div class="bars">{bars}</div>
        </aside>
      </article>'''.format(
            tier=it["tier"], rank=it["rank"], cat=esc(it["c"]),
            key=esc(it["t"] + it["sm"] + it["s"] + it["c"]), t=esc(it["t"]),
            tm=esc(it["tm"]), s=esc(it["s"]), c=esc(it["c"]),
            sm=esc(it["sm"]), v=esc(it["v"]), u=esc(it["u"]),
            sc=it["sc"], bars=bars))

    top5 = "".join(
        '<li><a href="#r%d"><span class="n">%02d</span><span class="tt">%s</span><span class="s">%.1f</span></a></li>'
        % (it["rank"], it["rank"], esc(it["t"]), it["sc"])
        for it in items[:5])

    cat_chips = ('<button class="chip on" data-cat="ALL">全类</button>'
                 + "".join('<button class="chip" data-cat="%s">%s</button>' % (esc(c), esc(c))
                           for c in cats))

    # ---- 中美证券市场行情 ----
    mkt = data.get("market") or {}
    mkt_html = ""

    def fmt_axis(x):
        if abs(x) < 1e-9:
            return "0"
        s = ("%.2f" % abs(x)).rstrip("0").rstrip(".")
        return ("+" if x > 0 else "−") + s + "%"

    def fmt_chg(x):
        if x > 0:
            return "+%.2f%%" % x
        if x < 0:
            return "−%.2f%%" % abs(x)
        return "0.00%"

    def pick_scale(vals):
        """返回能覆盖最大涨跌幅的半幅刻度；极端值不再回落到默认刻度。"""
        m = max([abs(v) for v in vals] + [0.01])
        for s in (0.5, 1, 2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 40, 50, 75, 100):
            if m <= s + 1e-9:
                return s
        return float(math.ceil(m / 50.0) * 50)

    def mkt_rows(rows, scale):
        out = []
        for r in rows:
            name = r.get("n") or r.get("name") or ""
            try:
                chg = float(r.get("c", r.get("chg", 0)))
            except (TypeError, ValueError):
                chg = 0.0
            w = min(50.0, abs(chg) / scale * 50.0)
            cls = "up" if chg > 0 else ("dn" if chg < 0 else "")
            txt = fmt_chg(chg)
            out.append(
                '<div class="mrow" title="%s %s"><span class="mn">%s</span>'
                '<div class="mbar"><i class="%s" style="width:%.1f%%"></i></div>'
                '<span class="mv %s">%s</span></div>'
                % (esc(name), txt, esc(name), cls, w, cls, txt))
        return "".join(out)

    cn_rows = mkt.get("cn") or []
    us_rows = mkt.get("us") or []
    if cn_rows or us_rows:
        kpis = mkt.get("kpis") or []
        kpi_html = "".join(
            '<div class="mkt-kpi"><div class="k">%s</div><div class="v">%s%s</div>'
            '<div class="d%s">%s</div></div>'
            % (esc(k.get("k", "")), esc(k.get("v", "")),
               ("<small>%s</small>" % esc(k["unit"])) if k.get("unit") else "",
               (" " + k["dir"]) if k.get("dir") in ("up", "dn") else "",
               esc(k.get("d", "")))
            for k in kpis)

        def panel(rows, title_txt, as_of, foot, extra_cls, scale_key):
            if not rows:
                return ""
            vals = [float(r.get("c", r.get("chg", 0)) or 0) for r in rows]
            scale = float(mkt.get(scale_key) or pick_scale(vals))
            peak = max([abs(v) for v in vals] + [0])
            if peak > scale + 1e-9:
                warnings.append("%s=%.2f%% 小于实际最大涨跌幅 %.2f%%，条形会被截断"
                                % (scale_key, scale, peak))
            axis = "".join("<span>%s</span>" % fmt_axis(x) for x in
                           (-scale, -scale / 2, 0, scale / 2, scale))
            return '''
      <div class="mpanel%s">
        <div class="mhead"><b>%s</b><span>%s</span></div>
        <div class="mchart">
          <div class="mzero" aria-hidden="true"></div>
          %s
        </div>
        <div class="maxis" aria-hidden="true">%s</div>
        <div class="mfoot">%s</div>
      </div>''' % (extra_cls, esc(title_txt), esc(as_of),
                   mkt_rows(rows, scale), axis, esc(foot))

        panels = (panel(cn_rows, mkt.get("panel_cn_title", "中国 · A股与港股"),
                        mkt.get("as_of_cn", ""), mkt.get("foot_cn", ""), "", "scale_cn")
                  + panel(us_rows, mkt.get("panel_us_title", "美国 · 三大指数"),
                          mkt.get("as_of_us", ""), mkt.get("foot_us", ""), " us", "scale_us"))
        mkt_html = '''
  <div class="sec"><h2>中美证券市场行情</h2><span class="note">%s</span></div>
  <section class="mkt" id="mkt">
    <div class="mkt-kpis">%s</div>
    <div class="mkt-grid">%s</div>
    <div class="mlegend"><span><i class="lg-up"></i>上涨</span><span><i class="lg-dn"></i>下跌</span><span class="lg-note">条形长度对应涨跌幅，左右两图各自独立刻度</span></div>
  </section>''' % (esc(mkt.get("note", "")), kpi_html, panels)

    key_times = data.get("key_times") or []
    tl_html = ""
    if key_times:
        tl_html = '''
  <div class="sec"><h2>%s · 关键时点</h2><span class="note">可能改变现有排序的变量</span></div>
  <section class="tl">%s</section>''' % (
            keytime,
            "".join('<div><div class="tm">%s</div><div class="tx">%s</div></div>'
                    % (esc(t.get("t", "")), esc(t.get("x", ""))) for t in key_times))

    CSS = """
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
:root{
  --ink:#14181d;--ink2:#333a43;--muted:#6f7783;--faint:#9aa2ad;
  --line:#e5e7eb;--line2:#d7dae0;--bg:#f4f5f7;--card:#ffffff;
  --accent:#b02a1f;--accent-soft:#fdf1ef;
  --s:#a72118;--a:#a05a12;--b:#1f4e8c;--c:#5b6472;
}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Segoe UI",Roboto,sans-serif;
  font-size:15px;line-height:1.7;-webkit-font-smoothing:antialiased}
.wrap{max-width:1140px;margin:0 auto;padding:0 26px}
a{color:inherit;text-decoration:none}
.num,.rank,.sc-num,.big{font-family:Georgia,"Times New Roman",serif;font-variant-numeric:tabular-nums}

/* hero */
.hero{background:linear-gradient(180deg,#ffffff 0%,#fbfbfc 100%);border-bottom:1px solid var(--line);padding:52px 0 34px}
.kicker{display:flex;align-items:center;gap:10px;font-size:11px;letter-spacing:.22em;color:var(--muted);text-transform:uppercase;font-weight:600}
.kicker:before{content:"";width:26px;height:2px;background:var(--accent);display:block}
.hero h1{margin:16px 0 10px;font-size:40px;line-height:1.24;letter-spacing:-.015em;font-weight:800}
.hero .sub{margin:0;color:var(--ink2);font-size:15.5px;max-width:100%;line-height:1.72}
.hero .sub .line{display:block}
.hero .sub .line+.line{margin-top:12px}
.hero .sub .nw{white-space:nowrap}
.hmeta{margin-top:26px;display:flex;flex-wrap:wrap;gap:10px 26px;font-size:12.5px;color:var(--muted)}
.hmeta b{color:var(--ink);font-weight:600}
.rule-top{margin-top:22px;height:1px;background:linear-gradient(90deg,var(--accent),var(--line) 45%,transparent)}

/* stats */
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:var(--line);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:-1px 0 0;position:relative;top:-1px}
.stat{background:#fff;padding:20px 22px}
.stat .k{font-size:11.5px;color:var(--muted);letter-spacing:.06em}
.stat .v{font-size:30px;font-weight:700;line-height:1.2;margin-top:4px;letter-spacing:-.02em}
.stat .v small{font-size:12px;font-weight:500;color:var(--muted);margin-left:4px;letter-spacing:0}
.stat .d{font-size:11.5px;color:var(--faint);margin-top:2px}

/* section title */
.sec{margin:38px 0 16px;display:flex;align-items:baseline;justify-content:space-between;gap:16px}
.sec h2{margin:0;font-size:19px;font-weight:700;letter-spacing:-.01em;display:flex;align-items:center;gap:10px}
.sec h2:before{content:"";width:3px;height:16px;background:var(--ink);display:block;border-radius:2px}
.sec .note{font-size:12px;color:var(--faint)}

/* rules */
.panel{background:#fff;border:1px solid var(--line);border-radius:12px;padding:24px 26px}
.rules{display:grid;grid-template-columns:1fr 1fr;gap:18px 34px}
.rule{display:flex;gap:12px}
.rule .i{flex:0 0 22px;height:22px;border-radius:50%;background:var(--ink);color:#fff;font-size:11px;display:flex;align-items:center;justify-content:center;font-family:Georgia,serif;margin-top:2px}
.rule h4{margin:0 0 3px;font-size:13.5px;font-weight:700}
.rule p{margin:0;font-size:12.8px;color:var(--muted);line-height:1.65}
.wt{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
.wt span{font-size:11.5px;color:var(--ink2);background:#f4f5f7;border:1px solid var(--line);border-radius:20px;padding:3px 11px}
.wt span b{color:var(--accent);font-weight:700}

/* timeline */
.tl{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.tl div{background:#fff;padding:16px 18px}
.tl .tm{font-size:11.5px;color:var(--accent);font-weight:700;letter-spacing:.04em}
.tl .tx{font-size:13px;margin-top:5px;color:var(--ink2);line-height:1.55}

/* top5 */
.top5{background:#fff;border:1px solid var(--line);border-radius:12px;padding:6px 0;margin:0;list-style:none}
.top5 li+li{border-top:1px solid #f1f2f4}
.top5 a{display:flex;align-items:center;gap:14px;padding:13px 20px;transition:background .15s}
.top5 a:hover{background:#fafafb}
.top5 .n{font-family:Georgia,serif;font-size:15px;color:var(--accent);font-weight:700;flex:0 0 26px}
.top5 .tt{flex:1;font-size:14px;font-weight:600;line-height:1.45}
.top5 .s{font-family:Georgia,serif;font-size:15px;color:var(--ink2);font-weight:700}

/* market dashboard */
.mkt{background:#fff;border:1px solid var(--line);border-radius:12px;padding:20px 24px 18px}
.mkt-kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:var(--line);border:1px solid var(--line);border-radius:10px;overflow:hidden;margin-bottom:20px}
.mkt-kpi{background:#fff;padding:12px 16px}
.mkt-kpi .k{font-size:11px;color:var(--muted);letter-spacing:.05em}
.mkt-kpi .v{font-family:Georgia,"Times New Roman",serif;font-size:21px;font-weight:700;line-height:1.25;margin-top:3px;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
.mkt-kpi .v small{font-size:11.5px;font-weight:500;color:var(--muted);margin-left:4px;letter-spacing:0}
.mkt-kpi .d{font-size:11.5px;color:var(--faint);margin-top:1px}
.mkt-kpi .d.up{color:#b02a1f;font-weight:600}
.mkt-kpi .d.dn{color:#15784f;font-weight:600}
.mkt-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.mpanel{--nl:78px;--nr:58px;--ng:10px;display:flex;flex-direction:column;border:1px solid #eef0f3;border-radius:10px;padding:14px 16px 13px;background:linear-gradient(180deg,#fdfdff,#fafbfc)}
.mhead{display:flex;align-items:baseline;justify-content:space-between;gap:10px;margin-bottom:13px;flex-wrap:wrap}
.mhead b{font-size:13.5px;letter-spacing:-.01em}
.mhead span{font-size:11px;color:var(--faint)}
.mchart{position:relative;display:grid;gap:9px}
.mrow{display:grid;grid-template-columns:var(--nl) 1fr var(--nr);align-items:center;gap:var(--ng)}
.mn{font-size:12.5px;color:var(--ink2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mbar{position:relative;height:9px;background:#edeff2;border-radius:5px}
.mbar i{position:absolute;top:0;bottom:0;min-width:2px}
.mbar i.up{left:50%;background:linear-gradient(90deg,#dd5147,#b02a1f);border-radius:0 5px 5px 0}
.mbar i.dn{right:50%;background:linear-gradient(270deg,#2ea471,#15784f);border-radius:5px 0 0 5px}
.mv{font-family:Georgia,serif;font-size:12.5px;font-weight:700;text-align:right;font-variant-numeric:tabular-nums;color:var(--muted)}
.mv.up{color:#b02a1f}
.mv.dn{color:#15784f}
.mzero{position:absolute;top:1px;bottom:1px;left:calc(var(--nl) + var(--ng));right:calc(var(--nr) + var(--ng));pointer-events:none}
.mzero:before{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:#d3d7dd}
.maxis{position:relative;height:15px;margin-top:9px;margin-left:calc(var(--nl) + var(--ng));margin-right:calc(var(--nr) + var(--ng));font-family:Georgia,serif;font-variant-numeric:tabular-nums}
.maxis span{position:absolute;top:0;font-size:10.5px;color:var(--faint);transform:translateX(-50%)}
.maxis span:nth-child(1){left:0;transform:none}
.maxis span:nth-child(2){left:25%}
.maxis span:nth-child(3){left:50%}
.maxis span:nth-child(4){left:75%}
.maxis span:nth-child(5){left:100%;transform:translateX(-100%)}
.mfoot{margin-top:auto;padding-top:11px;border-top:1px dashed #e3e6ea;font-size:11.8px;color:var(--muted);line-height:1.62}
.mpanel.us .mchart{gap:24px}
.mlegend{display:flex;align-items:center;gap:16px;flex-wrap:wrap;margin-top:15px;font-size:11.5px;color:var(--muted)}
.mlegend i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.mlegend .lg-up{background:linear-gradient(90deg,#dd5147,#b02a1f)}
.mlegend .lg-dn{background:linear-gradient(270deg,#2ea471,#15784f)}
.mlegend .lg-note{color:var(--faint)}

/* filters */
.filters{position:sticky;top:0;z-index:30;margin-top:34px;background:rgba(244,245,247,.92);-webkit-backdrop-filter:saturate(180%) blur(10px);backdrop-filter:saturate(180%) blur(10px);border-bottom:1px solid var(--line);padding:11px 0}
.fbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.chips{display:flex;gap:6px;flex-wrap:wrap}
.chip{appearance:none;border:1px solid var(--line2);background:#fff;color:var(--ink2);font-size:12.5px;padding:5px 12px;border-radius:20px;cursor:pointer;font-family:inherit;transition:all .15s;line-height:1.5}
.chip:hover{border-color:var(--ink2)}
.chip.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.chip:focus-visible{outline:2px solid var(--ink2);outline-offset:2px}
.chip.tS.on{background:var(--s);border-color:var(--s)}
.chip.tA.on{background:var(--a);border-color:var(--a)}
.chip.tB.on{background:var(--b);border-color:var(--b)}
.chip.tC.on{background:var(--c);border-color:var(--c)}
.search{margin-left:auto;position:relative}
.search input{width:220px;border:1px solid var(--line2);background:#fff;border-radius:20px;padding:6px 14px;font-size:12.5px;font-family:inherit;color:var(--ink);outline:none}
.search input:focus{border-color:var(--ink2);box-shadow:0 0 0 3px rgba(20,24,29,.05)}
.count{font-size:12px;color:var(--muted);white-space:nowrap}

/* cards */
.list{margin-top:18px}
.card{display:grid;grid-template-columns:58px minmax(0,1fr) 176px;gap:20px;
  background:var(--card);border:1px solid var(--line);border-radius:12px;padding:22px 24px 20px;margin-bottom:12px;
  transition:border-color .18s,box-shadow .18s;scroll-margin-top:96px}
.card:hover{border-color:var(--line2);box-shadow:0 6px 24px -14px rgba(16,20,26,.22)}
.rankbox{display:flex;flex-direction:column;align-items:center;gap:6px;padding-top:2px}
.rank{font-size:26px;line-height:1;font-weight:700;color:#c5cad2;letter-spacing:-.03em}
.card:nth-child(-n+3) .rank{color:var(--accent)}
.tier{width:26px;height:20px;border-radius:4px;display:flex;align-items:center;justify-content:center;font-size:10.5px;font-weight:800;letter-spacing:.04em;color:#fff;font-family:Georgia,serif}
.t-S .tier{background:var(--s)}.t-A .tier{background:var(--a)}.t-B .tier{background:var(--b)}.t-C .tier{background:var(--c)}
.main h3{margin:0 0 7px;font-size:17.5px;line-height:1.48;font-weight:700;letter-spacing:-.005em}
.meta{display:flex;flex-wrap:wrap;align-items:center;gap:6px;font-size:11.8px;color:var(--muted)}
.meta .dot{color:var(--faint)}
.meta .tag{margin-left:2px;background:#f3f4f6;color:var(--ink2);border-radius:4px;padding:1px 7px;font-size:11px}
.sm{margin:11px 0 0;font-size:13.6px;color:var(--ink2);line-height:1.78}
.value{margin-top:12px;background:#fafafb;border-left:2px solid var(--accent);border-radius:0 6px 6px 0;padding:10px 14px}
.vlabel{display:block;font-size:10.5px;letter-spacing:.14em;color:var(--accent);font-weight:700;margin-bottom:3px}
.value p{margin:0;font-size:12.9px;color:var(--ink2);line-height:1.72}
.go{display:inline-block;margin-top:12px;font-size:12px;color:var(--muted);border-bottom:1px solid var(--line2);padding-bottom:1px;transition:color .15s,border-color .15s}
.go span{font-size:11px;margin-left:3px}
.go:hover{color:var(--accent);border-color:var(--accent)}

.score{border-left:1px solid #f0f1f3;padding-left:18px;display:flex;flex-direction:column;justify-content:center;gap:12px}
.sc-num{font-size:31px;line-height:1;font-weight:700;letter-spacing:-.03em;color:var(--ink)}
.sc-lbl{font-size:10.5px;color:var(--faint);letter-spacing:.12em;margin-top:4px}
.bars{display:flex;flex-direction:column;gap:6px}
.bar{display:grid;grid-template-columns:34px 1fr 24px;align-items:center;gap:6px;font-size:10.5px;color:var(--muted)}
.bar b{font-weight:600;color:var(--ink2);text-align:right;font-family:Georgia,serif;font-size:10.5px}
.track{height:3px;background:#eef0f2;border-radius:2px;overflow:hidden}
.track i{display:block;height:100%;background:#b9c0c9;border-radius:2px}
.t-S .track i{background:var(--s);opacity:.85}
.t-A .track i{background:var(--a);opacity:.8}
.t-B .track i{background:var(--b);opacity:.75}
.t-C .track i{background:var(--c);opacity:.6}

.empty{display:none;text-align:center;color:var(--muted);font-size:13px;padding:50px 0}
.list.is-empty .empty{display:block}

/* footer */
footer{margin:48px 0 0;padding:28px 0 44px;border-top:1px solid var(--line);color:var(--muted);font-size:12px;line-height:1.8}
footer b{color:var(--ink2);font-weight:600}
.fgrid{display:grid;grid-template-columns:1.5fr 1fr;gap:30px}
.fgrid p{margin:0 0 6px}
.totop{position:fixed;right:22px;bottom:22px;width:40px;height:40px;border-radius:20px;background:var(--ink);color:#fff;border:none;font-size:15px;cursor:pointer;opacity:0;pointer-events:none;transition:opacity .2s;z-index:40}
.totop.show{opacity:.92;pointer-events:auto}

@media(max-width:900px){
  .hero{padding:38px 0 26px}
  .hero h1{font-size:30px}
  .stats{grid-template-columns:repeat(2,1fr)}
  .rules{grid-template-columns:1fr}
  .fgrid{grid-template-columns:1fr}
  .card{grid-template-columns:42px minmax(0,1fr);gap:14px;padding:18px;scroll-margin-top:132px}
  .score{grid-column:1/-1;border-left:none;border-top:1px solid #f0f1f3;padding-left:0;padding-top:14px;flex-direction:row;align-items:center;gap:18px}
  .score .sc-wrap{flex:0 0 auto}
  .score .bars{flex:1;display:grid;grid-template-columns:1fr 1fr;gap:4px 14px}
  .sc-num{font-size:26px}
  .rank{font-size:22px}
  .main h3{font-size:16px}
  .sm{font-size:13.2px}
  .search{margin-left:0;width:100%}
  .search input{width:100%}
  .filters{padding:9px 0}
  .top5 .tt{font-size:13px}
  .mkt-grid{grid-template-columns:1fr}
  .mkt-kpis{grid-template-columns:repeat(2,1fr)}
}
@media(max-width:680px){
  .sec{flex-direction:column;align-items:flex-start;gap:5px}
  .sec .note{line-height:1.5}
}
@media(max-width:480px){
  .wrap{padding:0 16px}
  .hero h1{font-size:26px}
  .hero .sub{font-size:14px}
  .hero .sub .line+.line{margin-top:7px}
  .stat{padding:16px}
  .stat .v{font-size:24px}
  .card{grid-template-columns:34px minmax(0,1fr);padding:16px 14px;scroll-margin-top:148px}
  .rank{font-size:19px}
  .tier{width:24px;height:18px;font-size:9.5px}
  .mkt{padding:16px 14px}
  .mkt-kpi{padding:10px 13px}
  .mkt-kpi .v{font-size:19px}
  .mpanel{--nl:66px;--nr:52px;--ng:8px;padding:12px 12px 11px}
  .maxis span:nth-child(2),.maxis span:nth-child(4){display:none}
  .maxis span{font-size:9.5px}
}
@media(max-width:360px){
  .mkt-kpis{grid-template-columns:1fr}
  .mpanel{--nl:60px;--nr:50px;--ng:7px}
}
@media print{
  @page{margin:12mm}
  body{background:#fff}
  .filters,.totop,.go{display:none!important}
  .card{break-inside:avoid;box-shadow:none;scroll-margin-top:0}
  .hero{padding-top:0}
}
"""
    JS = """
(function(){
  var cards=[].slice.call(document.querySelectorAll('.card'));
  var chips=[].slice.call(document.querySelectorAll('.chip'));
  var input=document.getElementById('q');
  var count=document.getElementById('cnt');
  var list=document.getElementById('list');
  var state={tier:'ALL',cat:'ALL',q:''};
  function group(name){return chips.filter(function(x){return x.dataset[name]!=null})}
  function sync(){
    group('tier').forEach(function(x){
      var on=x.dataset.tier===state.tier;
      x.classList.toggle('on',on);x.setAttribute('aria-pressed',on);
    });
    group('cat').forEach(function(x){
      var on=x.dataset.cat===state.cat;
      x.classList.toggle('on',on);x.setAttribute('aria-pressed',on);
    });
  }
  function apply(){
    var n=0;
    cards.forEach(function(c){
      var show=(state.tier==='ALL'||c.dataset.tier===state.tier)
        &&(state.cat==='ALL'||c.dataset.cat===state.cat)
        &&(!state.q||c.dataset.key.toLowerCase().indexOf(state.q)>-1);
      c.style.display=show?'':'none';
      if(show)n++;
    });
    count.textContent=n+' 条';
    list.classList.toggle('is-empty',n===0);
  }
  chips.forEach(function(b){
    b.addEventListener('click',function(){
      if(b.dataset.tier!=null){
        state.tier=b.dataset.tier;
      }else{
        /* 再次点击已选中的分类 = 取消筛选，回到全部分类 */
        state.cat=(b.dataset.cat===state.cat&&b.dataset.cat!=='ALL')?'ALL':b.dataset.cat;
      }
      sync();apply();
    });
  });
  input.addEventListener('input',function(){state.q=input.value.trim().toLowerCase();apply();});
  var top=document.getElementById('totop');
  window.addEventListener('scroll',function(){top.classList.toggle('show',window.scrollY>700)},{passive:true});
  top.addEventListener('click',function(){window.scrollTo({top:0,behavior:'smooth'})});
  sync();apply();
})();
"""

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="description" content="{title}：{scope}（{period_val}）商业财经要闻精选，按事件影响力、市场关注度、时效性、传播热度四维加权筛选排序的 {total} 条。">
<title>{title}</title>
<style>{CSS}</style>
</head>
<body>

<header class="hero">
  <div class="wrap">
    <div class="kicker">{kicker}</div>
    <h1>{title}</h1>
    <p class="sub"><span class="line">{scope} · 全市场要闻精选。</span><span class="line">从事件影响力、市场关注度、时效性与传播热度四个维度加权评分，去重后保留 {total} 条，<span class="nw">按热点价值从高到低排列。</span></span></p>
    <div class="hmeta">
      <span>报告类型　<b>{label}</b></span>
      <span>{period_key}　<b>{period_val}</b></span>
      <span>数据截至　<b>{now_full}</b></span>
      <span>入选　<b>{total} 条</b></span>
    </div>
    <div class="rule-top"></div>
  </div>
</header>

<div class="wrap">
  <section class="stats" aria-label="报告概览">
    <div class="stat"><div class="k">入选条目</div><div class="v">{total}<small>条</small></div><div class="d">去重后保留，上限{max_items}条</div></div>
    <div class="stat"><div class="k">S级 · 全局影响</div><div class="v">{s_cnt}<small>条</small></div><div class="d">综合热度 ≥ 90</div></div>
    <div class="stat"><div class="k">覆盖领域</div><div class="v">{len(cats)}<small>个</small></div><div class="d">宏观、海外、资本、产业等</div></div>
    <div class="stat"><div class="k">信源机构</div><div class="v">{sources}<small>家</small></div><div class="d">官方与主流财经媒体为主</div></div>
  </section>

  <div class="sec"><h2>筛选与排序规则</h2><span class="note">方法论 · 可复现</span></div>
  <section class="panel">
    <div class="rules">
      <div class="rule"><div class="i">1</div><div><h4>时间窗口</h4><p>{esc(window_text)}</p></div></div>
      <div class="rule"><div class="i">2</div><div><h4>四维加权评分</h4><p>每个维度按 0—100 打分，加权合成“综合热度”，满分100。权重向事件影响力倾斜，兼顾传播热度，避免纯流量导向。</p></div></div>
      <div class="rule"><div class="i">3</div><div><h4>去重口径</h4><p>同一事件多家报道，只保留信息最完整、时点最新的信源；同一公司同一事项合并为一条；指数涨跌与板块异动合并叙述，不重复计数。</p></div></div>
      <div class="rule"><div class="i">4</div><div><h4>信源分级</h4><p>官方发布、交易所公告、主流财经媒体优先；券商研报与自媒体仅作线索，须有可核验链接方可入选。</p></div></div>
      <div class="rule"><div class="i">5</div><div><h4>剔除标准</h4><p>纯行情播报、无实质信息的预告、重复转载、无法核验的传闻、以及仅有标题而无数据支撑的观点摘录。</p></div></div>
      <div class="rule"><div class="i">6</div><div><h4>数量与分级</h4><p>上限{max_items}条，本次入选 {total} 条。S级为全局定价级事件，A级为单一市场主线，B级为结构性变化，C级为局部观察样本。</p></div></div>
    </div>
    <div class="wt">
      <span>事件影响力 <b>40%</b></span>
      <span>市场关注度 <b>25%</b></span>
      <span>时效性 <b>15%</b></span>
      <span>传播热度 <b>20%</b></span>
    </div>
  </section>
{tl_html}

  <div class="sec"><h2>热点前五</h2><span class="note">点击跳转至对应条目</span></div>
  <ol class="top5">{top5}</ol>
{mkt_html}
</div>

<nav class="filters" aria-label="筛选">
  <div class="wrap fbar">
    <div class="chips">
      <button class="chip on" data-tier="ALL">全级</button>
      <button class="chip tS" data-tier="S">S级</button>
      <button class="chip tA" data-tier="A">A级</button>
      <button class="chip tB" data-tier="B">B级</button>
      <button class="chip tC" data-tier="C">C级</button>
    </div>
    <div class="chips">{cat_chips}</div>
    <div class="search"><input id="q" type="search" placeholder="搜索标题 / 摘要 / 来源" aria-label="搜索新闻"></div>
    <span class="count" id="cnt">{total} 条</span>
  </div>
</nav>

<main class="wrap">
  <div class="list" id="list">
    {''.join(cards)}
    <div class="empty">没有符合条件的条目，请调整筛选或搜索关键词。</div>
  </div>
</main>

<footer>
  <div class="wrap fgrid">
    <div>
      <p><b>口径说明</b>　统计窗口与去重口径见上方“筛选与排序规则”；窗口内的行情、公司公告与政策信息均以可核验的公开报道为准。事件仍在演进，后续可能与本报告存在差异。</p>
      <p><b>免责声明</b>　本报告由公开信息整理生成，仅用于信息聚合与阅读参考，不构成任何投资建议。链接均指向原始报道，版权归原媒体所有。</p>
    </div>
    <div>
      <p><b>报告信息</b></p>
      <p>报告类型：{label}</p>
      <p>{period_key}：{period_val}</p>
      <p>生成时间：{now_full}</p>
      <p>排序方式：四维加权综合热度降序</p>
      <p>条目数量：{total} 条（上限{max_items}条）</p>
    </div>
  </div>
</footer>

<button class="totop" id="totop" aria-label="回到顶部">↑</button>
<script>{JS}</script>
</body>
</html>"""

    out_dir = args.out_dir or os.getcwd()
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, filename)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html_doc)

    data_out = None
    if not args.no_emit_data:
        data_out = os.path.splitext(out)[0] + ".json"
        payload = dict(data)
        payload["mode"] = label
        payload["preset"] = preset
        payload["as_of"] = today.strftime("%Y-%m-%d")
        payload["generated_at"] = cutoff.strftime("%Y-%m-%d %H:%M:%S")
        payload["window_days"] = window_days
        with open(data_out, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    ids = [it["rank"] for it in items]
    dup_ids = len(ids) - len(set(ids))
    summary = {
        "file": out, "data": data_out, "bytes": len(html_doc.encode("utf-8")),
        "preset": preset, "mode": label, "title": title, "total": total,
        "tiers": {"S": s_cnt, "A": a_cnt, "B": b_cnt, "C": c_cnt},
        "sa_ratio": sa_ratio,
        "categories": cats, "sources": sources, "dup_ids": dup_ids,
        "dropped_duplicates": len(dropped),
        "warnings": warnings, "freshness": freshness, "window_days": window_days,
        "top3": [{"rank": i["rank"], "score": i["sc"], "title": i["t"]} for i in items[:3]],
    }
    print("preset", preset, "|", title)
    print("window", window_text)
    print("total ", total, "S", s_cnt, "A", a_cnt, "B", b_cnt, "C", c_cnt,
          "| S+A %.1f%%" % sa_ratio)
    print("cats  ", len(cats), cats)
    print("wrote ", out, summary["bytes"])
    if data_out:
        print("data  ", data_out)
    for w in warnings:
        print("WARN  ", w)
    print("REPORT_OK", json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
