# -*- coding: utf-8 -*-
"""A股复盘简报交付前校验：骨架顺序、导航锚点、图表容器、单文件自包含、日期一致、涨跌配色、免责声明。

用法：
    python check_brief.py "A股复盘简报 20261214.html"
    python check_brief.py assets/template.html
    python check_brief.py <文件> --json      # 额外输出 BRIEF_OK <json>（默认通过时也会打印）

结论分三级：ERROR 必修（交付不合格）、WARN 需人判断、PASS 通过。
有 ERROR 时以退出码 1 结束；通过时打印 PASS 与 BRIEF_OK <json>。
"""
import argparse
import json
import os
import re
import sys

DISCLAIMER = ("以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。"
              "任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。"
              "过往表现不预示未来收益。")

SECTION_TITLES = ["结论先行", "市场概览", "盘面主线", "资金面", "技术面", "驱动与日历", "后市研判", "数据来源与口径说明"]
CHART_IDS = ["chartIndex", "chartSectorUp", "chartSectorDown", "chartFlowIn", "chartFlowOut", "chartKline", "chartMargin"]
TAG_PAIRS = ["div", "section", "table", "thead", "tbody", "tr", "th", "td", "nav", "header",
             "span", "a", "ul", "ol", "li", "p", "h1", "h2", "h3", "style", "script"]


def _rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _strip_tags(html):
    txt = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", "", txt.replace("\u3000", ""))


def _is_red(rgb):
    r, g, b = rgb
    return r >= 150 and r > g + 60 and r > b + 60


def _is_green(rgb):
    r, g, b = rgb
    return g >= 100 and g > r + 30 and g > b


