#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render the three core charts of a China LLM selection report as inline SVG.

Usage:
    python render_charts.py <models.json> --out charts

Outputs:
    capability.svg     horizontal bar chart (capability scores)
    cost.svg           stacked bars (monthly cost, input vs output)
    long_context.svg   line chart (retrieval score by context length)
    charts.json        manifest (viewBox, series, colors, dash flags)

The SVG files are dependency-free and designed to sit inside the
.chart-card component of assets/report-shell.html.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import unicodedata

PALETTE = [
    "#7A4FD6", "#1A1A1A", "#1E7BD6", "#3355E8", "#C2410C",
    "#0891B2", "#D6336C", "#4B6F8A", "#6B7280",
]
GRAY = "#C9C3B6"
INK = "#14161A"
MUTED = "#7A7F86"
GRID = "#E7E2D6"
AXIS = "#B9B2A4"
TICK = "#9A9E9F"
INPUT_FILL = "#DED8CB"
OUTPUT_FILL = "#B93A2B"
# 这两条蓝系身份色必须至少一条虚线，与出现顺序和条数无关。
BLUE_PAIR = {"#1E7BD6", "#3355E8"}


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def short(text: str, limit: int = 22) -> str:
    text = str(text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def fit_label(text: str, limit: int) -> str:
    """Truncate by display width (CJK/full-width counts double) for left labels.

    ``limit`` is in half-width units; two units are reserved for the ellipsis.
    This keeps long model names inside the left gutter before the bars start.
    """
    text = str(text)
    width = sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)
    if width <= limit:
        return text
    used = 0
    out: list[str] = []
    for ch in text:
        step = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if used + step > limit - 2:
            break
        out.append(ch)
        used += step
    return "".join(out) + "…"


def fmt(value: float, nd: int = 1) -> str:
    text = f"{value:,.{nd}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def color_for(model: dict, index: int) -> str:
    return model.get("color") or PALETTE[index % len(PALETTE)]


def capability_svg(data: dict, max_rows: int = 9) -> tuple[str, dict]:
    domestic = [m for m in data.get("models", []) if m.get("score") is not None]
    domestic.sort(key=lambda m: float(m["score"]), reverse=True)
    refs = [m for m in data.get("reference_scores", []) if m.get("score") is not None]
    refs.sort(key=lambda m: float(m["score"]), reverse=True)

    rows = refs + domestic
    rows = rows[:max_rows]
    if not rows:
        raise ValueError("no capability scores to render")

    top = max(float(m["score"]) for m in rows)
    max_score = 80
    while max_score < top:
        max_score += 20

    left, right = 215, 800
    width = right - left
    row_h, bar_h = 44, 22
    height = 64 + len(rows) * row_h + 56
    axis_y = height - 40

    parts = [
        f'<svg viewBox="0 0 900 {height}" role="img" class="data-chart" '
        f'aria-label="中文通用能力总榜条形图" xmlns="http://www.w3.org/2000/svg">'
    ]
    # grid
    parts.append('<g stroke="%s" stroke-width="1">' % GRID)
    step = 20
    for tick in range(0, max_score + 1, step):
        x = left + tick / max_score * width
        parts.append(f'<line x1="{x:.1f}" y1="64" x2="{x:.1f}" y2="{axis_y}"/>')
    parts.append("</g>")

    for index, model in enumerate(rows):
        score = float(model["score"])
        y = 64 + index * row_h
        bar_w = score / max_score * width
        is_ref = bool(model.get("international"))
        fill = GRAY if is_ref else color_for(model, index)
        label_fill = MUTED if is_ref else INK
        weight = "400" if is_ref else "600"
        name = fit_label(model.get("name", ""), 32)
        parts.append(
            f'<text x="200" y="{y + 16}" font-size="12.5" fill="{label_fill}" '
            f'text-anchor="end" font-weight="{weight}" font-family="sans-serif">{esc(name)}</text>'
        )
        parts.append(f'<rect x="{left}" y="{y}" width="{bar_w:.1f}" height="{bar_h}" fill="{fill}" rx="1"/>')
        value_x = left + bar_w + 8
        parts.append(
            f'<text x="{value_x:.1f}" y="{y + 16}" font-size="11.5" fill="{label_fill}" '
            f'text-anchor="start" font-family="monospace">{score:.2f}</text>'
        )

    parts.append(f'<line x1="{left}" y1="{axis_y}" x2="{right}" y2="{axis_y}" stroke="{AXIS}"/>')
    for tick in range(0, max_score + 1, step):
        x = left + tick / max_score * width
        parts.append(
            f'<text x="{x:.1f}" y="{axis_y + 20}" font-size="10.5" fill="{TICK}" '
            f'text-anchor="middle" font-family="monospace">{tick}</text>'
        )
    parts.append("</svg>")
    manifest = {
        "viewBox": f"0 0 900 {height}",
        "max_score": max_score,
        "rows": [
            {
                "name": m.get("name"),
                "score": float(m["score"]),
                "color": GRAY if m.get("international") else color_for(m, i),
                "international": bool(m.get("international")),
            }
            for i, m in enumerate(rows)
        ],
        # Same entries as rows, with the unified legend fields; bars are solid.
        "series": [
            {
                "name": m.get("name"),
                "score": float(m["score"]),
                "color": GRAY if m.get("international") else color_for(m, i),
                "dash": False,
            }
            for i, m in enumerate(rows)
        ],
    }
    return "\n".join(parts), manifest


