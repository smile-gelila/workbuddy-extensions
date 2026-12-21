#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compute cost, capability and routing metrics for a China LLM selection report.

Usage:
    python compute_metrics.py <models.json> [--json-out metrics.json] [--window-days 92]

The input schema and field definitions live in references/data-playbook.md.
The script never invents data: every number it prints is derived from the input,
except for two explicit defaults when the input omits them: workload 10M input
+ 2M output tokens per month, and as_of = today. reference_scores, when given,
are computed here too (score and gap to the top domestic model).

Exit codes:
    0  metrics printed (warnings allowed)
    1  invalid input / no usable models
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

OPEN_STATES = {"开源", "计划开源", "闭源", "部分开源", "—"}


def parse_date(value):
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def fmt(value, nd=1):
    if value is None:
        return "—"
    text = f"{value:,.{nd}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def pct(value):
    return "—" if value is None else f"{value * 100:.1f}%"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("data", help="path to models.json")
    parser.add_argument("--json-out", help="write computed metrics as JSON")
    parser.add_argument("--window-days", type=int, default=92,
                        help="source freshness window in days (default 92)")
    args = parser.parse_args()

    try:
        with open(args.data, encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: cannot read {args.data}: {exc}")
        return 1

    models = data.get("models") or []
    if not models:
        print("ERROR: models is empty")
        return 1
    reference_scores = data.get("reference_scores") or []

    workload = data.get("workload") or {}
    try:
        in_m = float(workload.get("input_m", 10))
        out_m = float(workload.get("output_m", 2))
    except (TypeError, ValueError):
        print("ERROR: workload.input_m / output_m must be numbers")
        return 1
    if in_m <= 0 or out_m <= 0:
        print("ERROR: workload input_m / output_m must be > 0")
        return 1

    as_of = parse_date(data.get("as_of")) or dt.date.today()
    warnings: list[str] = []
    errors: list[str] = []
    rows: list[dict] = []
    seen: set[str] = set()

    for raw in models:
        name = str(raw.get("name") or "").strip()
        if not name:
            errors.append("存在缺少 name 的模型")
            continue
        if name in seen:
            warnings.append(f"重复模型名：{name}")
        seen.add(name)

        try:
            price_in = float(raw.get("price_in", raw.get("in")))
            price_out = float(raw.get("price_out", raw.get("out")))
        except (TypeError, ValueError):
            errors.append(f"{name}: price_in/price_out 不是数字")
            continue
        if price_in <= 0 or price_out <= 0:
            errors.append(f"{name}: price_in/price_out 必须 > 0")
            continue

        monthly = price_in * in_m + price_out * out_m
        blended = price_in + price_out
        ratio = price_out / price_in
        output_share = (price_out * out_m) / monthly if monthly else None

        score = raw.get("score")
        if score is not None:
            try:
                score = float(score)
            except (TypeError, ValueError):
                warnings.append(f"{name}: score 不是数字，已忽略")
                score = None

        row = {
            "name": name,
            "vendor": raw.get("vendor") or "—",
            "score": score,
            "score_note": raw.get("score_note") or "",
            "price_in": price_in,
            "price_out": price_out,
            "monthly": monthly,
            "blended_1m": blended,
            "ratio": ratio,
            "output_share": output_share,
            "context": raw.get("context") or "",
            "max_out": raw.get("max_out") or "",
            "params": raw.get("params") or "",
            "open": raw.get("open") or "—",
            "release": raw.get("release") or "",
            "source_date": raw.get("source_date") or "",
            "source_pub_date": raw.get("source_pub_date") or "",
            "color": raw.get("color") or "",
            "international": bool(raw.get("international")),
            "long_context": raw.get("long_context"),
        }
        rows.append(row)

        if ratio < 1 or ratio > 10:
            warnings.append(f"{name}: 输出/输入 = {ratio:.2f}，疑似单位或档位错误")
        if not row["context"]:
            warnings.append(f"{name}: 缺少 context")
        if not row["source_date"]:
            warnings.append(f"{name}: 缺少 source_date")
        else:
            source_date = parse_date(row["source_date"])
            if source_date is None:
                warnings.append(f"{name}: source_date 格式应为 YYYY-MM-DD")
            elif source_date > as_of:
                warnings.append(f"{name}: source_date {row['source_date']} 晚于 as_of，疑似未来日期")

        window_field = "source_date"
        window_date = parse_date(row["source_date"]) if row["source_date"] else None
        if row["source_pub_date"]:
            window_field = "source_pub_date"
            window_date = parse_date(row["source_pub_date"])
            if window_date is None:
                warnings.append(f"{name}: source_pub_date 格式应为 YYYY-MM-DD")
            elif window_date > as_of:
                warnings.append(
                    f"{name}: source_pub_date {row['source_pub_date']} 晚于 as_of，疑似未来日期"
                )
        if window_date and (as_of - window_date).days > args.window_days:
            warnings.append(
                f"{name}: {window_field} {window_date.isoformat()} 超出 {args.window_days} 天窗口"
            )
        if row["open"] not in OPEN_STATES:
            warnings.append(f"{name}: open='{row['open']}' 不在 {sorted(OPEN_STATES)}")

    if errors:
        for item in errors:
            print(f"ERROR: {item}")
        print(f"\n{len(errors)} error(s), cannot compute metrics.")
        return 1

    # --- cost ranking -----------------------------------------------------
    by_cost = sorted(rows, key=lambda item: item["monthly"])
    for index, row in enumerate(by_cost, 1):
        row["cost_rank"] = index

    # --- capability ranking and 1-point tie groups ------------------------
    domestic = [row for row in rows if row["score"] is not None and not row["international"]]
    domestic.sort(key=lambda item: item["score"], reverse=True)

    tie_groups: list[list[dict]] = []
    for row in domestic:
        if not tie_groups:
            tie_groups.append([row])
            continue
        head = tie_groups[-1][0]
        if head["score"] - row["score"] <= 1.0:
            tie_groups[-1].append(row)
        else:
            tie_groups.append([row])

    # --- routing ----------------------------------------------------------
    lookup = {row["name"]: row for row in rows}
    routing_out: list[dict] = []
    routed_blended = None
    savings = None
    routing = data.get("routing") or []
    if routing:
        total_share = 0.0
        for tier in routing:
            try:
                share = float(tier.get("share", 0))
            except (TypeError, ValueError):
                warnings.append(f"路由层 {tier.get('tier', '?')}: share 不是数字，已跳过")
                continue
            names = tier.get("models") or []
            costs = [lookup[name]["monthly"] for name in names if name in lookup]
            missing = [name for name in names if name not in lookup]
            if missing:
                warnings.append(f"路由层 {tier.get('tier', '?')}: 未找到模型 {missing}")
            if not costs:
                warnings.append(f"路由层 {tier.get('tier', '?')}: 没有可用模型")
                continue
            unit_cost = sum(costs) / len(costs)
            total_share += share
            routing_out.append({
                "tier": tier.get("tier") or "",
                "share": share,
                "models": names,
                "tier_monthly": unit_cost,
                "weighted": share * unit_cost,
            })
        if abs(total_share - 1) > 0.01:
            warnings.append(f"路由 share 合计为 {total_share:.2f}，应等于 1")
        if routing_out:
            routed_blended = sum(item["weighted"] for item in routing_out)
            max_cost = max(row["monthly"] for row in rows)
            savings = 1 - routed_blended / max_cost if max_cost else None

    # --- international reference scores -----------------------------------
    top_domestic = domestic[0] if domestic else None
    ref_rows: list[dict] = []
    for raw in reference_scores:
        name = str(raw.get("name") or "").strip()
        try:
            score = float(raw.get("score"))
        except (TypeError, ValueError):
            warnings.append(f"国际参考 {name or '?'} 的 score 不是数字，已跳过")
            continue
        gap = top_domestic["score"] - score if top_domestic else None
        ref_rows.append({
            "name": name,
            "vendor": raw.get("vendor") or "—",
            "score": score,
            "score_note": raw.get("score_note") or "",
            "gap_to_top_domestic": gap,
        })

    # --- print markdown ---------------------------------------------------
    print(f"# AI 模型选型指标（as_of {as_of.isoformat()}）\n")
    print(f"负载：每月 {fmt(in_m)}M 输入 + {fmt(out_m)}M 输出；价格单位：元 / 百万 token。\n")

    print("## 1. 成本（按相同负载，升序）\n")
    print("| # | 模型 | 厂商 | 输入 / 输出 | 月成本 | 输出占比 | 1M+1M |")
    print("|---|---|---|---|---|---|---|")
    for row in by_cost:
        print(
            f"| {row['cost_rank']} | {row['name']} | {row['vendor']} | "
            f"{fmt(row['price_in'])} / {fmt(row['price_out'])} | "
            f"¥{fmt(row['monthly'])} | {pct(row['output_share'])} | ¥{fmt(row['blended_1m'])} |"
        )

    print("\n## 2. 能力（同分差 ≤ 1 分视为并列）\n")
    print("| 组 | 模型 | 分数 | 说明 |")
    print("|---|---|---|---|")
    for group_index, group in enumerate(tie_groups, 1):
        for row in group:
            print(
                f"| {group_index} | {row['name']} | {row['score']:.2f} | "
                f"{row['score_note'] or ''} |"
            )
    if not domestic:
        print("| — | 无数值分数 | — | 补充 score 后可计算 |")

    print("\n## 3. 三层路由\n")
    if routing_out:
        print("| 层 | 流量占比 | 代表模型 | 层月成本 | 加权 |")
        print("|---|---|---|---|---|")
        for item in routing_out:
            print(
                f"| {item['tier']} | {pct(item['share'])} | "
                f"{'、'.join(item['models'])} | ¥{fmt(item['tier_monthly'])} | "
                f"¥{fmt(item['weighted'])} |"
            )
        print(f"\n加权月成本：**¥{fmt(routed_blended)}**；"
              f"相对全量使用最贵模型（¥{fmt(max(row['monthly'] for row in rows))}）"
              f"节省 **{pct(savings)}**。")
    else:
        print("未提供 routing，跳过。")

    print("\n## 4. 国际参考（不占国内名次；差距 = 国内第一 − 参考）\n")
    if ref_rows:
        print("| 模型 | 厂商 | 分数 | 与国内第一的差距 | 口径 |")
        print("|---|---|---:|---:|---|")
        for row in ref_rows:
            gap_text = "—" if row["gap_to_top_domestic"] is None else f"{row['gap_to_top_domestic']:+.2f}"
            print(
                f"| {row['name']} | {row['vendor']} | {row['score']:.2f} | "
                f"{gap_text} | {row['score_note']} |"
            )
        if top_domestic:
            print(f"\n国内第一：{top_domestic['name']} {top_domestic['score']:.2f}。")
    else:
        print("未提供 reference_scores，跳过。")

    print("\n## 5. 校验\n")
    if warnings:
        for item in warnings:
            print(f"- WARN {item}")
    else:
        print("- PASS 未发现口径异常。")
    print(f"- INFO 共 {len(rows)} 个模型，{len(domestic)} 个有分数，"
          f"{len(routing_out)} 个路由层。")

    if args.json_out:
        payload = {
            "as_of": as_of.isoformat(),
            "workload": {"input_m": in_m, "output_m": out_m},
            "models": by_cost,
            "tie_groups": [[row["name"] for row in group] for group in tie_groups],
            "reference_scores": ref_rows,
            "routing": routing_out,
            "blended_monthly": routed_blended,
            "savings_vs_max": savings,
            "warnings": warnings,
        }
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        print(f"\n已写出 {args.json_out}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
