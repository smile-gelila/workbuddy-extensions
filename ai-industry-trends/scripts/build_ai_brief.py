# -*- coding: utf-8 -*-
"""AI 产业动态 · 单文件 HTML 渲染器

把 ai_brief.json（条目 + 关键时点）渲染成零外部依赖的响应式报告。
四维评分（影响力 40% / 关注度 25% / 时效性 15% / 热度 20%）合成综合热度，
排序后截断至 max_items（默认 64）。

用法：
    python build_ai_brief.py --data ai_brief.json --days 30
    python build_ai_brief.py --data ai_brief.json --start 2026-11-30 --end 2026-12-14
    python build_ai_brief.py --data ai_brief.json --days 30 --dry
输出：AI 产业动态 20261214.html（文件名取统计窗口截止日）
"""
import argparse
import datetime
import difflib
import html
import json
import os
import re
import sys
from urllib.parse import urlparse

CATS = ("模型前沿", "产品应用", "算力芯片", "资本并购", "政策监管", "开源生态", "研究突破")
TIER_DESC = {"S": "全局级", "A": "主线级", "B": "结构级", "C": "观察级"}
_WS = " \t\r\n\u3000"
_PUNCT = "，,。.、；;：:！!？?·—-_（）()【】[]“”\"'‘’"
# 占位域名口径，与 check_ai_brief.py 保持一致
PLACEHOLDER_RE = re.compile(
    r"example\.(com|net|org)|your-?domain|xxx\.(com|net|org)|test\.(com|net|org)|foo\.(com|net|org)|localhost", re.I)
# 搜索页口径，与 check_ai_brief.py 保持一致
SEARCH_PAGE_RE = re.compile(r"([?&]q=|[?&]wd=|(^|/)search)", re.I)


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--days", type=int, default=30, help="滚动窗口天数，缺省 30；给了 --start 时忽略")
    ap.add_argument("--start", default=None, help="统计窗口起点 YYYY-MM-DD，缺省按 --days 倒推")
    ap.add_argument("--end", default=None, help="统计窗口终点 YYYY-MM-DD 或 YYYY-MM-DD HH:MM，缺省当前时刻")
    ap.add_argument("--date", default=None, help="统计基准日，缺省取 json.as_of")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--no-emit-data", action="store_true")
    return ap.parse_args()


def parse_dt(s):
    s = str(s).strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s, fmt)
        except ValueError:
            continue
    sys.exit("无法解析时间：%r" % s)


def cn_date(d, with_weekday=False):
    s = "%d年%d月%d日" % (d.year, d.month, d.day)
    return s + ("（周%s）" % "一二三四五六日"[d.weekday()] if with_weekday else "")