def cost_svg(data: dict, max_rows: int = 12) -> tuple[str, dict]:
    workload = data.get("workload") or {}
    in_m = float(workload.get("input_m", 10))
    out_m = float(workload.get("output_m", 2))
    rows = []
    for index, model in enumerate(data.get("models", [])):
        try:
            price_in = float(model.get("price_in", model.get("in")))
            price_out = float(model.get("price_out", model.get("out")))
        except (TypeError, ValueError):
            continue
        monthly = price_in * in_m + price_out * out_m
        rows.append({
            "name": model.get("name", ""),
            "price_in": price_in,
            "price_out": price_out,
            "in_cost": price_in * in_m,
            "out_cost": price_out * out_m,
            "monthly": monthly,
            "color": color_for(model, index),
        })
    if not rows:
        raise ValueError("no priced models to render")
    rows.sort(key=lambda m: m["monthly"])
    rows = rows[:max_rows]

    peak = max(m["monthly"] for m in rows)
    step = 50 if peak <= 300 else 100
    max_val = max(step, math.ceil(peak / step) * step)

    left, right = 250, 790
    width = right - left
    row_h, bar_h = 40, 20
    height = 58 + len(rows) * row_h + 56
    axis_y = height - 40

    parts = [
        f'<svg viewBox="0 0 900 {height}" role="img" class="data-chart" '
        f'aria-label="同一负载下各模型月成本堆叠条形图" xmlns="http://www.w3.org/2000/svg">'
    ]
    parts.append('<g stroke="%s" stroke-width="1">' % GRID)
    for tick in range(0, max_val + 1, step):
        x = left + tick / max_val * width
        parts.append(f'<line x1="{x:.1f}" y1="58" x2="{x:.1f}" y2="{axis_y}"/>')
    parts.append("</g>")

    for index, row in enumerate(rows):
        y = 70 + index * row_h
        in_w = row["in_cost"] / max_val * width
        out_w = row["out_cost"] / max_val * width
        name = fit_label(row["name"], 40)
        parts.append(
            f'<text x="240" y="{y + 15}" font-size="12" fill="#3C4047" '
            f'text-anchor="end" font-family="sans-serif">{esc(name)}</text>'
        )
        if in_w > 0:
            parts.append(f'<rect x="{left}" y="{y}" width="{in_w:.1f}" height="{bar_h}" fill="{INPUT_FILL}"/>')
        if out_w > 0:
            parts.append(
                f'<rect x="{left + in_w:.1f}" y="{y}" width="{out_w:.1f}" '
                f'height="{bar_h}" fill="{OUTPUT_FILL}"/>'
            )
        end = left + in_w + out_w
        label_x = end + 8
        parts.append(
            f'<text x="{label_x:.1f}" y="{y + 15}" font-size="11" fill="{INK}" '
            f'text-anchor="start" font-family="monospace">¥{fmt(row["monthly"])}</text>'
        )

    parts.append(f'<line x1="{left}" y1="{axis_y}" x2="{right}" y2="{axis_y}" stroke="{AXIS}"/>')
    for tick in range(0, max_val + 1, step):
        x = left + tick / max_val * width
        parts.append(
            f'<text x="{x:.1f}" y="{axis_y + 20}" font-size="10.5" fill="{TICK}" '
            f'text-anchor="middle" font-family="monospace">{tick}</text>'
        )
    parts.append("</svg>")
    manifest = {
        "viewBox": f"0 0 900 {height}",
        "max_value": max_val,
        "rows": [
            {
                "name": m["name"],
                "monthly": round(m["monthly"], 1),
                "input_cost": round(m["in_cost"], 1),
                "output_cost": round(m["out_cost"], 1),
            }
            for m in rows
        ],
        # Legend metadata: each bar is solid; input/output segment colors are
        # attached so a legend generator can consume the unified series key.
        "series": [
            {
                "name": m["name"],
                "color": m["color"],
                "dash": False,
                "input_color": INPUT_FILL,
                "output_color": OUTPUT_FILL,
            }
            for m in rows
        ],
    }
    return "\n".join(parts), manifest


