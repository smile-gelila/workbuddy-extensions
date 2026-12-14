---
name: llm-selection-report
version: 1.0.0
display_name: 大模型选型报告
display_name_en: LLM Selection Report
description: 生成或更新《大模型选型报告》——对比国产主流大模型的能力、价格与适用场景，产出自包含的单文件 HTML 报告（含能力/成本/长上下文图表、价格总表、场景卡、三层路由与来源）。当用户要求“大模型选型报告”“国产大模型横评/对比”“大模型能力价格场景报告”，或要求按季度刷新此类报告时使用。
description_en: "Generate or refresh the LLM Selection Report: compare mainstream China-market models on capability, price and fit, and deliver a self-contained single-file HTML report with capability / cost / long-context charts, a price table, scenario cards, a three-tier routing recommendation and sources. Use when asked for an LLM selection report, a China LLM head-to-head comparison, a capability-price-scenario report, or a quarterly refresh of such a report."
agent_created: true
---

# 大模型选型报告

## 用途

把“国产大模型怎么选”做成一份可支撑采购决策的研究报告：先给判断，再用可复算的数字和图表证明。默认读者是企业技术负责人/采购，不是模型爱好者。

默认样本：8 家厂商、10–12 款在售主力，最近 92 天公开信息。输出单文件 HTML，离线可开，不依赖 CDN。

## 工作流

### 0. 定范围（用默认值，不要反复追问）

- 时间窗：以 `as_of` 为终点向前 92 天；时效优先取来源的发布/更新日期 `source_pub_date`，没有该字段才退回读取日期 `source_date`。日期晚于 `as_of` 会触发 WARN。
- 价格：国内官网人民币刊例价，元 / 百万 token，不含税与促销。
- 能力：SuperCLUE 当期通用榜 + LongContext；国际模型只作灰色参考。
- 负载：每月 1,000 万输入 + 200 万输出；全篇统一。
- 路由：80% 轻量 / 15% 主力 / 5% 攻坚。

用户明确给了范围就服从；没给就按上面执行，并在报告方法节说明。

### 1. 取证

按可信度取三层，逐条记录“值 + 口径 + URL + source_date”：

1. 厂商官方价格页/模型文档（价格、上下文、最大输出以此为准）；
2. 官方发布稿/技术报告（参数、日期、官方基准）；
3. 第三方榜单与聚合站（SuperCLUE、Artificial Analysis、llmrates、NovAI）做交叉核对。

硬规则：

- 主表只放标准版价格；Highspeed、Batch、缓存、促销价放脚注。
- 厂商自报基准必须写“官方称”。
- 开源状态以 `as_of` 当天为准；“计划开源”不能写成“开源”。
- 每条来源都有日期，且不得晚于 `as_of`；模型首发早于窗口的，在方法节交代。

细口径、字段定义和 10 个常见错误见 `references/data-playbook.md`。

### 2. 建数据文件

把 `assets/sample-models-2026-12.json` 复制为工作目录的 `data/models.json`，**逐行替换**为本期数据；示例里的数字只用于校准，不得复用。

字段：`name`、`vendor`、`price_in`、`price_out`、`score`、`score_note`、`context`、`max_out`、`params`、`open`、`release`、`source_date`、`color`、`long_context`。
补充字段：`source_pub_date`（来源发布/更新日期，有时优先用于 92 天时效窗口）、`international`（国际参考标记，不占国内名次）、`price_in_display` / `price_out_display`（阶梯价展示文案，如 `6–10` / `24–40`；计算仍用数值 `price_in` / `price_out`）。完整说明见数据手册。

### 3. 算指标

```bash
python scripts/compute_metrics.py data/models.json --json-out data/metrics.json
```

输出月成本排序、1 分并列分组、路由加权成本与节省比例、国际参考分数及其与国内第一的差距、口径警告。报告里的每个数字都要能在这里复算；`reference_scores` 也在这里计算，不要手写国际分数。警告必须逐条处理，不能带着 WARN 交付。

### 4. 生成图表

```bash
python scripts/render_charts.py data/models.json --out charts
```

产出 `capability.svg`、`cost.svg`、`long_context.svg` 与 `charts.json`。SVG 直接替换模板里的 `{{CAPABILITY_SVG}}`、`{{COST_SVG}}`、`{{LONG_CONTEXT_SVG}}`。图例按 `charts.json` 的 series 生成：读取每个 `series[].dash`，为 `true` 的系列在名称后写“（虚线）”，否则留空；虚线由配色决定，不固定在某个图例槽位。模板末位槽位预留 `{{SERIES_DASH_NOTE}}`，沿用模板时按该槽位对应的 `dash` 填“（虚线）”或留空。

