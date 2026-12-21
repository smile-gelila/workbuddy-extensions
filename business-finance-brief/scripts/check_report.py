# -*- coding: utf-8 -*-
"""交付前校验生成的 HTML 报告：结构顺序、锚点、时间戳、分类、涨跌配色与刻度。

用法：
    python check_report.py "商业财经简报 日报 20261210.html"
    python check_report.py <文件> --json      # 额外输出一行 CHECK_OK <json>

结论分三级：ERROR 必修（交付不合格）、WARN 需人判断、PASS 通过。
有 ERROR 时以退出码 1 结束。
"""
import argparse
import json
import re
import sys

CATS = ("宏观政策", "海外市场", "资本市场", "公司动态", "产业科技", "消费地产", "机构观点")
ALLOWED_CATS = CATS + ("其他",)  # --lax 产物允许「其他」，但需告警并人工重新归类
TIERS = "SABC"


def check(path):
    with open(path, encoding="utf-8") as f:
        s = f.read()
    errors, warns = [], []

    def err(m):
        errors.append(m)

    def warn(m):
        warns.append(m)

    # ---------------------------------------------------------------- 骨架
    if not s.lstrip()[:15].lower().startswith("<!doctype html>"):
        err("缺少 <!DOCTYPE html>")
    if 'lang="zh-CN"' not in s:
        err('缺少 lang="zh-CN"')
    if 'name="viewport"' not in s:
        warn("缺少 viewport meta，移动端会按桌面宽度缩放")
    if "<title>" not in s or "<h1>" not in s:
        err("缺少 <title> 或 <h1>")

    # 外部资源：单文件自包含，只允许条目里的 <a href>
    ext = re.findall(r'<(?:link|script|img|iframe)[^>]+(?:src|href)="(https?://[^"]+)"', s)
    ext += re.findall(r'@import\s+url\(["\']?(https?://[^)"\']+)', s)
    for u in re.findall(r'url\(\s*["\']?(https?://[^)"\']+)', s):
        if u not in ext:
            ext.append(u)
    for u in re.findall(r'<(?:video|audio|source|object)[^>]+(?:src|data)=["\'](https?://[^"\']+)', s):
        if u not in ext:
            ext.append(u)
    if ext:
        err("引用了外部资源（应单文件自包含）：%s" % ext[:3])

    # 板块顺序（与 design.md 一致；关键时点在没有 key_times 时允许缺失）
    marks = [("标题区", '<header class="hero"'), ("概览四宫格", 'class="stats"'),
             ("筛选规则", "筛选与排序规则"), ("关键时点", "· 关键时点"),
             ("热点前五", "热点前五"), ("筛选栏", 'class="filters"'),
             ("条目列表", '<div class="list"'), ("页脚", "<footer>"),
             ("回顶部", 'id="totop"')]
    pos = [(name, s.find(key)) for name, key in marks]
    missing = [n for n, p in pos if p < 0 and n != "关键时点"]
    if missing:
        err("缺少板块：%s" % "、".join(missing))
    else:
        ordered = [(n, p) for n, p in pos if p >= 0]
        if [p for _, p in ordered] != sorted(p for _, p in ordered):
            err("板块顺序异常：%s" % " → ".join(n for n, _ in ordered))
    mkt = s.find('<section class="mkt"')
    filters = s.find('class="filters"')
    if mkt > 0:
        top5 = s.find("热点前五")
        if not (0 < top5 < mkt < filters):
            err("「中美证券市场行情」应位于热点前五之后、筛选栏之前")

    # ---------------------------------------------------------------- 版式细节
    sub = re.search(r'<p class="sub">(.*?)</p>', s, re.S)
    if not sub:
        err("缺少副标题 .sub")
    else:
        inner = sub.group(1)
        if inner.count('class="line"') != 2:
            err("副标题应为两个 .line 块")
        if "<br" in inner:
            err("副标题用了 <br>，应改为 .line 块")
        if 'class="nw"' not in inner:
            err("副标题缺少 .nw 不折行包裹")
    if "white-space:nowrap" not in s:
        err(".nw 缺少 white-space:nowrap")
    if "max-width:720px" in s:
        err(".hero .sub 被改回 720px，会导致副标题提前折行")

    mt = re.search(r"数据截至　<b>([^<]+)</b>", s)
    if not mt:
        err("缺少「数据截至」")
    elif not re.fullmatch(r"\d{4}年\d{1,2}月\d{1,2}日 \d{2}:\d{2}:\d{2}", mt.group(1)):
        err("「数据截至」不是年月日时分秒：%s" % mt.group(1))

    # ---------------------------------------------------------------- 卡片与锚点
    cards = re.findall(r'<article class="card t-([SABC])" id="r(\d+)"', s)
    n = len(cards)
    if n == 0:
        err("没有条目卡片")
        return errors, warns
    if n > 64:
        err("条目数 %d 超过上限 64" % n)
    ids = [rid for _, rid in cards]
    if len(set(ids)) != len(ids):
        err("卡片 id 重复")
    if [int(x) for x in ids] != list(range(1, n + 1)):
        err("卡片 id 不是从 r1 起连续编号")
    hrefs = set(re.findall(r'href="#(r\d+)"', s))
    dangling = hrefs - {"r" + i for i in ids}
    if dangling:
        err("锚点指向不存在的卡片：%s" % sorted(dangling)[:3])
    if len(hrefs) < min(5, n):
        warn("「热点前五」锚点数不足 %d" % min(5, n))

    tiers = {t: sum(1 for x, _ in cards if x == t) for t in TIERS}
    if tiers["S"] == 0:
        warn("S 级为 0：确认当日确无全球定价级事件，或打分过紧")
    if n >= 20:
        ratio = (tiers["S"] + tiers["A"]) * 100.0 / n
        if not 15 <= ratio <= 40:
            warn("S+A 占比 %.1f%%，偏离 15—40%% 的参考区间" % ratio)

    # ---------------------------------------------------------------- 分类
    raw_cats = re.findall(r'data-cat="([^"]*)"', s)
    cats = [c for c in dict.fromkeys(raw_cats) if c != "ALL"]
    bad = [c for c in cats if c not in ALLOWED_CATS]
    if bad:
        err("存在非七类标签：%s" % bad)
    if "其他" in cats:
        warn("存在「其他」分类：多为 --lax 归类的产物，需人工重新归入七类后再严格交付")
    strict_cats = [c for c in cats if c != "其他"]
    if len(strict_cats) > len(CATS):
        err("七类标签数 %d 超过 7" % len(strict_cats))
    if 'data-cat="ALL"' not in s:
        err("分类筛选缺少「全部分类」复位入口，选中后无法取消")

    # ---------------------------------------------------------------- 行情图表
    if mkt > 0:
        if not re.search(r"\.mbar i\.up\{left:50%", s):
            err("上涨条形没有从零轴向右")
        if not re.search(r"\.mbar i\.dn\{right:50%", s):
            err("下跌条形没有从零轴向左")
        if "#15784f" not in s:
            err("缺少下跌墨绿 #15784f（涨红跌绿）")
        axes = re.findall(r'<div class="maxis"[^>]*>(.*?)</div>', s, re.S)
        for idx, axis_html in enumerate(axes, 1):
            nums = []
            for lab in re.findall(r"<span>([^<]+)</span>", axis_html):
                try:
                    nums.append(abs(float(lab.replace("%", "").replace("−", "-").replace("+", ""))))
                except ValueError:
                    pass
            if len(nums) >= 2 and abs(nums[0] - nums[-1]) > 1e-9:
                err("第 %d 个行情面板刻度不对称：%s vs %s" % (idx, nums[0], nums[-1]))
        widths = [float(x) for x in
                  re.findall(r'class="mbar"><i class="\w+" style="width:([\d.]+)%', s)]
        if widths and any(abs(w - 50.0) < 1e-9 for w in widths):
            warn("存在满格条形（宽度 50%），确认不是极端值被截断（看刻度是否覆盖最大涨跌幅）")
        if len(re.findall(r'class="mkt-kpi"', s)) not in (0, 4):
            warn("KPI 卡不是 4 张")

    # ---------------------------------------------------------------- 安全与打印
    if re.search(r"<img[^>]+onerror=", s, re.I):
        err("发现未转义的内联事件，window_text 等字段可能有注入")
    if "@media print" not in s:
        warn("缺少打印样式")
    if "scroll-margin-top" not in s:
        warn("卡片缺少 scroll-margin-top，锚点跳转会盖住标题")

    return errors, warns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--json", action="store_true", help="额外输出 CHECK_OK <json>")
    args = ap.parse_args()

    errors, warns = check(args.path)
    for m in errors:
        print("ERROR", m)
    for m in warns:
        print("WARN ", m)
    if errors:
        print("CHECK_ERR %d error(s), %d warning(s)" % (len(errors), len(warns)))
        return 1
    print("PASS  %d warning(s)" % len(warns))
    if args.json:
        print("CHECK_OK", json.dumps({"file": args.path, "errors": 0,
                                      "warnings": warns}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