def check(path):
    with open(path, encoding="utf-8") as f:
        s = f.read()
    errors, warns = [], []

    def err(m):
        errors.append(m)

    def warn(m):
        warns.append(m)

    # ------------------------------------------------------------ 骨架
    if not s.lstrip()[:20].lower().startswith("<!doctype html>"):
        err("缺少 <!DOCTYPE html>（文件必须以它开头）")
    if 'lang="zh-CN"' not in s:
        err('缺少 lang="zh-CN"')
    if not re.search(r'<meta charset="utf-?8"', s, re.I):
        err("缺少 UTF-8 声明 <meta charset>")
    if 'name="viewport"' not in s:
        warn("缺少 viewport meta，移动端会按桌面宽度缩放")
    titles = re.findall(r"<title>(.*?)</title>", s, re.S)
    if not titles or not titles[0].strip():
        err("缺少 <title>")
    h1s = re.findall(r"<h1[^>]*>([\s\S]*?)</h1>", s)
    if len(h1s) != 1:
        err("应有且仅有一个 <h1>（当前 %d 个）" % len(h1s))

    # 去掉脚本内容后再做 HTML 层扫描（ECharts 压缩源码里含大量符号，会干扰计数）
    html_only = re.sub(r"<script>[\s\S]*?</script>", "<script></script>", s)
    styles = "\n".join(re.findall(r"<style>([\s\S]*?)</style>", s))

    # ------------------------------------------------------------ 单文件自包含
    ext = []
    if re.search(r"<script[^>]+src=", html_only, re.I):
        ext.append("<script src>")
    ext += re.findall(r'<link[^>]+href="(https?://[^"]+)"', html_only, re.I)
    ext += re.findall(r'<(?:img|iframe|audio|video|source|object|embed)[^>]+(?:src|data)="(https?://[^"]+)"', html_only, re.I)
    ext += re.findall(r'@import\s+(?:url\()?\s*["\']?(https?://[^)"\']+)', styles, re.I)
    ext += re.findall(r'url\(\s*["\']?(https?://[^)"\']+)', styles, re.I)
    if ext:
        err("引用了外部资源（应单文件自包含）：%s" % sorted(set(ext))[:3])
    blocks = re.findall(r"<script>([\s\S]*?)</script>", s)
    if len(blocks) < 2:
        err("内联脚本应为两段（ECharts 库 + 报告脚本），当前 %d 段" % len(blocks))
    elif "echarts" not in blocks[0].lower():
        err("第一段内联脚本不是 ECharts 库——模板里的图表库被删了？")
    if "__ECHARTS_INLINE__" in s:
        err("残留占位符 __ECHARTS_INLINE__，图表库未注入")
    for token in ("{{", "TODO", "待补充", "此处填写"):
        if token in s:
            err("残留占位符 / 未完成标记：%s" % token)

    # ------------------------------------------------------------ 标签配平
    for tag in TAG_PAIRS:
        op = len(re.findall(r"<%s(?:\s|>)" % tag, html_only))
        cl = len(re.findall(r"</%s>" % tag, html_only))
        if op != cl:
            err("标签 <%s> 不配平：开 %d / 闭 %d" % (tag, op, cl))

    # ------------------------------------------------------------ 骨架顺序
    marks = [("顶部导航", 'id="topnav"'), ("标题区", '<header class="hero card"'), ("结论先行", 'class="verdict card"'),
             ("市场概览", 'id="sec1"'), ("盘面主线", 'id="sec2"'), ("资金面", 'id="sec3"'), ("技术面", 'id="sec4"'),
             ("驱动与日历", 'id="sec5"'), ("后市研判", 'id="sec6"'), ("来源与口径", 'id="sec7"'),
             ("免责声明", 'class="disclaimer"'), ("回到顶部", 'id="totop"')]
    pos = [(n, s.find(k)) for n, k in marks]
    missing = [n for n, p in pos if p < 0]
    if missing:
        err("缺少板块：%s" % "、".join(missing))
    else:
        ps = [p for _, p in pos]
        if ps != sorted(ps):
            err("板块顺序异常：%s" % " → ".join(n for n, _ in sorted(pos, key=lambda x: x[1])))
    if 'id="verdict"' not in s and "结论先行" in s:
        warn('结论卡缺少 id="verdict"，导航「结论」锚点会失效')

    h2s = [_strip_tags(t) for t in re.findall(r"<h2[^>]*>([\s\S]*?)</h2>", s)]
    cursor = 0
    for title in SECTION_TITLES:
        hit = None
        for i in range(cursor, len(h2s)):
            if h2s[i].startswith(title):
                hit = i
                break
        if hit is None:
            err("缺少或错序的二级标题：%s（现有 h2：%s）" % (title, " / ".join(h2s[:10])))
        else:
            cursor = hit + 1
    for n in range(1, 8):
        m = re.search(r'<section class="sec card" id="sec%d">([\s\S]*?)</section>' % n, s)
        if not m:
            err('缺少章节容器 <section class="sec card" id="sec%d">' % n)
        elif not re.search(r'<div class="sec-no">0%d</div>' % n, m.group(1)):
            err("章节 %02d 的编号 .sec-no 不是 0%d" % (n, n))

    # ------------------------------------------------------------ 顶部导航
    ids = set(re.findall(r'id="([^"]+)"', html_only))
    nav = re.search(r"<nav\b[\s\S]*?</nav>", html_only)
    if nav:
        nav_html = nav.group(0)
        hrefs = re.findall(r'href="#([^"]+)"', nav_html)
        if len(hrefs) < 8:
            err("顶部导航链接不足 8 个（结论 + 01—07），当前 %d 个" % len(hrefs))
        for h in hrefs:
            if h not in ids:
                err("导航锚点 #%s 指向不存在的 id" % h)
        for ds in re.findall(r'data-sec="([^"]+)"', nav_html):
            if ds not in ids:
                err('导航 data-sec="%s" 指向不存在的 id' % ds)
            elif ds not in hrefs:
                err('导航 data-sec="%s" 没有对应的 href 链接' % ds)
        for need in ("verdict", "sec1", "sec2", "sec3", "sec4", "sec5", "sec6", "sec7"):
            if need not in hrefs:
                err("导航缺少指向 #%s 的链接" % need)
        if 'href="#top"' not in nav_html:
            err('导航缺少回到页首的 href="#top"')
    else:
        err("缺少 <nav> 顶部导航")
    if "top" not in ids:
        err('缺少 id="top"（回到顶部锚点目标）')
    totop = re.search(r'<a\b[^>]*id="totop"[^>]*>', html_only)
    if not totop or 'href="#top"' not in totop.group(0):
        err('回到顶部按钮应形如 <a href="#top" class="totop" id="totop">')

    # ------------------------------------------------------------ 图表容器与交互
    app = blocks[-1] if blocks else ""
    for cid in CHART_IDS:
        if len(re.findall(r'id="%s"' % cid, html_only)) != 1:
            err('图表容器 id="%s" 缺失或重复' % cid)
        if ("'%s'" % cid) not in app:
            err("报告脚本未引用图表容器 '%s'" % cid)
    for box, chart in (("klineBox", "chartKline"), ("marginBox", "chartMargin")):
        m = re.search(r'id="%s"([\s\S]*?)<p class="src">' % box, s)
        if not m:
            err('缺少图表/表格切换容器 id="%s"' % box)
            continue
        seg = m.group(1)
        if 'data-view="chart"' not in seg or 'data-view="table"' not in seg:
            err('%s 需要同时包含 data-view="chart" 与 data-view="table" 两个视图' % box)
        if seg.count("<tbody") < 1 or seg.count("<tr") < 5:
            err("%s 的表格视图缺少数据行（至少 5 行）" % box)
        if "toggle" not in s[:s.find('id="%s"' % box)][-400:]:
            warn('%s 前未见 .toggle 切换按钮（图/表切换入口）' % box)
    if len(re.findall(r'class="toggle"', html_only)) < 2:
        err("图/表切换按钮 .toggle 少于 2 组")
    if "echarts.init" not in app or "setOption" not in app:
        err("报告脚本缺少 echarts.init / setOption 调用")

    # ------------------------------------------------------------ 来源、免责声明
    src_n = len(re.findall(r'class="src"', html_only))
    if src_n < 8:
        err("数据来源标注 class=\"src\" 仅 %d 处，关键数字须随文标注来源与时点" % src_n)
    elif src_n < 14:
        warn("数据来源标注仅 %d 处，确认每个图表与关键数据块都标了来源与时点" % src_n)
    if 'class="disclaimer"' not in html_only:
        err("缺少免责声明区块 .disclaimer")
    if DISCLAIMER not in s:
        err("固定免责声明缺失或被改写（须与中文模板逐字一致）")
    if "数据来源" not in s:
        err("缺少「数据来源」口径说明")

    # ------------------------------------------------------------ 涨跌配色（红涨绿跌）
    up = re.search(r"--up:\s*(#[0-9a-fA-F]{3,6})", styles)
    down = re.search(r"--down:\s*(#[0-9a-fA-F]{3,6})", styles)
    if not up or not down:
        err("CSS 变量 --up / --down 缺失，无法确认红涨绿跌")
    else:
        if not _is_red(_rgb(up.group(1))):
            err("--up 不是红色（%s），不符合 A 股红涨绿跌" % up.group(1))
        if not _is_green(_rgb(down.group(1))):
            err("--down 不是绿色（%s），不符合 A 股红涨绿跌" % down.group(1))
    jm = re.search(r"UP\s*=\s*'(#[0-9a-fA-F]{6})'\s*,\s*DOWN\s*=\s*'(#[0-9a-fA-F]{6})'", app)
    if not jm:
        err("图表脚本缺少 UP / DOWN 颜色常量")
    else:
        if not _is_red(_rgb(jm.group(1))) or not _is_green(_rgb(jm.group(2))):
            err("图表脚本 UP / DOWN 颜色不是红涨绿跌（%s / %s）" % (jm.group(1), jm.group(2)))

    # ------------------------------------------------------------ 版式要点
    if "minmax(0,1fr)" not in styles:
        warn("网格未使用 minmax(0,1fr)：窄屏下含表格的面板可能把页面撑出横向滚动")
    for q, label in (("@media (max-width:960px)", "≤960px"), ("@media (max-width:600px)", "≤600px")):
        if q not in styles:
            warn("缺少 %s 响应式断点" % label)
    if "scroll-margin-top" not in styles:
        warn("缺少 scroll-margin-top，锚点跳转会被吸顶导航遮住标题")
    if "@media print" not in styles:
        warn("缺少打印样式 @media print")
    if "position:sticky" not in styles.replace(" ", ""):
        warn("顶部导航缺少 position:sticky")

    # ------------------------------------------------------------ 日期一致性
    title = titles[0] if titles else ""
    hero_date = re.search(r'<div class="hero-date">([\s\S]*?)</div>', html_only)
    # 主题卡的 .foot 是卡片内来源行，页面页脚是文档中最后一个 .foot
    foots = re.findall(r'<div class="foot">([\s\S]*?)</div>', html_only)
    foot_txt = foots[-1] if foots else ""
    hero_txt = hero_date.group(1) if hero_date else ""
    if not hero_date:
        err('缺少 <div class="hero-date"> 日期行')
    if not foots:
        err('缺少页脚 <div class="foot">')
    base = os.path.basename(path)
    dm = re.search(r"(\d{4})(\d{2})(\d{2})\.html?$", base, re.I)
    if dm:
        y, mo, d = dm.groups()
        dot, dash = "%s.%s.%s" % (y, mo, d), "%s-%s-%s" % (y, mo, d)
        if dot not in hero_txt:
            err("首屏日期与文件名不一致：文件名 %s，hero-date 为「%s」" % (base, hero_txt.strip()))
        if dash not in title:
            err("<title> 未包含文件名日期 %s（当前：%s）" % (dash, title.strip()))
        if dash not in foot_txt:
            err("页脚未包含文件名日期 %s" % dash)
        if "数据截至" not in foot_txt:
            err("页脚缺少「数据截至」时点")
        for mm in re.finditer(r"数据截至\s*(\d{4})-(\d{1,2})-(\d{1,2})", html_only):
            if (mm.group(1), mm.group(2).zfill(2), mm.group(3).zfill(2)) != (y, mo, d):
                err("正文「数据截至 %s-%s-%s」与文件名日期不一致" % mm.groups())
                break
        if "午盘" in hero_txt or "盘中" in hero_txt:
            warn("首屏日期行写了盘中/午盘时点：收盘复盘应以收盘为准")
    else:
        warn("文件名不是「…YYYYMMDD.html」格式，跳过日期一致性校验")

    # ------------------------------------------------------------ 首屏指数卡 ↔ 指数表 一致性
    tiles = re.findall(
        r'<div class="idx-tile (up-t|down-t)">\s*'
        r'<div class="nm">([^<]+?)\s*<code>([^<]+)</code></div>\s*'
        r'<div class="px (?:up|down)">([^<]+)</div>\s*'
        r'<div class="chg (up|down)">([^<]+)</div>',
        html_only)
    if len(tiles) != 4:
        err("首屏指数卡 .idx-tile 应为 4 张，当前识别到 %d 张" % len(tiles))
    first_tbl = re.search(r'<table class="tbl">([\s\S]*?)</table>', html_only)
    rows = {}
    if first_tbl:
        for attrs_txt in re.findall(r"<tr>([\s\S]*?)</tr>", first_tbl.group(1)):
            cells = re.findall(r"<td([^>]*)>([\s\S]*?)</td>", attrs_txt)
            if len(cells) < 5:
                continue
            txts = [_strip_tags(c[1]) for c in cells]
            code = None
            for t in txts[:3]:
                if re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", t):
                    code = t
                    break
            if code:
                rows[code] = (txts, [c[0] for c in cells])
    if not first_tbl:
        err('缺少指数行情表 <table class="tbl">')
    elif len(rows) < 8:
        warn("指数行情表只识别到 %d 行（参考模板为 10 行）" % len(rows))
    for trend_cls, name, code, px, chg_cls, chg in tiles:
        name, code, px, chg = name.strip(), code.strip(), px.strip(), chg.strip()
        parts = chg.replace("\u3000", " ").split()
        pct = parts[-1] if parts else ""
        sign = 1 if pct.startswith("+") else (-1 if pct.startswith("-") else 0)
        if sign == 0:
            err("首屏 %s 的涨跌幅无法识别：%s" % (name, chg))
        else:
            want_t, want_c = ("up-t", "up") if sign > 0 else ("down-t", "down")
            if trend_cls != want_t or chg_cls != want_c:
                err("首屏 %s 涨跌方向与配色不一致（%s，%s）" % (name, trend_cls, chg_cls))
        if code not in rows:
            err("首屏指数 %s（%s）在指数行情表中找不到对应行" % (name, code))
            continue
        txts, classes = rows[code]
        if px not in txts[2]:
            err("首屏 %s 收盘价 %s 与指数表 %s 不一致" % (name, px, txts[2]))
        if pct != txts[4]:
            err("首屏 %s 涨跌幅 %s 与指数表 %s 不一致" % (name, pct, txts[4]))
        for idx, lab in ((2, "收盘"), (3, "涨跌额"), (4, "涨跌幅")):
            if idx >= len(classes):
                continue
            cls = classes[idx]
            if sign > 0 and ("up" not in cls or "down" in cls):
                err("指数表 %s 的%s为正但未标红（class=%s）" % (name, lab, cls.strip()))
            if sign < 0 and ("down" not in cls or "up" in cls):
                err("指数表 %s 的%s为负但未标绿（class=%s）" % (name, lab, cls.strip()))

    # 警示：模板示例数据未替换
    if "2026-12-14" in s and dm and (dm.group(1), dm.group(2), dm.group(3)) != ("2026", "12", "14"):
        if "缩量普涨" in title or "存量腾挪" in s:
            err("疑似沿用了 2026-12-14 模板示例标题/数字而未替换为当日内容")
        else:
            warn("正文仍出现 2026-12-14 字样，确认只是历史对比而非模板残留")

    return errors, warns


def main():
    ap = argparse.ArgumentParser(description="A股复盘简报交付前校验")
    ap.add_argument("path")
    ap.add_argument("--json", action="store_true", help="附带完整 JSON 明细（默认也会输出 BRIEF_OK 行）")
    args = ap.parse_args()
    if not os.path.isfile(args.path):
        print("ERROR 文件不存在：%s" % args.path)
        return 2
    errors, warns = check(args.path)
    for m in errors:
        print("ERROR", m)
    for m in warns:
        print("WARN ", m)
    if errors:
        print("CHECK_ERR %d error(s), %d warning(s)" % (len(errors), len(warns)))
        return 1
    print("PASS  %d warning(s)" % len(warns))
    payload = {"file": os.path.basename(args.path), "errors": 0, "warnings": warns}
    if args.json:
        payload["size"] = os.path.getsize(args.path)
    print("BRIEF_OK", json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
