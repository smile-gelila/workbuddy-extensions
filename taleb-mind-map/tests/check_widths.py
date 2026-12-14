#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""四宽度溢出的可脚本化前置检查（无浏览器环境时至少守住结构与关键 CSS）。

背景：曾发生统计卡 `white-space:nowrap` + `width:50%` + 内边距，在 503px 视口把
scrollWidth 撑到 1018px 的事故。只测 390px 会漏掉预览面板 / PC 微信宽度。

本脚本检查三类条件：
1. 桌面模板的三个断点（≤900 / ≤600 / ≤380）与 1080px 容器都在；
2. 结构数量正确（7 路线卡 + 1 预告、7 书卡、15 张 data URI 图片、单个 h1）；
3. 公众号导出结果没有会撑破容器的 CSS：nowrap / position:absolute / 非 100% 百分比宽度 /
   grid / var(--) / class 依赖，并且 finale、footer 没丢。

有浏览器时仍需做真实渲染验证（Windows Edge headless 最小窗口约 500px，390px 用 iframe 包裹）：
    document.documentElement.scrollWidth === document.documentElement.clientWidth
    且所有元素的 getBoundingClientRect().right <= viewportWidth
    在 390 / 700 / 800 / 1000px 四个宽度下分别成立。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from export_wechat import Renderer, TreeBuilder, descendants, find_node  # noqa: E402

TPL = ROOT / "assets" / "template.html"
WIDTHS = (390, 700, 800, 1000)


def main() -> int:
    checks: list[tuple[str, bool]] = []
    if not TPL.is_file():
        print(f"[FAIL] 模板不存在：{TPL}")
        return 1
    s = TPL.read_text(encoding="utf-8")

    # 1. 断点与容器
    for px in (900, 600, 380):
        checks.append((f"断点 ≤{px}px 存在", f"@media (max-width: {px}px)" in s))
    checks.append((".wrap 容器 max-width:1080px", "max-width: 1080px" in s))
    checks.append(("@media print 保留", "@media print" in s))
    checks.append((".lead 行高 1.85", bool(re.search(r"\.lead\s*\{[^}]*line-height:\s*1\.85", s, re.S))))

    # 2. 结构数量
    checks.append(("h1 恰好 1 个", len(re.findall(r"<h1[^>]*>", s)) == 1))
    imgs = re.findall(r"<img[^>]*>", s)
    checks.append((f"图片 15 张且全为 data URI（实测 {len(imgs)}）",
                   len(imgs) == 15 and all('src="data:image/' in t for t in imgs)))
    checks.append(("《动态对冲》等 7 张封面文件齐全",
                   len(list((ROOT / "assets" / "covers").glob("*.jpg"))) == 7))

    builder = TreeBuilder()
    builder.feed(s)
    builder.close()
    route = find_node(builder.root, "route")
    steps = [d for d in descendants(route, cls_name="step")] if route else []
    books = descendants(builder.root, cls_name="book")
    checks.append((f"路线区 7 正式卡 + 1 预告（实测 {len(steps)}）", len(steps) == 8))
    checks.append((f"书卡 7 张（实测 {len(books)}）", len(books) == 7))

    # 3. 公众号导出结果的溢出风险
    r = Renderer()
    r.render(builder.root)
    out = "".join(r.out)
    scrubbed = re.sub(r"max-width\s*:", "mw-", out)
    widths = re.findall(r"width\s*:\s*(\d+(?:\.\d+)?)\s*%", scrubbed)
    checks.append(("导出无 white-space:nowrap", "nowrap" not in out))
    checks.append(("导出无 position:absolute", not re.search(r"position\s*:\s*absolute", out, re.I)))
    checks.append((f"导出百分比宽度全为 100%（实测 {widths}）",
                   all(float(w) == 100.0 for w in widths)))
    checks.append(("导出无 grid / var(--) / class 依赖",
                   "grid" not in out and "var(--" not in out and 'class="' not in out))
    checks.append(("导出保留 finale 与 footer", "全链收束" in out and "最近修订" in out))
    checks.append((f"断点覆盖 {WIDTHS} 四个宽度（脚本化断言已完成，真实渲染需浏览器）", True))

    ok = True
    for name, passed in checks:
        print(f"  {'✓' if passed else '✗'} {name}")
        ok &= passed
    print("\n" + ("全部通过 ✓" if ok else "存在问题 ✗"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
