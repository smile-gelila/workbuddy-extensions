---
name: ai-llm-selection-report
version: 2.0.0
display_name: AI 大模型选型报告
display_name_en: AI LLM Selection Report
description: "生成或按季刷新《AI 大模型选型报告》：检索并交叉核验国产主流大模型的能力（SuperCLUE）、官网刊例价与适用场景，先用脚本算清月成本、并列与三层路由，再产出含能力、成本、长上下文三张内联图表的单文件离线 HTML（八章、价格总表、场景卡、带日期来源），交付前必须通过 check_report.py --metrics 的 QUALITY_OK 质检，可同名覆盖同步到资料库。当用户提到「AI 大模型选型报告」「国产大模型横评」「国产大模型对比」「大模型能力价格场景报告」「按季度更新大模型报告」时使用。"
description_en: "Generate or refresh the LLM Selection Report: research and cross-check mainstream China-market LLMs on capability (SuperCLUE), official list price and fit; compute monthly cost, ties and three-tier routing with bundled scripts before writing; deliver a self-contained single-file HTML report with three inline SVG charts, eight chapters, a price table, scenario cards and dated sources that passes check_report.py --metrics with QUALITY_OK. Use when asked for an LLM selection report, a China-market LLM head-to-head comparison, a capability-price-scenario report, or a quarterly refresh of such a report."
agent_created: true
---

# AI 大模型选型报告

## 用途

把“国产大模型怎么选”做成一份能支撑采购决策的研究报告：先给判断，再用可复算的数字和图表证明。默认读者是企业技术负责人与采购，不是模型爱好者。

默认样本：8 家厂商、10–12 款在售主力，`as_of` 往前 92 天公开信息。成品是单文件 HTML，离线可开，不依赖 CDN。

**目录约定**：下文 `$SKILL` 代指本技能目录（执行时替换为实际路径，如 `~/.workbuddy/skills/ai-llm-selection-report`）。在工作目录下建 `data/`、`charts/` 放中间产物，最终 HTML 放工作目录根；脚本一律用 `python "$SKILL/scripts/<name>.py"` 调用，不要假设当前目录就是技能目录。

**三条顺序不能乱**：先取证再建数据 → 先算指标再出图 → 先过质检再交付。正文数字只认 `data/metrics.json`、`charts/charts.json` 与带日期的来源，脚本算不出来的数字不写。

## 工作流

### 0. 定范围（用默认值，不要反复追问）

- 时间窗：`as_of` 往前 92 天；时效优先取来源的发布/更新日期 `source_pub_date`，没有该字段才退回读取日期 `source_date`；两者都不得晚于 `as_of`。
- 价格：国内官网人民币刊例价，元 / 百万 token，不含税、不含促销。
- 能力：SuperCLUE 当期通用榜 + LongContext 分档；分差 ≤ 1 分视为并列；国际模型只作灰色参考，不占国内名次。
- 负载：每月 1,000 万输入 + 200 万输出，全篇统一。
- 路由：80% 轻量 / 15% 主力 / 5% 攻坚。

用户明确给了范围就服从；没给就按上面执行，并在方法节说明。

### 1. 取证

按可信度分三层，逐条记录“值 + 口径 + URL + 日期”：

1. 厂商官网价格页 / 模型文档：价格、上下文、最大输出以此为准；
2. 官方发布稿 / 技术报告：参数、发布日期、官方基准；
3. 第三方榜单（SuperCLUE、Artificial Analysis）：能力分；聚合站与媒体只做交叉核对，不当唯一来源。

硬规则：

- 主表只放标准版价格；Highspeed、Batch、缓存、促销价放脚注。
- 厂商自报基准必须写“官方称”。
- 开源状态以 `as_of` 当天为准，“计划开源”不能写成“开源”。
- 每条来源都有日期且不晚于 `as_of`；模型首发早于窗口的，在方法节交代。

口径细则、归一化规则与十个常见错误见 `references/data-playbook.md`。

### 2. 建 `data/models.json`

把 `assets/sample-models-2026-12.json` 复制为 `data/models.json`，**逐行替换**为本期数据；示例数字只用于校准脚本，不得复用。

