# -*- coding: utf-8 -*-
"""AI 产业动态 · 交付前结构校验

用法：
    python check_ai_brief.py "AI 产业动态 20261214.html"

检查：卡片数量与锚点、七分类白名单、必填字段、占位链接、外部资源引用、
热点前五跳转、分级分布是否异常。全部通过输出 CHECK_OK，否则 CHECK_FAIL。
"""
import os
import re
import sys
from urllib.parse import urlparse

CATS = {"模型前沿", "产品应用", "算力芯片", "资本并购", "政策监管", "开源生态", "研究突破"}
# 占位域名与搜索页口径，与 build_ai_brief.py 保持一致
PLACEHOLDER = re.compile(
    r"example\.(com|net|org)|your-?domain|xxx\.(com|net|org)|test\.(com|net|org)|foo\.(com|net|org)|localhost", re.I)
SEARCH_PAGE = re.compile(r"([?&]q=|[?&]wd=|(^|/)search)", re.I)


def main():
    if len(sys.argv) < 2:
        print("用法: python check_ai_brief.py <report.html>")
        return 2
    path = sys.argv[1]
    if not os.path.isfile(path):
        print("ERROR 文件不存在:", path)
        return 1
    h = open(path, encoding="utf-8").read()
    errors, warns = [], []

    if "<!DOCTYPE html>" not in h:
        errors.append("缺少 DOCTYPE")
    if not re.search(r"<title>[^<]*AI 产业动态", h):
        errors.append("标题不含「AI 产业动态」")
    if "<style>" not in h:
        errors.append("缺少内联样式")
    if re.search(r'<link[^>]+rel=["\']stylesheet', h, re.I):
        errors.append("引用了外部样式表")
    if re.search(r'<script[^>]+src=', h, re.I):
        errors.append("引用了外部脚本")
    if re.search(r'<img[^>]+src=["\']https?://', h, re.I):
        errors.append("引用了外链图片")

    ids = re.findall(r'<article class="card[^"]*" id="r(\d+)"', h)
    cards = h.count('<article class="card')
    if cards == 0:
        errors.append("没有条目卡片")
    if len(set(ids)) != len(ids):
        errors.append("存在重复锚点")
    if len(ids) != cards:
        errors.append("锚点数量 %d 与卡片数 %d 不一致" % (len(ids), cards))
    if ids and sorted(map(int, ids)) != list(range(1, cards + 1)):
        errors.append("锚点编号不连续")
    if cards > 64:
        errors.append("条目数超过上限 64：%d" % cards)

    tiers = {t: len(re.findall(r'<article class="card t-%s"' % t, h)) for t in "SABC"}
    if sum(tiers.values()) != cards:
        errors.append("分级标记数量与卡片数不一致")
    if tiers["S"] == 0:
        warns.append("S 级为 0，检查是否打分过紧")
    if tiers["S"] > 10:
        warns.append("S 级超过 10 条，检查锚点是否放水")
    sa = (tiers["S"] + tiers["A"]) * 100.0 / cards if cards else 0
    if not (12 <= sa <= 45):
        warns.append("S+A 占比 %.1f%%，偏离常见区间 12%%—45%%" % sa)

    hrefs = set(re.findall(r'href="#(r\d+)"', h))
    dangling = hrefs - set("r" + i for i in ids)
    if dangling:
        errors.append("热点前五存在悬空锚点：%s" % "、".join(sorted(dangling)))

    maps = re.findall(r'data-cat="([^"]+)"', h)
    bad = sorted({c for c in maps if c not in CATS and c != "ALL"})
    if bad:
        errors.append("出现非七类分类：%s" % "、".join(bad))

    for name, pattern in (("摘要", r'<p class="sm">(.+?)</p>'),
                          ("热点价值", r'<div class="value">.*?<p>(.+?)</p>'),
                          ("标题", r'<h3>(.+?)</h3>'),
                          ("时间", r'<span class="time">(.+?)</span>'),
                          ("来源", r'<span class="src">(.+?)</span>')):
        vals = re.findall(pattern, h, re.S)
        if len(vals) != cards:
            errors.append("%s 数量 %d 与卡片数 %d 不一致" % (name, len(vals), cards))
        if any(not v.strip() for v in vals):
            errors.append("存在空的%s" % name)

    links = re.findall(r'<a class="go" href="([^"]+)"', h)
    if len(links) != cards:
        errors.append("原文链接数量 %d 与卡片数 %d 不一致" % (len(links), cards))
    for u in links:
        if not u.startswith(("http://", "https://")):
            errors.append("原文链接不是绝对地址：%s" % u[:60])
        if PLACEHOLDER.search(u):
            errors.append("原文链接仍是占位地址：%s" % u[:60])
        if SEARCH_PAGE.search(u):
            errors.append("原文链接指向搜索结果页：%s" % u[:60])
        if not urlparse(u).path or urlparse(u).path == "/":
            errors.append("原文链接指向首页：%s" % u[:60])

    if "数据截至" not in h:
        errors.append("缺少「数据截至」时点说明")

    for e in errors:
        print("ERROR", e)
    for w in warns:
        print("WARN", w)
    if errors:
        print("CHECK_FAIL", "errors=%d warns=%d cards=%d" % (len(errors), len(warns), cards))
        return 1
    print("CHECK_OK cards=%d tiers=%s sa=%.1f%% warns=%d" % (cards, tiers, sa, len(warns)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
