#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清洗 + 体检单文件 HTML 报告。

用途有两个：
1. **清洗**：页面被在线编辑器打开后，会在几乎每个标签上注入 `data-page-node-id`
   （以及 `data-pnid-children`）。这些属性属于编辑器内部坐标，回写进模板会污染源码、
   增大体积、让 diff 面目全非。本脚本把它们一次性剥掉。
2. **体检**：确认交付物是真正的「单文件」——所有封面/图标都是 data: URI，没有外链，
   关键 section 锚点齐全，标题层级正确。

用法：
    python clean_html.py "xxx.html"              # 只体检，打印报告
    python clean_html.py "xxx.html" --write      # 剥掉编辑器属性并原地保存
    python clean_html.py assets/template-*.html  # 一次查多个
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

EDITOR_ATTRS = [
    r"\s+data-page-node-id\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)",
    r"\s+data-pnid-children\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)",
]

# 外链：http(s) 与协议相对 //host，覆盖属性、CSS url()/@import、srcset、poster、xlink:href。
EXTERNAL_LINK_RES = [
    re.compile(r'\b(?:src|href|poster|xlink:href|action|cite)\s*=\s*["\'](?:https?:)?//[^"\']+["\']', re.I),
    re.compile(r'\burl\(\s*["\']?(?:https?:)?//[^"\')]+', re.I),
    re.compile(r'@import\s+["\']?(?:https?:)?//[^"\'\s;]+', re.I),
    re.compile(r'\bsrcset\s*=\s*["\'][^"\']*(?:https?:)?//[^"\']+["\']', re.I),
]


def find_external_links(s: str) -> list[str]:
    return [m.group(0) for pat in EXTERNAL_LINK_RES for m in pat.finditer(s)]

REQUIRED_DESKTOP = ["id=\"sec-flow\"", "id=\"sec-route\"", "id=\"sec-books\"", "class=\"page-footer\""]
REQUIRED_MOBILE = ["纳西姆·尼古拉斯·塔勒布", "五步收束", "七部原著", "七部译作", "全链收束", "最近修订"]
# 与 references/content.md「头部文案」表里的 h1 一致，Html 版必须恰好一个。
EXPECTED_H1 = "在不确定性中生存的智慧"


def strip_editor_attrs(s: str) -> tuple[str, int]:
    n = 0
    for pat in EDITOR_ATTRS:
        s, k = re.subn(pat, "", s)
        n += k
    return s, n


def audit(path: Path) -> tuple[bool, list[str]]:
    s = path.read_text(encoding="utf-8")
    out: list[str] = []
    ok = True

    n_attr = sum(len(re.findall(p, s)) for p in EDITOR_ATTRS)
    out.append(f"编辑器注入属性：{n_attr}" + ("（建议 --write 清除）" if n_attr else " ✓"))
    if n_attr:
        ok = False

    imgs = re.findall(r"<img[^>]*>", s)
    data_imgs = [t for t in imgs if 'src="data:image/' in t]
    out.append(f"图片：{len(imgs)} 张，data: URI {len(data_imgs)} 张" + (" ✓" if len(imgs) == len(data_imgs) else " ✗ 存在外链图片"))
    if len(imgs) != len(data_imgs):
        ok = False

    ext = find_external_links(s)
    out.append(f"外链资源：{len(ext)}" + (" ✓" if not ext else " ✗ " + ", ".join(ext[:5])))
    if ext:
        ok = False

    if "<style" in s:
        kind, req = "桌面宽屏版（class + <style>）", REQUIRED_DESKTOP
    else:
        kind, req = "移动小屏版（全内联样式 + table）", REQUIRED_MOBILE
    out.append(f"版式类型：{kind}")

    missing = [r for r in req if r.replace('\\"', '"') not in s]
    out.append("关键结构：齐全 ✓" if not missing else f"关键结构：缺 {missing} ✗")
    if missing:
        ok = False

    h1 = re.findall(r"<h1[^>]*>(.*?)</h1>", s, re.S)
    h1_text = re.sub(r"<[^>]+>", "", h1[0]).strip() if h1 else ""
    h1_ok = len(h1) == 1 and h1_text == EXPECTED_H1
    out.append(f"h1：{h1_text or '无'}（{len(h1)} 个）"
               + (" ✓" if h1_ok else f" ✗ 应为 1 个且内容为「{EXPECTED_H1}」"))
    if not h1_ok:
        ok = False
    out.append(f"体积：{len(s.encode('utf-8')) // 1024} KB / {len(s)} 字符")
    return ok, out


def main() -> None:
    ap = argparse.ArgumentParser(description="单文件 HTML 报告清洗与体检")
    ap.add_argument("files", nargs="+", help="待处理的 HTML 文件")
    ap.add_argument("--write", action="store_true", help="剥掉编辑器属性并原地保存")
    args = ap.parse_args()

    all_ok = True
    for f in args.files:
        p = Path(f)
        if not p.exists():
            print(f"\n=== {f} ===\n[FAIL] 文件不存在")
            all_ok = False
            continue

        s = p.read_text(encoding="utf-8")
        if args.write:
            cleaned, n = strip_editor_attrs(s)
            if n:
                p.write_text(cleaned, encoding="utf-8")
                print(f"[CLEAN] {p.name}：剥离 {n} 处编辑器属性")

        ok, lines = audit(p)
        all_ok &= ok
        print(f"\n=== {p.name} —— {'PASS' if ok else 'FAIL'} ===")
        for line in lines:
            print("  " + line)

    print("\n" + ("全部通过 ✓" if all_ok else "存在问题 ✗"))
    raise SystemExit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