- 必填：`name`、`vendor`、`price_in`、`price_out`、`context`、`max_out`、`open`、`source_date`；选填：`score`、`score_note`、`params`、`release`、`color`、`long_context`、`source_pub_date`、`international`、`price_in_display` / `price_out_display`。
- 价格展示与计算分离：阶梯价用 `price_in_display` / `price_out_display`（如 `6–10`），计算仍用数值 `price_in` / `price_out`；缺少数值价格的模型会被成本图静默跳过，造成表图行数不一致。
- `routing[].models` 写模型名，必须与 `models[].name` 完全一致；脚本取层内模型月成本的均值作为层成本。
- `reference_scores[]` 写国际参考模型；其分数及“与国内第一的差距”由脚本计算，正文不得手写。
- `long_context` 只给有公开分档分的模型：数组长度等于 `long_context_buckets`（4 个桶），不得含 `null`；脚本最多取前 5 条进图。

完整 schema 见 `references/data-playbook.md` §2。

### 3. 算指标

```bash
python "$SKILL/scripts/compute_metrics.py" data/models.json --json-out data/metrics.json
```

输出月成本排序、1 分并列分组、路由加权成本与节省比例、国际参考分数及差距、口径警告。`data/metrics.json` 是后续质检的对账基准。

**警告逐条处理，不能带着 WARN 交付**：带 `--metrics` 质检时，`metrics.json` 里只要还有一条 WARN 就判 FAIL。修正数据后重跑本步。

### 4. 生成图表

```bash
python "$SKILL/scripts/render_charts.py" data/models.json --out charts
```

产出 `capability.svg`、`cost.svg`、`long_context.svg` 与 `charts.json`；把三个 SVG 原样替换模板里的 `{{CAPABILITY_SVG}}`、`{{COST_SVG}}`、`{{LONG_CONTEXT_SVG}}`。

- 图例按 `charts.json` 的 `series[]` 现场生成，不要沿用模板里写死的颜色和槽位：色块取 `series[].color`，`dash: true` 的系列名后加“（虚线）”；同色或同厂商的系列可合并为一个图例项（如国际参考合并为一项）。哪些系列虚线由配色距离决定（两条蓝色系同时出现时至少一条虚线），随数据变化。
- 不要手改 SVG 的数值标签，也不要给别的 SVG 加 `class="data-chart"`；数值对不上就改 `models.json` 重跑。
- 所有图表必须内联，禁止外链图片、CDN、Chart.js。

几何、配色与手工兜底公式见 `references/chart-recipes.md`。

### 5. 写报告

把 `assets/report-shell.html` 复制为输出文件（建议命名 `AI 大模型选型报告 YYYYMMDD.html`），先按数据扩展骨架，再替换所有 `{{PLACEHOLDER}}`。

**骨架只给了样板数量，必须扩展**：

- 价格表预置 2 行（`P1_*`、`P2_*`）→ 扩到 10–12 行，与 `models[]` 一一对应；
- 场景卡预置 2 张（`SC1_*`、`SC2_*`）→ 扩到 8 张；
- 时间线 8 条、判断 5 条、六条采购规则、来源 14 条已给足；复制块时保持 `id` 与锚点唯一。
- 主表“开源性”列的标签类名跟状态走：`tag open` 开源、`tag plan` 计划开源、`tag closed` 闭源或其他。

**结构固定为封面（页眉，不计章节）+ 八章**，章节 id 必须与 `check_report.py` 的 `REQUIRED_SECTIONS` 一致：

1. 摘要 `#summary`：一句话结论 + 5 条带数字的判断；
2. 能力 `#capability`：总榜条形图 + 长上下文折线图 + 能力侧写矩阵（矩阵容器 id 用 `capability-matrix`）；
3. 价格 `#price`：总表 + 4 个洞察 + 同负载成本图；
4. 场景 `#scenario`：8 张卡 + 三层路由 + 算一笔账；
5. 厂商 `#vendor`：三条路线，不逐家写简介；
6. 采购 `#playbook`：六条规则 + 促销提醒；
7. 时间线 `#timeline`：8 次发布，4×2 网格；
8. 来源与方法 `#sources`：12–14 条带日期的来源 + 四段口径说明。

**为通过自动对账而必须遵守的写法**：