几何与手工兜底公式见 `references/chart-recipes.md`。所有图表必须内联，禁止外链图片、CDN、Chart.js。

### 5. 写报告

复制 `assets/report-shell.html` 为输出文件（建议命名 `大模型选型报告 YYYYMMDD.html`），替换所有 `{{PLACEHOLDER}}`。封面是页眉，不计章节；正文正好八章，与 `check_report.py` 的 `REQUIRED_SECTIONS` 一一对应。结构与文案规则见 `references/report-blueprint.md`：

- 封面（页眉）：标题 + 范围 + 四个关键数字；
1. 摘要 `#summary`：一句话结论 + 5 条带数字的判断；
2. 能力 `#capability`：总榜条形图 + 长上下文折线图 + 能力侧写矩阵；
3. 价格 `#price`：总表 + 4 个洞察 + 同负载成本图；
4. 场景 `#scenario`：8 张卡 + 三层路由 + 算账；
5. 厂商 `#vendor`：三条路线，不逐家写简介；
6. 采购 `#playbook`：六条规则 + 促销提醒；
7. 时间线 `#timeline`：8 次发布，4×2 网格；
8. 来源与方法 `#sources`：12–14 条带日期的来源 + 四段口径说明。

写作要求：先判断后证据；数字优先；归因清楚；标题有信息；不造词。

### 6. 质检与交付

```bash
python scripts/check_report.py "大模型选型报告 YYYYMMDD.html" --metrics data/metrics.json
```

必须输出 `QUALITY_OK`。带上 `--metrics` 后，`metrics.json` 里只要还有 WARN 就会 FAIL；必须先回到第 3 步修正数据并重新生成指标，把 WARN 清空后才能交付。脚本另会给字数、来源条数发 WARN，这类 WARN 不阻断 `QUALITY_OK`，但交付前仍建议补齐。再人工核对：

- 封面四个数字与正文一致；
- 价格表与成本图能对上；
- 并列、单价差距、节省比例可复算；
- 所有来源在窗口内，首发日期已标注；
- 390px 宽无横向溢出，打印不截断。

交付时给：一句话结论 + 3–5 个关键数字 + 文件路径。不要把全文粘进聊天。

如需同步到资料库，交给 library 技能处理（本技能不含该脚本）；更新已有页面时覆盖同一节点并保留链接，不要新建副本。

## 输出契约

- 单文件 HTML，`lang="zh-CN"`，离线可开。
- 3 张核心图（能力 / 成本 / 长上下文）+ 1 张能力侧写矩阵（表格）、2 张表、8 个章节，6,000–9,000 字。字数按「汉字数 + 拉丁词数」计：去标签、脚本、样式、SVG 与注释后，数 U+4E00–U+9FFF 汉字加连续 `[A-Za-z]` 拉丁词；`check_report.py` 对该目标只给 WARN，不阻断 `QUALITY_OK`。
- 封面 4 个数字；每节先给判断。
- 页脚含“数据截至”和“不构成采购承诺”。
- 无外链图片、无外部脚本/样式、无未替换占位符。

## 禁止事项

- 不得直接复用 `assets/sample-models-2026-12.json` 或示例报告里的市场数字。
- 不得把 Kimi K3 的 ¥20/¥100 当成 K3.1 Pro（后者标准版 ¥13/¥68）。
- 不得把 Batch/Highspeed/促销价混入主表。
- 不得把“计划开源”写成“开源”。
- 不得把厂商自报跑分当第三方结论。
- 不得手算后直接写数；必须过一遍 `compute_metrics.py`。

## 资源

| 路径 | 用途 |
|---|---|
| `assets/report-shell.html` | 设计系统 + 八章骨架（封面为页眉），复制后填充 |
| `assets/example-report-2026Q4.html` | 已完成范本，只看结构与排版，数字已过期 |
| `assets/sample-models-2026-12.json` | 数据 schema 与脚本校准样本，禁止复用数字 |
| `references/data-playbook.md` | 口径、字段、计算、校验、常见错误 |
| `references/report-blueprint.md` | 八章结构、文案规则、视觉规范、交付清单 |
| `references/chart-recipes.md` | 三类图的几何、配色、可访问性与质检 |
| `scripts/compute_metrics.py` | 月成本、并列、路由、国际参考、告警 |
| `scripts/render_charts.py` | 生成三张核心 SVG |
| `scripts/check_report.py` | 结构/自包含/披露项质检 |