def main():
    args = parse_args()
    data = json.load(open(args.data, encoding="utf-8"))
    end = parse_dt(args.end) if args.end else datetime.datetime.now().replace(microsecond=0)
    # 只有日期没有时刻的 --end 按当天 23:59:59 处理；与同为日期口径的起点同日时不算倒挂
    end_date_only = bool(args.end) and len(args.end.strip()) == 10
    start_date_only = not args.start or len(args.start.strip()) == 10
    if args.start:
        start = parse_dt(args.start).replace(hour=0, minute=0, second=0)
    else:
        start = (end.date() - datetime.timedelta(days=max(1, args.days) - 1))
        start = datetime.datetime.combine(start, datetime.time(0, 0, 0))
    if end <= start:
        if end_date_only and start_date_only and end.date() == start.date():
            end = datetime.datetime.combine(end.date(), datetime.time(23, 59, 59))
        else:
            sys.exit("--end 必须晚于 --start")
    today = end.date()
    if args.date:
        as_of_raw = args.date
    elif data.get("as_of"):
        as_of_raw = data["as_of"]
    else:
        sys.exit("缺少 as_of，请补 json 的 as_of 或传 --date")
    try:
        as_of = parse_dt(as_of_raw)
    except SystemExit:
        sys.exit("as_of / --date 非法：%r" % as_of_raw)
    if as_of.date() != today:
        sys.exit("as_of 与窗口终点不一致：%s vs %s" % (as_of.date(), today))

    days = (end.date() - start.date()).days + 1
    if days <= 1:
        label = "日报"
    elif days <= 9:
        label = "近%d日" % days
    elif days <= 20:
        label = "近半月"
    elif days <= 45:
        label = "近一月"
    else:
        label = "近%d日" % days
    title = "AI 产业动态"
    filename = "AI 产业动态 %04d%02d%02d.html" % (end.year, end.month, end.day)
    now_hms = "%02d:%02d:%02d" % (end.hour, end.minute, end.second)
    now_full = "%d年%d月%d日 %s" % (end.year, end.month, end.day, now_hms)
    period_val = "%s — %s" % (cn_date(start.date(), True), cn_date(end.date()))
    window_text = data.get("window_text") or (
        "%s 00:00 至 %s，覆盖模型发布、产品落地、算力基建、资本动作与监管进展，"
        "已剔除重复报道与无信息量的通稿。" % (cn_date(start.date(), True), now_full))
    warnings, dropped = [], []
    items, seen = [], {}  # seen: 归一化标题 → 保留的条目

    def norm(t):
        return "".join(ch for ch in str(t) if ch not in _WS and ch not in _PUNCT)

    def time_key(s):
        """把「12月11日 03:00」转成可比较的 (月, 日, 时, 分)。"""
        parts, cur = [], ""
        for ch in str(s):
            if ch.isdigit():
                cur += ch
            elif cur:
                parts.append(int(cur))
                cur = ""
        if cur:
            parts.append(int(cur))
        return tuple((parts + [0, 0, 0, 0])[:4])

    def better_dup(new, old):
        # 同题择优选：摘要信息量 → 时点新旧 → 链接是否非占位；都相同则保留先出现的一条
        if len(new["sm"]) != len(old["sm"]):
            return len(new["sm"]) > len(old["sm"])
        if time_key(new["tm"]) != time_key(old["tm"]):
            return time_key(new["tm"]) > time_key(old["tm"])
        return bool(PLACEHOLDER_RE.search(old["u"])) and not PLACEHOLDER_RE.search(new["u"])

    if not data.get("items"):
        sys.exit("至少 1 条条目")
    try:
        requested_max = int(data.get("max_items") or 64)
    except (TypeError, ValueError):
        sys.exit("max_items 非法：%r" % data.get("max_items"))
    max_items = max(1, min(64, requested_max))
    if requested_max > 64:
        warnings.append("max_items 请求 %d，超过上限 64，已按 64 处理" % requested_max)

    for i, raw in enumerate(data["items"], 1):
        it = {
            "t": str(raw.get("title", "")).strip(), "tm": str(raw.get("time", "")).strip(),
            "s": str(raw.get("source", "")).strip(), "c": str(raw.get("category", "")).strip(),
            "sm": str(raw.get("summary", "")).strip(), "v": str(raw.get("value", "")).strip(),
            "u": str(raw.get("url", "")).strip(),
            "imp": raw.get("impact"), "att": raw.get("attention"),
            "tim": raw.get("timeliness"), "heat": raw.get("heat"),
        }
        for k, name in (("t", "title"), ("tm", "time"), ("s", "source"),
                        ("sm", "summary"), ("v", "value"), ("u", "url")):
            if not it[k]:
                sys.exit("第 %d 条缺少 %s" % (i, name))
        if PLACEHOLDER_RE.search(it["u"]):
            sys.exit("第 %d 条原文链接是占位地址：%s" % (i, it["u"]))
        if SEARCH_PAGE_RE.search(it["u"]):
            sys.exit("第 %d 条原文链接指向搜索结果页：%s" % (i, it["u"]))
        if not urlparse(it["u"]).path or urlparse(it["u"]).path == "/":
            sys.exit("第 %d 条原文链接指向首页：%s" % (i, it["u"]))
        if len(it["t"]) > 45:
            sys.exit("第 %d 条标题超过 45 字：%s" % (i, it["t"]))
        if it["c"] not in CATS:
            sys.exit("第 %d 条分类「%s」不在七类内：%s" % (i, it["c"], " / ".join(CATS)))
        for k, name in (("imp", "impact"), ("att", "attention"), ("tim", "timeliness"), ("heat", "heat")):
            if it[k] is None:
                sys.exit("第 %d 条缺少评分 %s" % (i, name))
            try:
                it[k] = max(0, min(100, int(round(float(it[k])))))
            except (TypeError, ValueError):
                sys.exit("第 %d 条评分 %s 非法：%s" % (i, name, it[k]))
        it["sc"] = round(it["imp"] * .4 + it["att"] * .25 + it["tim"] * .15 + it["heat"] * .2, 1)
        nk = norm(it["t"])
        prev = seen.get(nk)
        if prev is None:
            seen[nk] = it
            items.append(it)
        elif better_dup(it, prev):
            dropped.append(prev["t"])
            items[items.index(prev)] = it
            seen[nk] = it
        else:
            dropped.append(it["t"])

    # 跨来源同题近似提醒：同一事件在不同稿子里换了标题时，人工决定是否合并
    for a in range(len(items)):
        for b in range(a + 1, len(items)):
            x, y = norm(items[a]["t"]), norm(items[b]["t"])
            if len(x) > 11 and len(y) > 11 and difflib.SequenceMatcher(None, x, y).ratio() >= .86:
                warnings.append("疑似同题：%s ｜ %s" % (items[a]["t"][:18], items[b]["t"][:18]))

    items.sort(key=lambda x: (-x["sc"], -x["imp"], -x["att"]))
    items = items[:max_items]
    for i, it in enumerate(items, 1):
        it["rank"] = i
        it["tier"] = "S" if it["sc"] >= 90 else ("A" if it["sc"] >= 80 else ("B" if it["sc"] >= 70 else "C"))

    total = len(items)
    cnt = {t: sum(1 for i in items if i["tier"] == t) for t in "SABC"}
    sa = round((cnt["S"] + cnt["A"]) * 100.0 / total, 1) if total else 0
    cat_stat = []
    for c in CATS:
        rows = [i for i in items if i["c"] == c]
        if rows:
            cat_stat.append((c, len(rows), round(sum(r["sc"] for r in rows) / len(rows), 1)))
    cat_stat.sort(key=lambda x: -x[1])
    cat_max = max([c[1] for c in cat_stat] + [1])
    sources = set()
    for i in items:
        for p in i["s"].replace("、", "/").replace("；", "/").replace(";", "/").split("/"):
            if p.strip():
                sources.add(p.strip())
    if args.dry:
        print("title", title, "|", filename)
        print("window", window_text)
        print("total", total, cnt, "S+A %.1f%%" % sa, "| sources", len(sources))
        print("cats", [(c[0], c[1]) for c in cat_stat])
        for w in warnings:
            print("WARN", w)
        return 0

    def esc(x):
        return html.escape(str(x), quote=True)

    cards = []
    for it in items:
        bars = "".join(
            '<div class="bar"><span>%s</span><div class="track"><i style="width:%d%%"></i></div><b>%d</b></div>'
            % (lbl, val, val)
            for lbl, val in (("影响力", it["imp"]), ("关注度", it["att"]),
                             ("时效性", it["tim"]), ("热度", it["heat"])))
        cards.append('''
      <article class="card t-{tier}" id="r{rank}" data-tier="{tier}" data-cat="{cat}" data-key="{key}">
        <div class="rankbox"><div class="rank">{rank:02d}</div><div class="tier">{tier}</div></div>
        <div class="main">
          <h3>{t}</h3>
          <div class="meta"><span class="time">{tm}</span><span class="dot">·</span><span class="src">{s}</span><span class="tag">{c}</span></div>
          <p class="sm">{sm}</p>
          <div class="value"><span class="vlabel">热点价值</span><p>{v}</p></div>
          <a class="go" href="{u}" target="_blank" rel="noopener noreferrer">查看原文<span aria-hidden="true">↗</span></a>
        </div>
        <aside class="score">
          <div class="sc-wrap"><div class="sc-num">{sc:.1f}</div><div class="sc-lbl">综合热度</div></div>
          <div class="bars">{bars}</div>
        </aside>
      </article>'''.format(tier=it["tier"], rank=it["rank"], cat=esc(it["c"]),
                           key=esc(it["t"] + it["sm"] + it["s"] + it["c"]), t=esc(it["t"]),
                           tm=esc(it["tm"]), s=esc(it["s"]), c=esc(it["c"]),
                           sm=esc(it["sm"]), v=esc(it["v"]), u=esc(it["u"]),
                           sc=it["sc"], bars=bars))

    top5 = "".join(
        '<li><a href="#r%d"><span class="n">%02d</span><span class="tt">%s</span><span class="s">%.1f</span></a></li>'
        % (it["rank"], it["rank"], esc(it["t"]), it["sc"]) for it in items[:5])

    cat_chips = ('<button class="chip on" data-cat="ALL">全类</button>'
                 + "".join('<button class="chip" data-cat="%s">%s</button>' % (esc(c), esc(c))
                           for c in CATS if any(i["c"] == c for i in items)))

    # 赛道分布：条目数 + 占比 + 该赛道平均热度
    dist_rows = "".join('''
        <div class="drow">
          <span class="dn">%s</span>
          <div class="dtrack"><i style="width:%.1f%%"></i></div>
          <span class="dv">%d<small>条</small></span>
          <span class="dp">%.0f%%</span>
          <span class="da">均分 %.1f</span>
        </div>''' % (esc(c), n * 100.0 / cat_max, n, n * 100.0 / total, avg)
        for c, n, avg in cat_stat)

    key_times = data.get("key_times") or []
    if len(key_times) > 6:
        warnings.append("key_times 共 %d 条，仅展示前 6 条" % len(key_times))
        key_times = key_times[:6]
    tl_html = ""
    if key_times:
        tl_html = '''
  <div class="sec"><h2>后续关注 · 关键时点</h2><span class="note">可能改变现有排序的变量</span></div>
  <section class="tl">%s</section>''' % "".join(
            '<div><div class="tm">%s</div><div class="tx">%s</div></div>'
            % (esc(t.get("t", "")), esc(t.get("x", ""))) for t in key_times)

    CSS = """
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
:root{--ink:#14181d;--ink2:#333a43;--muted:#6f7783;--faint:#9aa2ad;--line:#e5e7eb;--line2:#d7dae0;
--bg:#f4f5f7;--card:#fff;--accent:#1d5c8f;--accent-soft:#eef4fa;--s:#8c1d13;--a:#a05a12;--b:#1f4e8c;--c:#5b6472}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Segoe UI",Roboto,sans-serif;font-size:15px;line-height:1.7;-webkit-font-smoothing:antialiased}
.wrap{max-width:1140px;margin:0 auto;padding:0 26px}
a{color:inherit;text-decoration:none}
.num,.rank,.sc-num,.big{font-family:Georgia,"Times New Roman",serif;font-variant-numeric:tabular-nums}
.hero{background:linear-gradient(180deg,#fff 0%,#fbfbfc 100%);border-bottom:1px solid var(--line);padding:52px 0 34px}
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
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:var(--line);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:0;position:relative;top:-1px}
.stat{background:#fff;padding:20px 22px}
.stat .k{font-size:11.5px;color:var(--muted);letter-spacing:.06em}
.stat .v{font-size:30px;font-weight:700;line-height:1.2;margin-top:4px;letter-spacing:-.02em}
.stat .v small{font-size:12px;font-weight:500;color:var(--muted);margin-left:4px;letter-spacing:0}
.stat .d{font-size:11.5px;color:var(--faint);margin-top:2px}
.sec{margin:38px 0 16px;display:flex;align-items:baseline;justify-content:space-between;gap:16px}
.sec h2{margin:0;font-size:19px;font-weight:700;letter-spacing:-.01em;display:flex;align-items:center;gap:10px}
.sec h2:before{content:"";width:3px;height:16px;background:var(--ink);display:block;border-radius:2px}
.sec .note{font-size:12px;color:var(--faint)}
.panel{background:#fff;border:1px solid var(--line);border-radius:12px;padding:24px 26px}
.rules{display:grid;grid-template-columns:1fr 1fr;gap:18px 34px}
.rule{display:flex;gap:12px}
.rule .i{flex:0 0 22px;height:22px;border-radius:50%;background:var(--ink);color:#fff;font-size:11px;display:flex;align-items:center;justify-content:center;font-family:Georgia,serif;margin-top:2px}
.rule h4{margin:0 0 3px;font-size:13.5px;font-weight:700}
.rule p{margin:0;font-size:12.8px;color:var(--muted);line-height:1.65}
.wt{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
.wt span{font-size:11.5px;color:var(--ink2);background:#f4f5f7;border:1px solid var(--line);border-radius:20px;padding:3px 11px}
.wt span b{color:var(--accent);font-weight:700}
.tl{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.tl div{background:#fff;padding:16px 18px}
.tl .tm{font-size:11.5px;color:var(--accent);font-weight:700;letter-spacing:.04em}
.tl .tx{font-size:13px;margin-top:5px;color:var(--ink2);line-height:1.55}
.top5{background:#fff;border:1px solid var(--line);border-radius:12px;padding:6px 0;margin:0;list-style:none}
.top5 li+li{border-top:1px solid #f1f2f4}
.top5 a{display:flex;align-items:center;gap:14px;padding:13px 20px;transition:background .15s}
.top5 a:hover{background:#fafafb}
.top5 .n{font-family:Georgia,serif;font-size:15px;color:var(--accent);font-weight:700;flex:0 0 26px}
.top5 .tt{flex:1;font-size:14px;font-weight:600;line-height:1.45}
.top5 .s{font-family:Georgia,serif;font-size:15px;color:var(--ink2);font-weight:700}
.dist{background:#fff;border:1px solid var(--line);border-radius:12px;padding:20px 24px 16px}
.dist-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:14px;flex-wrap:wrap}
.dist-head b{font-size:13.5px}
.dist-head span{font-size:11.5px;color:var(--faint)}
.drow{display:grid;grid-template-columns:86px 1fr 62px 50px 74px;align-items:center;gap:12px;padding:7px 0}
.dn{font-size:12.8px;color:var(--ink2);font-weight:600}
.dtrack{height:10px;background:#eef0f3;border-radius:5px;overflow:hidden}
.dtrack i{display:block;height:100%;background:linear-gradient(90deg,#4a8fc0,#1d5c8f);border-radius:5px}
.dv{font-family:Georgia,serif;font-size:13px;font-weight:700;text-align:right;color:var(--ink)}
.dv small{font-family:inherit;font-size:10.5px;font-weight:400;color:var(--muted);margin-left:2px}
.dp{font-family:Georgia,serif;font-size:11.5px;color:var(--muted);text-align:right}
.da{font-size:11px;color:var(--faint);text-align:right}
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
.list{margin-top:18px}
.card{display:grid;grid-template-columns:58px minmax(0,1fr) 176px;gap:20px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:22px 24px 20px;margin-bottom:12px;transition:border-color .18s,box-shadow .18s;scroll-margin-top:96px}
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
footer{margin:48px 0 0;padding:28px 0 44px;border-top:1px solid var(--line);color:var(--muted);font-size:12px;line-height:1.8}
footer b{color:var(--ink2);font-weight:600}
.fgrid{display:grid;grid-template-columns:1.5fr 1fr;gap:30px}
.fgrid p{margin:0 0 6px}
.totop{position:fixed;right:22px;bottom:22px;width:40px;height:40px;border-radius:20px;background:var(--ink);color:#fff;border:none;font-size:15px;cursor:pointer;opacity:0;pointer-events:none;transition:opacity .2s;z-index:40}
.totop.show{opacity:.92;pointer-events:auto}
@media(max-width:900px){
  .hero{padding:38px 0 26px}.hero h1{font-size:30px}
  .stats{grid-template-columns:repeat(2,1fr)}
  .rules{grid-template-columns:1fr}.fgrid{grid-template-columns:1fr}
  .card{grid-template-columns:42px minmax(0,1fr);gap:14px;padding:18px;scroll-margin-top:132px}
  .score{grid-column:1/-1;border-left:none;border-top:1px solid #f0f1f3;padding-left:0;padding-top:14px;flex-direction:row;align-items:center;gap:18px}
  .score .sc-wrap{flex:0 0 auto}
  .score .bars{flex:1;display:grid;grid-template-columns:1fr 1fr;gap:4px 14px}
  .sc-num{font-size:26px}.rank{font-size:22px}.main h3{font-size:16px}.sm{font-size:13.2px}
  .search{margin-left:0;width:100%}.search input{width:100%}
  .filters{padding:9px 0}.top5 .tt{font-size:13px}
  .drow{grid-template-columns:74px 1fr 52px 42px}
  .da{display:none}
}
@media(max-width:680px){.sec{flex-direction:column;align-items:flex-start;gap:5px}.sec .note{line-height:1.5}}
@media(max-width:480px){
  .wrap{padding:0 16px}.hero h1{font-size:26px}.hero .sub{font-size:14px}
  .hero .sub .line+.line{margin-top:7px}
  .stat{padding:16px}.stat .v{font-size:24px}
  .card{grid-template-columns:34px minmax(0,1fr);padding:16px 14px;scroll-margin-top:148px}
  .rank{font-size:19px}.tier{width:24px;height:18px;font-size:9.5px}
  .dist{padding:16px 14px}.drow{grid-template-columns:64px 1fr 46px;gap:8px}.dp{display:none}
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
    group('tier').forEach(function(x){var on=x.dataset.tier===state.tier;x.classList.toggle('on',on);x.setAttribute('aria-pressed',on)});
    group('cat').forEach(function(x){var on=x.dataset.cat===state.cat;x.classList.toggle('on',on);x.setAttribute('aria-pressed',on)});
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
      if(b.dataset.tier!=null){state.tier=b.dataset.tier;}
      else{state.cat=(b.dataset.cat===state.cat&&b.dataset.cat!=='ALL')?'ALL':b.dataset.cat;}
      sync();apply();
    });
  });
  input.addEventListener('input',function(){state.q=input.value.trim().toLowerCase();apply()});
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
<meta name="description" content="{title}：{label}（{period_val}）全球 AI 要闻精选，按事件影响力、行业关注度、时效性、传播热度四维加权筛选排序的 {total} 条。">
<title>{title}</title>
<style>{CSS}</style>
</head>
<body>

<header class="hero">
  <div class="wrap">
    <div class="kicker">AI Industry Trends · {days}-Day Rolling</div>
    <h1>{title}</h1>
    <p class="sub"><span class="line">{label} · 全球 AI 要闻精选。</span><span class="line">从事件影响力、行业关注度、时效性与传播热度四个维度加权评分，去重后保留 {total} 条，<span class="nw">按热点价值从高到低排列。</span></span></p>
    <div class="hmeta">
      <span>报告类型　<b>{label}</b></span>
      <span>统计区间　<b>{period_val}</b></span>
      <span>数据截至　<b>{now_full}</b></span>
      <span>入选　<b>{total} 条</b></span>
    </div>
    <div class="rule-top"></div>
  </div>
</header>

<div class="wrap">
  <section class="stats" aria-label="报告概览">
    <div class="stat"><div class="k">入选条目</div><div class="v">{total}<small>条</small></div><div class="d">去重后保留，上限 {max_items} 条</div></div>
    <div class="stat"><div class="k">S级 · 全局影响</div><div class="v">{cnt["S"]}<small>条</small></div><div class="d">综合热度 ≥ 90</div></div>
    <div class="stat"><div class="k">覆盖赛道</div><div class="v">{len(cat_stat)}<small>个</small></div><div class="d">模型、产品、算力、资本、监管等</div></div>
    <div class="stat"><div class="k">信源机构</div><div class="v">{len(sources)}<small>家</small></div><div class="d">官方发布与主流科技媒体为主</div></div>
  </section>

  <div class="sec"><h2>筛选与排序规则</h2><span class="note">方法论 · 可复现</span></div>
  <section class="panel">
    <div class="rules">
      <div class="rule"><div class="i">1</div><div><h4>时间窗口</h4><p>{esc(window_text)}</p></div></div>
      <div class="rule"><div class="i">2</div><div><h4>四维加权评分</h4><p>每个维度按 0—100 打分，加权合成综合热度，满分 100。权重向事件影响力倾斜，兼顾传播热度，避免纯流量导向。</p></div></div>
      <div class="rule"><div class="i">3</div><div><h4>去重口径</h4><p>同一事件多家报道，只保留信息最完整、时点最新的信源；同一公司同一事项合并为一条；模型发布与随之而来的产品、盘面反应合并叙述。</p></div></div>
      <div class="rule"><div class="i">4</div><div><h4>信源分级</h4><p>官方博客、SEC 文件、法院判决、监管公告与主流科技媒体优先；传闻与爆料仅作线索，须有可核验链接方可入选，未证实信息在正文标注。</p></div></div>
      <div class="rule"><div class="i">5</div><div><h4>剔除标准</h4><p>无实质信息的预告与致辞、重复转载、纯榜单与评测汇总、无法核验的截图传闻，以及只有观点而无数据支撑的评论。</p></div></div>
      <div class="rule"><div class="i">6</div><div><h4>数量与分级</h4><p>上限 {max_items} 条，本次入选 {total} 条。S级为全球级事件，A级为单一主线，B级为结构性变化，C级为局部观察样本。</p></div></div>
    </div>
    <div class="wt">
      <span>事件影响力 <b>40%</b></span>
      <span>行业关注度 <b>25%</b></span>
      <span>时效性 <b>15%</b></span>
      <span>传播热度 <b>20%</b></span>
    </div>
  </section>
{tl_html}

  <div class="sec"><h2>热点前五</h2><span class="note">点击跳转至对应条目</span></div>
  <ol class="top5">{top5}</ol>

  <div class="sec"><h2>赛道分布</h2><span class="note">{total} 条 · 按入选条数排序</span></div>
  <section class="dist">
    <div class="dist-head"><b>本期条目在各赛道的分布</b><span>均分为该赛道入选条目的综合热度平均值</span></div>
    {dist_rows}
  </section>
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
      <p><b>口径说明</b>　统计窗口为 {period_val}，窗口内的模型发布、产品上线、融资与监管信息均以可核验的公开报道为准；同一事件仍在演进，后续可能与本报告存在差异。</p>
      <p><b>免责声明</b>　本报告由公开信息整理生成，用于信息聚合与阅读参考，不构成投资建议。链接均指向原始报道或官方公告，版权归原发布方所有。</p>
    </div>
    <div>
      <p><b>报告信息</b></p>
      <p>报告类型：{label}</p>
      <p>统计区间：{period_val}</p>
      <p>生成时间：{now_full}</p>
      <p>排序方式：四维加权综合热度降序</p>
      <p>条目数量：{total} 条（上限 {max_items} 条）</p>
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
    open(out, "w", encoding="utf-8").write(html_doc)

    data_out = None
    if not args.no_emit_data:
        data_out = os.path.splitext(out)[0] + ".json"
        payload = dict(data)
        payload["preset"] = "custom"
        payload["as_of"] = today.strftime("%Y-%m-%d")
        payload["generated_at"] = end.strftime("%Y-%m-%d %H:%M:%S")
        json.dump(payload, open(data_out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print("title", title, "|", filename)
    print("window", window_text)
    print("total", total, cnt, "| S+A %.1f%%" % sa, "| sources", len(sources))
    print("cats", [(c[0], c[1]) for c in cat_stat])
    print("wrote", out, len(html_doc.encode("utf-8")), "bytes")
    for w in warnings[:8]:
        print("WARN", w)
    print("REPORT_OK", json.dumps({
        "file": out, "total": total, "tiers": cnt, "sa_ratio": sa,
        "categories": [c[0] for c in cat_stat], "sources": len(sources),
        "dropped_duplicates": len(dropped)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