- 封面 `<header class="cover">` 内四个 `<div class="num">` 依次是：样本模型数 → 国内最高总分 → 输入单价最大差距（最高输入价 ÷ 最低输入价）→ 三层路由节省比例；脚本按此顺序与 `metrics.json` 逐个核对。
- 算账句沿用可对账句式，如“加权月成本 ¥36.3”“较全量使用 Kimi K3.1 Pro 节省 86.4%”。“加权月成本 / 混合成本 … ¥X”和“节省 / 可省 / 省成本 / 低于 / 低 … X%”（包括“降低 30%”这类写法）都会被逐处与 `metrics.json` 比对；写折扣、促销或其他百分比时改用“6 折”“为目录价的 60%”等措辞。
- 提到国际参考模型时，模型名后 80 字内出现的第一个数字必须是它的分数（如“Gemini-4-Argon 73.62”），否则会被判为分数不一致。
- 来源行用 `<div class="src">`，至少 12 条，每条写清机构与日期。

结构细节、文案规则与视觉规范见 `references/report-blueprint.md`。写作要求：先判断后证据；数字优先；归因清楚；标题有信息；不造词；厂商自报基准写“官方称”。

### 6. 质检与交付

```bash
python "$SKILL/scripts/check_report.py" "AI 大模型选型报告 YYYYMMDD.html" --metrics data/metrics.json
```

必须输出 `QUALITY_OK`，且没有任何 FAIL。字数与来源条数只发 WARN、不阻断，交付前仍应补齐（正文目标 6,000–9,000 字，按汉字数 + 拉丁词数计）。

机器检查之外，人工核对：

- 封面四个数字与正文一致，且与 `data/metrics.json` 对得上；
- 价格表与成本图行数、金额能对上（同一负载）；
- 并列分组、单价差距、节省比例可复算；
- 所有来源在窗口内，首发日期已标注；
- 视觉：桌面 1280px 与手机 390px 各看一遍——页面本身不横向溢出（只有表格与图表容器内部可横向滑动），封面四宫格不换行，长模型名不压条形，打印不截断。本机有 Edge/Chrome 时可用 `--headless=new --screenshot` 自查；无头窗口有最小宽度，390px 需用 390px 宽的 iframe 包一层再截图。

交付时给：一句话结论 + 3–5 个关键数字 + 文件路径，不要把全文粘进聊天。

按季刷新时重走全流程（新 `as_of`、新数据、新文件名），不要在上期 HTML 上直接改数字。如需同步到资料库，交给 library 技能处理（本技能不含同步脚本）；更新已有页面时覆盖同一节点并保留链接，不要新建副本。

## 输出契约

- 单文件 HTML，`lang="zh-CN"`，离线可开：无外链图片、脚本、样式、字体。
- 8 个章节 id 齐全，另有 `id="capability-matrix"`；恰好 3 个 `class="data-chart"` 的 SVG；至少 2 张表、12 条 `<div class="src">`；不含未替换的 `{{`。
- 3 张核心图（能力 / 成本 / 长上下文）+ 1 张能力侧写矩阵；正文 6,000–9,000 字。
- 封面 4 个数字；每节先给判断。
- 页脚含“数据截至”和“不构成采购承诺”。

## 禁止事项

- 不得直接复用 `assets/sample-models-2026-12.json`、示例报告或数据手册校准快照里的市场数字。
- 不得把上一代或高档位价格安到当前标准版头上（如把 Kimi K3 的 ¥20/¥100 当成 K3.1 Pro；K3.1 Pro 标准版为 ¥13/¥68）。
- 不得把 Batch / Highspeed / 缓存 / 促销价混入主表，也不得用促销价做预算。
- 不得把“计划开源”写成“开源”。
- 不得把厂商自报跑分当第三方结论。
- 不得手算后直接写数；不得手改 SVG 数值标签或删减章节 id 来绕过质检。

## 资源

| 路径 | 用途 |
|---|---|
| `assets/report-shell.html` | 设计系统 + 八章骨架（封面为页眉）；价格表 2 行、场景卡 2 张为样板，需按数据扩展后填充 |
| `assets/example-report-2026Q4.html` | 已完成范本，只看结构与排版，数字已过期 |
| `assets/sample-models-2026-12.json` | 数据 schema 与脚本校准样本，禁止复用数字 |
| `references/data-playbook.md` | 口径、字段、计算、校验、常见错误 |
| `references/report-blueprint.md` | 八章结构、文案规则、视觉规范、交付清单 |
| `references/chart-recipes.md` | 三类图的几何、配色、可访问性与质检 |
| `scripts/compute_metrics.py` | 月成本、并列、路由、国际参考、告警 |
| `scripts/render_charts.py` | 生成三张核心 SVG 与 charts.json |
| `scripts/check_report.py` | 结构 / 自包含 / 对账质检 |