def _color_distance(a: str, b: str) -> int:
    def rgb(value):
        value = value.lstrip("#")
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    ra, ga, ba = rgb(a)
    rb, gb, bb = rgb(b)
    return abs(ra - rb) + abs(ga - gb) + abs(ba - bb)


def long_context_svg(data: dict, max_series: int = 5) -> tuple[str, dict]:
    buckets = data.get("long_context_buckets") or ["64K–128K", "128K–256K", "256K–512K", "512K–1M"]
    series = []
    for index, model in enumerate(data.get("models", [])):
        values = model.get("long_context")
        if not isinstance(values, list) or len(values) != len(buckets):
            continue
        if any(v is None for v in values):
            continue
        series.append({
            "name": model.get("name", ""),
            "values": [float(v) for v in values],
            "color": color_for(model, index),
        })
    if not series:
        raise ValueError("no long_context series to render")
    series = series[:max_series]

    left, right = 70, 780
    top, bottom = 60, 300
    width = right - left
    height = 360

    parts = [
        '<svg viewBox="0 0 900 360" role="img" class="data-chart" '
        'aria-label="长上下文多轮检索得分随长度变化折线图" xmlns="http://www.w3.org/2000/svg">'
    ]
    parts.append('<g stroke="%s" stroke-width="1">' % GRID)
    for value in (60, 120, 180, 240):
        parts.append(f'<line x1="{left}" y1="{value}" x2="{right}" y2="{value}"/>')
    parts.append("</g>")
    parts.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="{AXIS}"/>')

    for value in (0, 25, 50, 75, 100):
        y = bottom - value / 100 * (bottom - top)
        parts.append(
            f'<text x="{left - 14}" y="{y + 4}" font-size="10.5" fill="{TICK}" '
            f'text-anchor="end" font-family="monospace">{value}</text>'
        )

    # Decide dash flags in a pre-pass so the blue pair rule is independent of
    # series order/count; generic near-color rule still applies as before.
    used_colors: list[str] = []
    dash_flags: list[bool] = []
    for item in series:
        dash_flags.append(any(_color_distance(item["color"], c) < 60 for c in used_colors))
        used_colors.append(item["color"])
    pair_indexes = [i for i, item in enumerate(series) if item["color"].upper() in BLUE_PAIR]
    if len({series[i]["color"].upper() for i in pair_indexes}) == 2:
        if not any(dash_flags[i] for i in pair_indexes):
            dash_flags[pair_indexes[-1]] = True

    for index, item in enumerate(series):
        dash = dash_flags[index]
        item["dash"] = dash
        points = []
        for i, value in enumerate(item["values"]):
            x = left + i * width / (len(buckets) - 1)
            y = bottom - max(0.0, min(100.0, value)) / 100 * (bottom - top)
            points.append(f"{x:.1f},{y:.1f}")
        points_str = " ".join(points)
        dash_attr = ' stroke-dasharray="7 4"' if dash else ""
        parts.append(
            f'<polyline points="{points_str}" fill="none" stroke="{item["color"]}" '
            f'stroke-width="2.5"{dash_attr}/>'
        )
        for i, value in enumerate(item["values"]):
            x = left + i * width / (len(buckets) - 1)
            y = bottom - max(0.0, min(100.0, value)) / 100 * (bottom - top)
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.2" fill="{item["color"]}"/>')

    for i, label in enumerate(buckets):
        x = left + i * width / (len(buckets) - 1)
        parts.append(
            f'<text x="{x:.1f}" y="{bottom + 26}" font-size="10.5" fill="{TICK}" '
            f'text-anchor="middle" font-family="monospace">{esc(label)}</text>'
        )
    parts.append("</svg>")

    manifest = {
        "viewBox": "0 0 900 360",
        "buckets": buckets,
        "series": [
            {
                "name": item["name"],
                "color": item["color"],
                "dash": bool(item.get("dash")),
                "values": item["values"],
            }
            for item in series
        ],
    }
    return "\n".join(parts), manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("data")
    parser.add_argument("--out", default="charts")
    args = parser.parse_args()

    with open(args.data, encoding="utf-8") as handle:
        data = json.load(handle)
    os.makedirs(args.out, exist_ok=True)

    manifest = {"source": os.path.basename(args.data)}
    for name, renderer in (
        ("capability", capability_svg),
        ("cost", cost_svg),
        ("long_context", long_context_svg),
    ):
        svg, meta = renderer(data)
        path = os.path.join(args.out, f"{name}.svg")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(svg)
        meta["file"] = path
        manifest[name] = meta
        print(f"wrote {path}")

    with open(os.path.join(args.out, "charts.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
    print(f"wrote {os.path.join(args.out, 'charts.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
