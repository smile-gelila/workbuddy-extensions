#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从桌面版模板导出「微信公众号版」HTML。

为什么需要它：微信公众号编辑器会剥掉 `<style>` 块、`<script>`、CSS 变量、grid、
伪元素（::before/::after）和页内锚点，桌面版直接粘贴会散架。本脚本把模板转换成
公众号能存活的形态：

1. 全内联样式——每张卡片的视觉都写在标签的 style 属性里；
2. grid/flex → 单列 `<section>` 块（100% 宽 + border-box），微信公众号正文是窄栏，
   多列 inline-block + 百分比宽度 + 内边距会在预览面板/PC 微信的中等宽度下撑破容器；
3. CSS 变量 → 按每个元素的语义（蓝 / 赭黄 / 朱红）替换成字面色值；
4. 伪元素画的 `→` / `↓` 箭头 → 真实的字符节点；
5. base64 封面原样保留（公众号正文支持 data: URI，粘贴时编辑器会自动转存为微信图床）。

产物仍是单文件 HTML：用浏览器打开 → 全选复制 → 粘贴进公众号编辑器，
或用 135/秀米等第三方编辑器的「HTML 源码」入口导入。

用法：
    python export_wechat.py assets/template.html -o 塔勒布的思想地图-公众号版.html

注意：本脚本只消费模板的 DOM 结构，不解析 `<style>` 块——样式映射表写在本文件
常量区，模板改版时若动了结构（而非配色/字号微调），需要同步更新映射表。
"""

from __future__ import annotations

import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

# ---------------------------------------------------------------- 色值（与 design-system.md 保持一致）
COLORS = {
    "paper": "#f7f5f0",
    "card": "#ffffff",
    "ink": "#16191d",
    "ink2": "#3d444c",
    "ink3": "#686f78",
    "line": "#ddd7cc",
    "red": "#b23b34",
    "red_soft": "#fdf0ee",
    "blue": "#2f6383",
    "blue_soft": "#edf4f8",
    "amber": "#a86f22",
    "amber_soft": "#fbf3e5",
}

# 与 references/design-system.md §2 字体表一致；内联样式必须用单引号，双引号会截断 style 属性。
SERIF = "Georgia,'Songti SC','Noto Serif SC','Source Han Serif SC','SimSun',serif"
SANS = "'Segoe UI',-apple-system,BlinkMacSystemFont,'PingFang SC','Hiragino Sans GB','Microsoft YaHei','Noto Sans SC',sans-serif"

# section 重置：公众号编辑器自带 section 默认样式，全部清掉
SEC_RESET = (
    "margin:0;padding:0;border:0;"
    "box-sizing:border-box;-webkit-box-sizing:border-box;"
    "font-family:{sans};font-size:15px;line-height:1.75;"
    "color:{ink2};letter-spacing:0;white-space:normal;word-break:break-word;"
).format(sans=SANS, ink2=COLORS["ink2"])


def h(style: str) -> str:
    return style.strip()


# ---------------------------------------------------------------- 元素样式映射
# 键是「构建期语义名」，值是 (标签属性样式, 观点块色系是否翻转)
# 卡片色系由 DOM 上的 class 决定：book alt / dot a / step alt → amber，否则 blue（结构强调红除外）。

S = {
    # ---- 五步收束前的总览导视图（单列块级，等比缩放，绝不撑破容器）
    "hero-map": "margin:14px 0 32px;text-align:center;font-size:0;white-space:normal;",
    "hero-map-img": f"display:inline-block;width:100%;max-width:100%;height:auto;"
                    f"border:1px solid {COLORS['line']};border-radius:8px;box-sizing:border-box;",
    # ---- 头部
    "eyebrow": f"font-size:13px;letter-spacing:3px;color:{COLORS['red']};font-weight:bold;",
    "h1": f"margin:14px 0;font-family:{SERIF};font-size:26px;line-height:1.3;"
          f"color:{COLORS['ink']};font-weight:bold;letter-spacing:0;",
    "lead": f"margin:0;font-size:15px;line-height:1.85;color:{COLORS['ink2']};",
    "lead-strong": f"display:block;color:{COLORS['ink']};line-height:2;margin-top:10px;",
    # 注意：公众号正文是窄栏，O 列 / 多列 inline-block 在中等宽度（预览面板、PC 微信）下
    # 会因百分比宽度 + 内边距撑破容器；一律用 block 单列，宽度 100% 且 box-sizing:border-box。
    "stats": "margin-top:20px;",
    "stat": "display:block;width:100%;padding:0 0 8px;white-space:normal;box-sizing:border-box;",
    "stat-inner": f"background:{COLORS['card']};border:1px solid {COLORS['line']};"
                  f"border-radius:8px;padding:10px 12px;box-sizing:border-box;",
    "stat-b": f"display:block;font-family:{SERIF};font-size:20px;line-height:1.3;"
              f"color:{COLORS['ink']};font-weight:bold;",
    "stat-span": f"display:block;font-size:11px;line-height:1.5;color:{COLORS['ink3']};",
    # ---- 五步收束 flow（单列 + 竖向箭头，任何宽度都不溢出）
    "flow": "margin-top:16px;",
    "flow-cell": "display:block;width:100%;padding:0 0 4px;white-space:normal;box-sizing:border-box;",
    "flow-cell-inner": f"background:{COLORS['card']};border:1px solid {COLORS['line']};"
                       f"border-radius:10px;padding:12px 14px;text-align:center;box-sizing:border-box;",
    "flow-ico": "width:36px;height:36px;margin:0 auto 6px;",
    "flow-k": f"font-size:11px;letter-spacing:1px;color:{COLORS['red']};font-weight:bold;",
    "flow-v": f"font-size:16px;font-weight:bold;margin:4px 0;color:{COLORS['ink']};",
    "flow-d": f"font-size:12px;line-height:1.6;color:{COLORS['ink2']};",
    "flow-arrow": f"text-align:center;font-size:15px;color:{COLORS['ink3']};margin:4px 0 8px;",
    # ---- route 步骤卡
    "route": "margin-top:16px;",
    "route-step": "display:block;width:100%;padding:0 0 16px;white-space:normal;box-sizing:border-box;",
    "route-step-inner": lambda blue: (
        f"background:{COLORS['card'] if not blue['coming'] else 'transparent'};"
        f"border:1px {'dashed' if blue['coming'] else 'solid'} {COLORS['line']};"
        f"border-top:4px {'dashed' if blue['coming'] else 'solid'} "
        f"{COLORS['amber'] if blue['alt'] else COLORS['blue']};"
        f"border-radius:10px;padding:14px;box-sizing:border-box;"
    ),
    "step-top": "margin-bottom:8px;",
    "step-cover": "width:38px;height:52px;object-fit:cover;border-radius:3px;"
                  f"border:1px solid {COLORS['line']};vertical-align:middle;",
    "coming-ico": "display:inline-block;width:38px;height:52px;line-height:52px;text-align:center;vertical-align:middle;",
    "step-yr": f"font-size:11px;color:{COLORS['ink3']};font-weight:bold;vertical-align:middle;margin-left:8px;",
    "step-nm": f"font-size:16px;font-weight:bold;margin:6px 0 4px;color:{COLORS['ink']};line-height:1.4;",
    "step-ds": f"font-size:12px;line-height:1.6;color:{COLORS['ink2']};",
    "step-rl": lambda blue: (
        f"display:inline-block;margin-top:8px;font-size:10px;padding:2px 8px;border-radius:10px;"
        f"background:{COLORS['amber_soft'] if blue['alt'] else COLORS['blue_soft']};"
        f"color:{COLORS['amber'] if blue['alt'] else COLORS['blue']};"
    ),
    # ---- 总纲条
    "caption": f"margin-top:14px;padding:12px 14px;background:{COLORS['card']};"
               f"border-left:4px solid {COLORS['red']};border-radius:0 8px 8px 0;"
               f"font-size:14px;line-height:1.8;color:{COLORS['ink2']};",
    "caption-b": f"color:{COLORS['red']};",
    # ---- 时间轴（公众号里退化为「年份头 + 卡片」的竖排）
    "entry-year": "margin:26px 0 0;",
    "entry-year-b": f"font-family:{SERIF};font-size:22px;color:{COLORS['ink']};font-weight:bold;",
    "entry-year-span": f"font-size:11px;color:{COLORS['ink3']};margin-left:6px;",
    "entry-dot": lambda blue: (
        f"display:inline-block;width:8px;height:8px;border-radius:50%;margin-left:8px;vertical-align:2px;"
        f"background:{COLORS['amber'] if blue['alt'] else COLORS['blue']};"
    ),
    # ---- 书卡
    "book": lambda blue: (
        f"margin-top:10px;background:{COLORS['card']};border:1px solid {COLORS['line']};"
        f"border-top:4px solid {COLORS['amber'] if blue['alt'] else COLORS['blue']};"
        f"border-radius:12px;padding:18px 16px 16px;box-sizing:border-box;"
    ),
    "book-head": f"padding-bottom:12px;margin-bottom:14px;border-bottom:1px solid {COLORS['line']};",
    "cover": "width:52px;height:74px;object-fit:cover;border-radius:3px;"
             f"border:1px solid {COLORS['line']};vertical-align:middle;",
    "num": f"font-family:{SERIF};font-size:15px;color:{COLORS['ink3']};vertical-align:middle;margin-right:4px;",
    "head-mid": "display:inline-block;vertical-align:middle;margin-left:10px;max-width:62%;",
    "book-h3": f"margin:0;font-size:18px;font-weight:bold;line-height:1.4;color:{COLORS['ink']};",
    "en": f"font-size:11px;color:{COLORS['ink3']};font-style:italic;",
    "tag": lambda blue: (
        f"font-size:10px;padding:3px 8px;border-radius:12px;"
        f"background:{COLORS['amber_soft'] if blue['alt'] else COLORS['blue_soft']};"
        f"color:{COLORS['amber'] if blue['alt'] else COLORS['blue']};"
    ),
    # tag 放不进 head 一行，公众号里挪到 head 下一行右对齐
    "tag-row": "text-align:right;margin-top:8px;",
    "thesis": f"margin:0 0 14px;padding:12px 14px;background:{COLORS['red_soft']};"
              f"border-radius:8px;font-size:14px;line-height:1.8;color:{COLORS['ink']};",
    "cols": "",
    "block": "display:block;width:100%;padding:0;margin-bottom:10px;white-space:normal;box-sizing:border-box;",
    "block-inner": lambda blue: (
        f"background:{COLORS['blue_soft'] if blue['view'] else COLORS['amber_soft']};"
        f"border-radius:8px;padding:12px 14px;box-sizing:border-box;"
    ),
    "block-h4": lambda blue: (
        f"margin:0 0 8px;font-size:12px;letter-spacing:1px;font-weight:bold;"
        f"color:{COLORS['blue'] if blue['view'] else COLORS['amber']};"
    ),
    "block-ul": f"margin:0;padding-left:18px;font-size:12.5px;line-height:1.75;color:{COLORS['ink2']};",
    "block-li": "margin-bottom:6px;",
    "block-li-last": "margin-bottom:0;",
    "bridge": f"margin-top:14px;padding:10px 14px;border:1px dashed {COLORS['line']};"
              f"border-radius:8px;font-size:12.5px;line-height:1.7;color:{COLORS['ink2']};",
    "bridge-b": f"color:{COLORS['red']};",
    # ---- 收尾
    "finale": f"margin-top:20px;padding:16px;background:{COLORS['card']};"
              f"border:1px solid {COLORS['line']};border-left:4px solid {COLORS['red']};"
              f"border-radius:10px;",
    "finale-p": f"margin:0;font-size:14px;line-height:1.8;color:{COLORS['ink2']};",
    "finale-k": f"color:{COLORS['red']};font-weight:bold;",
    "finale-strong": f"color:{COLORS['ink']};",
    "page-footer": f"margin-top:28px;padding-top:16px;border-top:1px solid {COLORS['line']};"
                   f"text-align:center;font-size:12px;line-height:1.8;color:{COLORS['ink2']};",
}


# ---------------------------------------------------------------- DOM 解析

class Node:
    def __init__(self, tag: str, attrs: dict, parent: "Node | None"):
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.children: list = []  # Node | str

    def cls(self) -> list:
        return (self.attrs.get("class") or "").split()

    def text(self) -> str:
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)


class TreeBuilder(HTMLParser):
    VOID = {"img", "br", "hr", "meta", "link", "input", "path", "circle", "rect", "line", "polyline", "polygon"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.stack = [self.root]
        self.warnings: list[str] = []

    def warn(self, msg: str):
        line = self.getpos()[0] if self.getpos() else 0
        w = f"WARNING(line {line}): {msg}"
        self.warnings.append(w)
        print(w, file=sys.stderr)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                if i < len(self.stack) - 1:
                    unclosed = ", ".join(n.tag for n in self.stack[i + 1:])
                    self.warn(f"</{tag}> 关闭时仍有未闭合标签：{unclosed}（已强制回退）")
                del self.stack[i:]
                return
        self.warn(f"多余的闭合标签 </{tag}>（当前栈顶 <{self.stack[-1].tag}>），已忽略")

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(data)


def descendants(node: Node, tag: str | None = None, cls_name: str | None = None) -> list[Node]:
    """按 class/tag 在整棵子树里查找（不再只看直接子节点、不依赖固定顺序）。"""
    out: list[Node] = []
    for c in node.children:
        if not isinstance(c, Node):
            continue
        if (tag is None or c.tag == tag) and (cls_name is None or cls_name in c.cls()):
            out.append(c)
        out.extend(descendants(c, tag, cls_name))
    return out


def find_child(node: Node, tag: str | None = None, cls_name: str | None = None) -> Node | None:
    found = descendants(node, tag, cls_name)
    return found[0] if found else None


def find_node(node: Node, cls_name: str) -> Node | None:
    return find_child(node, cls_name=cls_name)


# ---------------------------------------------------------------- 渲染

def esc(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg_color(node: Node) -> str | None:
    """递归读取 <svg fill> / <path fill> / style 中的赭黄标记。

    模板里 flow-2 / flow-5 的赭黄写在子 <path fill="#a86f22"> 上，
    只看 <svg> 自身的 style 会漏判，导致公众号版错用朱红。
    """
    for child in [node] + descendants(node):  # 含 <svg> 自身，兼容 fill 写在 svg 或子 path 上
        blob = f"{child.attrs.get('fill', '')} {child.attrs.get('style', '')}".lower()
        if COLORS["amber"] in blob or "amber" in blob:
            return COLORS["amber"]
    return None


def inline_svg(svg_node: Node, size: int, color: str | None = None) -> str:
    """SVG 在公众号正文里会整个被剥掉，替换为同色 Unicode 符号占位。"""
    parent = svg_node.parent
    if parent is not None and "back-top" in parent.cls():
        return ""  # 回顶按钮在公众号里无意义，直接丢弃
    if color is None:
        color = svg_color(svg_node) or COLORS["red"]
    is_coming = parent is not None and parent.cls() == ["coming-ico"]
    icon = "⏳" if is_coming else "◆"
    return (f'<span style="display:inline-block;width:{size}px;height:{size}px;'
            f'line-height:{size}px;text-align:center;color:{color};font-size:{int(size * 0.8)}px;">{icon}</span>')


class Renderer:
    def __init__(self):
        self.out: list[str] = []
        self.warnings: list[str] = []

    def w(self, s: str):
        self.out.append(s)

    def warn(self, msg: str):
        w = f"WARNING: {msg}"
        self.warnings.append(w)
        print(w, file=sys.stderr)

    # -- 通用小件

    def _strong_like(self, node: Node, style_map: dict, default_style: str):
        self.w(f"<strong style=\"{default_style}\">")
        for c in node.children:
            self._render_inline(c, style_map)
        self.w("</strong>")

    def _render_inline(self, node, style_map: dict):
        """渲染行内级节点（strong/b/em/span/svg/纯文本）。"""
        if isinstance(node, str):
            self.w(esc(node))
            return
        tag = node.tag
        if tag in ("svg",):
            self.w(inline_svg(node, 20))
            return
        if tag in ("strong", "b"):
            style = style_map.get("strong", f"color:{COLORS['ink']};font-weight:bold;")
            self.w(f"<strong style=\"{style}\">")
            for c in node.children:
                self._render_inline(c, style_map)
            self.w("</strong>")
            return
        if tag == "em":
            self.w("<em>")
            for c in node.children:
                self._render_inline(c, style_map)
            self.w("</em>")
            return
        if tag == "br":
            self.w("<br/>")
            return
        if tag == "span":
            style = style_map.get("span", "")
            self.w(f"<span style=\"{style}\">")
            for c in node.children:
                self._render_inline(c, style_map)
            self.w("</span>")
            return
        # 其他未知行内标签：透明渲染
        for c in node.children:
            self._render_inline(c, style_map)

    # -- 各区块

    def render_header(self, node: Node):
        for c in node.children:
            if isinstance(c, str):
                continue
            cls = c.cls()
            if "eyebrow" in cls:
                self.w(f"<p style=\"{h(S['eyebrow'])}margin:0 0 6px;\">{esc(c.text())}</p>")
            elif c.tag == "h1":
                self.w(f"<h1 style=\"{h(S['h1'])}\">{esc(c.text())}</h1>")
            elif "lead" in cls:
                self.w(f"<p style=\"{h(S['lead'])}\">")
                for sub in c.children:
                    if isinstance(sub, str):
                        self.w(esc(sub))
                    elif sub.tag == "strong":
                        self.w(f"<strong style=\"{h(S['lead-strong'])}\">")
                        for s2 in sub.children:
                            self._render_inline(s2, {})
                        self.w("</strong>")
                    else:
                        self.warn(f"header .lead 中出现未识别节点 <{sub.tag}>，已跳过")
                self.w("</p>")
            elif "stats" in cls:
                self.w(f"<section style=\"{h(S['stats'])}\">")
                stats = [x for x in c.children if not isinstance(x, str)]
                for st in stats:
                    b = find_child(st, tag="b")
                    sp = find_child(st, tag="span")
                    if "stat" not in st.cls():
                        self.warn(f".stats 中出现未识别节点 <{st.tag}>，已按统计卡降级渲染")
                    self.w(
                        f"<section style=\"{h(S['stat'])}\">"
                        f"<section style=\"{h(S['stat-inner'])}\">"
                        f"<strong style=\"{h(S['stat-b'])}\">{esc(b.text()) if b is not None else ''}</strong>"
                        f"<span style=\"{h(S['stat-span'])}\">{esc(sp.text()) if sp is not None else ''}</span>"
                        f"</section></section>"
                    )
                self.w("</section>")
            else:
                self.warn(f"header 中出现未识别节点 <{c.tag} class='{' '.join(cls)}'>，已跳过")

    def render_hero_map(self, node: Node):
        img = find_child(node, tag="img")
        src = img.attrs.get("src", "") if img is not None else ""
        if img is None:
            self.warn(".hero-map 中未找到 <img>，导视图已省略")
        self.w(f"<section style=\"{h(S['hero-map'])}\">"
               f"<img src=\"{src}\" alt=\"\" style=\"{h(S['hero-map-img'])}\"/>"
               f"</section>")

    def render_toc(self, node: Node):
        # 公众号不支持页内锚点，降级为一条「本文结构」说明
        labels = [a.text().strip() for a in descendants(node, tag="a")]
        if not labels:
            return
        joined = " · ".join(labels)
        self.w(
            f"<p style=\"margin:22px 0 0;padding:10px 14px;border:1px dashed {COLORS['line']};"
            f"border-radius:8px;font-size:12px;color:{COLORS['ink3']};text-align:center;\">"
            f"本文结构：{esc(joined)}</p>"
        )

    def render_section_title(self, node: Node):
        text = ""
        for c in node.children:
            if isinstance(c, str):
                text += c
        self.w(f"<h2 style=\"margin:34px 0 4px;font-size:19px;font-weight:bold;color:{COLORS['ink']};\">"
               f"<span style=\"color:{COLORS['red']};margin-right:6px;\">#</span>{esc(text.strip())}</h2>")

    def render_section_note(self, node: Node):
        self.w(f"<p style=\"margin:0 0 4px;font-size:12px;color:{COLORS['ink3']};\">{esc(node.text())}</p>")

    def render_flow(self, node: Node):
        self.w(f"<section style=\"{h(S['flow'])}\">")
        cells = [x for x in node.children if not isinstance(x, str)]
        for i, cell in enumerate(cells):
            last = i == len(cells) - 1
            ico = find_child(cell, cls_name="ico")
            k = find_child(cell, cls_name="k")
            v = find_child(cell, cls_name="v")
            d = find_child(cell, cls_name="d")
            if ico is None and k is None and v is None and d is None:
                self.warn(f".flow 中出现未识别的格子 <{cell.tag}>，已跳过内容")
            self.w(
                f"<section style=\"{h(S['flow-cell'])}\">"
                f"<section style=\"{h(S['flow-cell-inner'])}\">"
            )
            if ico is not None:
                svg = find_child(ico, tag="svg")
                if svg is not None:
                    self.w(inline_svg(svg, 36))
                else:
                    self.warn(".flow .ico 中未找到 <svg>，图标已省略")
            if k is not None:
                self.w(f"<section style=\"{h(S['flow-k'])}\">{esc(k.text())}</section>")
            if v is not None:
                self.w(f"<section style=\"{h(S['flow-v'])}\">{esc(v.text())}</section>")
            if d is not None:
                self.w(f"<section style=\"{h(S['flow-d'])}\">{esc(d.text())}</section>")
            self.w("</section></section>")
            if not last:
                self.w(f"<section style=\"{h(S['flow-arrow'])}\">↓</section>")
        self.w("</section>")

    def render_route(self, node: Node):
        self.w(f"<section style=\"{h(S['route'])}\">")
        steps = [x for x in node.children if not isinstance(x, str)]
        for i, step in enumerate(steps):
            cls = step.cls()
            blue = {"alt": "alt" in cls, "coming": "coming" in cls}
            inner_style = S["route-step-inner"](blue)
            self.w(f"<section style=\"{h(S['route-step'])}\">")
            self.w(f"<section style=\"{inner_style}\">")
            step_top = find_child(step, cls_name="step-top")
            if step_top is not None:
                self.w(f"<section style=\"{h(S['step-top'])}\">")
                for sub in step_top.children:
                    if isinstance(sub, str):
                        continue
                    if "coming-ico" in sub.cls():
                        svg = find_child(sub, tag="svg")
                        if svg is not None:
                            self.w(inline_svg(svg, 38, COLORS["amber"]))
                        else:
                            self.warn(".step-top .coming-ico 中未找到 <svg>，图标已省略")
                    elif sub.tag == "img":
                        self.w(f"<img src=\"{sub.attrs.get('src', '')}\" alt=\"\" style=\"{h(S['step-cover'])}\"/>")
                    elif "yr" in sub.cls():
                        self.w(f"<span style=\"{h(S['step-yr'])}\">{esc(sub.text())}</span>")
                    else:
                        self.warn(f".step-top 中出现未识别节点 <{sub.tag}>，已跳过")
                self.w("</section>")
            nm = find_child(step, cls_name="nm")
            ds = find_child(step, cls_name="ds")
            rl = find_child(step, cls_name="rl")
            if nm is None and ds is None and rl is None:
                self.warn(f".route 中出现未识别的步骤卡 <{step.tag}>，已跳过文字内容")
            if nm is not None:
                self.w(f"<section style=\"{h(S['step-nm'])}\">{esc(nm.text())}</section>")
            if ds is not None:
                self.w(f"<section style=\"{h(S['step-ds'])}\">{esc(ds.text())}</section>")
            if rl is not None:
                self.w(f"<section><span style=\"{h(S['step-rl'](blue))}\">{esc(rl.text())}</span></section>")
            self.w("</section></section>")
        self.w("</section>")

    def render_caption(self, node: Node):
        self.w(f"<section style=\"{h(S['caption'])}\">")
        for c in node.children:
            self._render_inline(c, {"strong": h(S["caption-b"]), "b": h(S["caption-b"])})
        self.w("</section>")

    def render_entry(self, node: Node):
        year = find_child(node, cls_name="entry-year")
        dot = find_child(node, cls_name="dot")
        book = find_child(node, cls_name="book")
        if year is None and book is None:
            self.warn(f".axis 中出现未识别的条目 <{node.tag}>，已跳过")
        if year is not None:
            yb = find_child(year, tag="b")
            ysp = find_child(year, tag="span")
            self.w(f"<section style=\"{h(S['entry-year'])}\">")
            self.w(f"<strong style=\"{h(S['entry-year-b'])}\">{esc(yb.text()) if yb is not None else ''}</strong>")
            self.w(f"<span style=\"{h(S['entry-year-span'])}\">{esc(ysp.text()) if ysp is not None else ''}</span>")
            if dot is not None:
                blue = {"alt": "a" in dot.cls()}
                self.w(f"<span style=\"{h(S['entry-dot'](blue))}\"></span>")
            self.w("</section>")
        if book is not None:
            self.render_book(book)

    def render_book(self, book: Node):
        cls = book.cls()
        blue = {"alt": "alt" in cls}
        self.w(f"<section style=\"{h(S['book'](blue))}\">")
        for c in book.children:
            if isinstance(c, str):
                continue
            k = c.cls()
            if "book-head" in k:
                self.render_book_head(c, blue)
            elif "thesis" in k:
                self.w(f"<p style=\"{h(S['thesis'])}\">{esc(c.text())}</p>")
            elif "cols" in k:
                self.render_cols(c)
            elif "bridge" in k:
                self.w(f"<section style=\"{h(S['bridge'])}\">")
                for sub in c.children:
                    self._render_inline(sub, {"strong": h(S["bridge-b"]), "b": h(S["bridge-b"])})
                self.w("</section>")
            else:
                self.warn(f".book 中出现未识别节点 <{c.tag} class='{' '.join(k)}'>，已跳过")
        self.w("</section>")

    def render_book_head(self, head: Node, blue: dict):
        self.w(f"<section style=\"{h(S['book-head'])}\">")
        img = find_child(head, tag="img")
        num = find_child(head, cls_name="num")
        h3 = find_child(head, tag="h3")
        en = find_child(head, cls_name="en")
        tag = find_child(head, cls_name="tag")
        self.w("<section>")
        if img is not None:
            self.w(f"<img src=\"{img.attrs.get('src', '')}\" alt=\"\" style=\"{h(S['cover'])}\"/>")
        self.w(f"<section style=\"{h(S['head-mid'])}\">")
        if num is not None:
            self.w(f"<span style=\"{h(S['num'])}\">{esc(num.text())}</span>")
        if h3 is not None:
            self.w(f"<h3 style=\"{h(S['book-h3'])}\">{esc(h3.text())}</h3>")
        if en is not None:
            self.w(f"<p style=\"{h(S['en'])}margin:2px 0 0;\">{esc(en.text())}</p>")
        self.w("</section>")
        self.w("</section>")
        if tag is not None:
            self.w(f"<section style=\"{h(S['tag-row'])}\">"
                   f"<span style=\"{h(S['tag'](blue))}\">{esc(tag.text())}</span></section>")
        self.w("</section>")

    def render_cols(self, cols: Node):
        blocks = [x for x in cols.children if not isinstance(x, str)]
        for blk in blocks:
            k = blk.cls()  # ['block','view'] / ['block','proof']
            is_view = "view" in k
            blue = {"view": is_view}
            h4 = find_child(blk, tag="h4")
            ul = find_child(blk, tag="ul")
            if h4 is None and ul is None:
                self.warn(f".cols 中出现未识别的节点 <{blk.tag}>，已跳过")
            self.w(f"<section style=\"{h(S['block'])}\">")
            self.w(f"<section style=\"{h(S['block-inner'](blue))}\">")
            if h4 is not None:
                self.w(f"<p style=\"{h(S['block-h4'](blue))}\">{esc(h4.text())}</p>")
            if ul is not None:
                self.w(f"<ul style=\"{h(S['block-ul'])}\">")
                lis = [x for x in ul.children if not isinstance(x, str) and x.tag == "li"]
                for i, li in enumerate(lis):
                    style = h(S["block-li-last"] if i == len(lis) - 1 else S["block-li"])
                    self.w(f"<li style=\"{style}\">{esc(li.text())}</li>")
                self.w("</ul>")
            self.w("</section></section>")

    # -- 主循环

    def render(self, root: Node):
        # 外层容器：显式 border-box + max-width，杜绝 inline-block / padding 叠加溢出
        wrap = find_node(root, "wrap") or root
        # .wrap 在 finale 之前闭合，结尾两块是它的兄弟节点；不能只遍历 wrap.children。
        blocks = [c for c in wrap.children if isinstance(c, Node)]
        parent = wrap.parent
        if parent is not None:
            start = next((i for i, c in enumerate(parent.children) if c is wrap), -1)
            if start >= 0:
                blocks.extend(c for c in parent.children[start + 1:] if isinstance(c, Node))
        # 兜底：从 root 全局定位 finale / page-footer，确保补闭合后结尾两块不丢失。
        for cls_name in ("finale", "page-footer"):
            n = find_node(root, cls_name)
            if n is not None and all(n is not b for b in blocks):
                blocks.append(n)
        self.w(f"<section style=\"{h(SEC_RESET)}padding:20px 12px 8px;background:{COLORS['paper']};"
               f"width:100%;max-width:100%;box-sizing:border-box;-webkit-box-sizing:border-box;\">")
        for c in blocks:
            k = c.cls()
            if c.tag == "header":
                self.render_header(c)
            elif "hero-map" in k:
                self.render_hero_map(c)
            elif "toc" in k:
                self.render_toc(c)
            elif c.tag == "h2":
                self.render_section_title(c)
            elif "section-note" in k:
                self.render_section_note(c)
            elif "flow" in k:
                self.render_flow(c)
            elif "route" in k and "route-caption" not in k:
                self.render_route(c)
            elif "route-caption" in k:
                self.render_caption(c)
            elif "axis" in k:
                for e in c.children:
                    if isinstance(e, Node) and "entry" in e.cls():
                        self.render_entry(e)
                    elif isinstance(e, Node):
                        self.warn(f".axis 中出现未识别节点 <{e.tag}>，已跳过")
            elif "finale" in k:
                self.render_finale(c)
            elif "page-footer" in k:
                self.w(f"<section style=\"{h(S['page-footer'])}\">")
                for sub in c.children:
                    if isinstance(sub, str):
                        t = sub.strip()
                        if t:
                            self.w(esc(t))
                    elif sub.tag == "br":
                        self.w("<br/>")
                    else:
                        self.warn(f".page-footer 中出现未识别节点 <{sub.tag}>，已跳过")
                self.w("</section>")
            else:
                self.warn(f"未识别的顶层节点 <{c.tag} class='{' '.join(k)}'>，已跳过")
        self.w("</section>")

    def render_finale(self, node: Node):
        self.w(f"<section style=\"{h(S['finale'])}\">")
        p = find_child(node, tag="p")
        if p is None:
            self.warn(".finale 中未找到 <p>，收束文字已省略")
        if p is not None:
            self.w(f"<p style=\"{h(S['finale-p'])}\">")
            for c in p.children:
                if isinstance(c, str):
                    self.w(esc(c))
                elif c.cls() == ["finale-k"]:
                    self.w(f"<span style=\"{h(S['finale-k'])}\">{esc(c.text())}</span>")
                elif c.tag == "strong":
                    self.w(f"<strong style=\"{h(S['finale-strong'])}\">{esc(c.text())}</strong>")
            self.w("</p>")
        self.w("</section>")


# 与 clean_html.py 一致的外链识别：http(s)、协议相对、url()/@import/srcset/poster/xlink:href。
EXTERNAL_LINK_RES = [
    re.compile(r'\b(?:src|href|poster|xlink:href|action|cite)\s*=\s*["\'](?:https?:)?//[^"\']+["\']', re.I),
    re.compile(r'\burl\(\s*["\']?(?:https?:)?//[^"\')]+', re.I),
    re.compile(r'@import\s+["\']?(?:https?:)?//[^"\'\s;]+', re.I),
    re.compile(r'\bsrcset\s*=\s*["\'][^"\']*(?:https?:)?//[^"\']+["\']', re.I),
]


def find_external_links(s: str) -> list[str]:
    return [m.group(0) for pat in EXTERNAL_LINK_RES for m in pat.finditer(s)]


def route_color_counts(root: Node) -> tuple[int, int]:
    """统计路线区 7 张正式卡的配色：返回 (蓝, 赭黄)，预告卡不计。"""
    route = find_node(root, "route")
    steps = [d for d in descendants(route, cls_name="step") if "coming" not in d.cls()] if route else []
    amber = sum(1 for s in steps if "alt" in s.cls())
    return len(steps) - amber, amber


def flow_icon_color_counts(s: str) -> tuple[int, int]:
    """统计公众号版五个 flow 占位符的颜色：返回 (朱红, 赭黄)。⏳ 预告图标不计。"""
    spans = re.findall(
        r'line-height:\d+px;text-align:center;color:(#[0-9a-fA-F]{6});font-size:\d+px;">◆</span>', s
    )
    return spans.count(COLORS["red"]), spans.count(COLORS["amber"])


def audit_wechat(out_path: Path, route_counts: tuple[int, int] | None = None) -> bool:
    """公众号合规自检：逐条对照微信编辑器的过滤规则。"""
    s = out_path.read_text(encoding="utf-8")
    blue_n, amber_n = route_counts if route_counts is not None else (-1, -1)
    red_ico, amber_ico = flow_icon_color_counts(s)
    checks = [
        ("无 <style> 块", "<style" not in s),
        ("无 <script>", "<script" not in s),
        ("无 class 依赖", 'class="' not in s),
        ("无 CSS 变量", "var(--" not in s),
        ("无 grid 布局", "grid" not in s),
        ("无 position:absolute", not re.search(r"position\s*:\s*absolute", s, re.I)),
        ("无 nowrap（曾导致多卡溢出）", "nowrap" not in s),
        # 多列百分比宽度（50%/25%/20%）+ 内边距会在中等宽度下撑破容器；
        # 只允许 width:100%（先抹掉 max-width 前缀避免误匹配）。
        ("无多列百分比宽度", all(
            float(w) == 100.0
            for w in re.findall(r"width\s*:\s*(\d+(?:\.\d+)?)\s*%", re.sub(r"max-width\s*:", "mw-", s))
        )),
        ("无伪元素", "::" not in s),
        ("无外链（含协议相对 / url() / @import / srcset）", not find_external_links(s)),
        ("图片全为 data: URI", all(
            'src="data:image/' in t for t in re.findall(r"<img[^>]*>", s)
        ) and "<img" in s),
        ("关键内容齐全", all(k in s for k in [
            "五步收束", "七部原著", "七部译作", "全链收束", "最近修订",
        ])),
        (f"路线区配色 4 蓝 / 3 赭黄（实测 {blue_n} 蓝 / {amber_n} 赭黄）", (blue_n, amber_n) == (4, 3)),
        (f"五个 flow 图标 3 朱红 / 2 赭黄（实测 {red_ico} 朱红 / {amber_ico} 赭黄）", (red_ico, amber_ico) == (3, 2)),
    ]
    ok = True
    print("  公众号合规自检：")
    for name, passed in checks:
        print(f"    {'✓' if passed else '✗'} {name}")
        ok &= passed
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(description="导出微信公众号版 HTML")
    ap.add_argument("template", help="桌面版模板路径")
    ap.add_argument("-o", "--output", required=True, help="输出路径")
    args = ap.parse_args()

    src = Path(args.template)
    if not src.is_file():
        raise SystemExit(f"[FAIL] 输入文件不存在或不是文件：{src}\n"
                         "        请传桌面版 HTML 路径（如 assets/template.html 或 塔勒布的思想地图.html）。")
    if src.stat().st_size == 0:
        raise SystemExit(f"[FAIL] 输入文件为空：{src}")
    try:
        html = src.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise SystemExit(f"[FAIL] 无法读取输入文件 {src}：{e}")

    builder = TreeBuilder()
    builder.feed(html)
    builder.close()

    r = Renderer()
    r.render(builder.root)

    final_html = (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\"><head><meta charset=\"UTF-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">"
        "<title>塔勒布的思想地图（公众号版）</title></head><body style=\"margin:0;padding:0;\">\n"
        + "".join(r.out)
        + "\n</body></html>\n"
    )
    out = Path(args.output)
    if not out.parent.is_dir():
        raise SystemExit(f"[FAIL] 输出目录不存在：{out.parent}")
    # 先写临时串，audit 通过后才 replace 落盘；失败则删除不合规产物。
    tmp = out.with_name(out.name + ".tmp")
    try:
        tmp.write_text(final_html, encoding="utf-8")
        ok = audit_wechat(tmp, route_counts=route_color_counts(builder.root))
        if not ok:
            tmp.unlink(missing_ok=True)
            print(f"[FAIL] 自检未通过，已删除不合规临时产物：{tmp}")
            raise SystemExit(1)
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    size = len(final_html.encode("utf-8")) // 1024
    print(f"[OK] 公众号版已导出：{out}（{size} KB）")
    print("  使用方法：浏览器打开 → 全选复制 → 粘贴进公众号编辑器；")
    print("  或用 135/秀米等编辑器的 HTML 源码模式导入。")


if __name__ == "__main__":
    main()
