---
name: business-finance-brief
version: 1.5.0
display_name: 商业财经简报
display_name_en: Business & Finance Brief
description: "生成或更新商业财经简报（日报/周报/月报、近一日/近两日/近一周/近一月、自定义日期区间），交付经机器校验的自包含响应式 HTML 报告（含中美证券市场行情图表）。流程涵盖多源检索窗口内财经要闻、交叉核验行情数据、按影响力/市场关注度/时效性/传播热度四维加权评分、去重排序与分级渲染；数据与链接均来自可核验的公开报道，严禁编造。当用户要求商业财经简报、财经日报/周报/月报、商业财经要闻汇总、近 N 日或指定区间财经回顾、business & finance brief，或要求调整既有商业财经简报的版式、条目或行情时使用。"
description_en: "Generates or updates business and finance briefings (daily, weekly, monthly, rolling presets such as last 1/2 days or last 1 week/1 month, or custom date ranges) as validated, self-contained responsive HTML reports featuring China and US securities market charts. Covers multi-source news research within the target window, cross-checked market quotes, four-dimension weighted scoring (impact, attention, timeliness, heat), deduplication and ranking; all figures and URLs come from verifiable public sources and must never be fabricated. Use when the user asks for a business & finance brief, financial daily/weekly/monthly report, market news digest, or a recap over recent days or a custom date range, or wants to adjust the layout, items, or market data of an existing brief."
examples_zh:
  - "生成今天的商业财经简报"
  - "帮我做一份本周的商业财经周报，要有中美股市行情"
  - "整理一份近一周的财经要闻简报，保存为 HTML"
  - "出一份 12 月 1 日到 12 月 20 日的商业财经简报"
  - "在刚才那份财经简报的基础上补充今天的 A 股收盘行情，重新生成一版"
examples_en:
  - "Generate today's business and finance brief"
  - "Create a business and finance weekly report for this week with China and US market data"
  - "Put together a business news brief covering the past week as an HTML report"
  - "Build a business and finance brief covering December 1 to December 20"
  - "Add today's A-share closing market data to the finance brief we just made and regenerate it"
agent_created: true
---

# 商业财经简报

按「检索 → 评分 → 排序去重 → 渲染 → 校验 → 交付」流水线生成版式固定的 HTML 财经简报。核心原则：**所有数据与链接必须来自可核验的公开报道，严禁编造点位、涨跌幅、金额或 URL**。

## 使用场景与窗口规则

适用于：生成商业财经日报 / 周报 / 月报、近 N 日要闻或指定起止日期的区间简报（business & finance brief）；以及在既有「商业财经」报告基础上调整版式、条目或补充行情。

类型由用户指令决定，未指明时按**日报**处理（无需反问）；当前日期一律取自系统时间。

| 指令 | `--preset` | 窗口起点 | 类型标签 / 副标题前缀 | 检索 `freshness` |
|---|---|---|---|---|
| 日报（默认） | `today` | 今日 00:00 | 日报 / 今日 | `d1` |
| 周报 | `this_week` | 本周一 00:00 | 周报 / 本周 | `d7` |
| 月报 | `this_month` | 本月 1 日 00:00 | 月报 / 当月 | `d30` |
| 近一日 | `recent_1d` | 昨日 00:00 | 近一日 / 近一日 | `d2` |
| 近两日 | `recent_2d` | 前日 00:00 | 近两日 / 近两日 | `d3` |
| 近一周 | `recent_1w` | 上周一 00:00 | 近一周 / 近一周 | `d8` |
| 近一月 | `recent_1m` | 上月 1 日 00:00 | 近一月 / 近一月 | `d31` |
| 自定义区间（`--start` / `--end`） | `custom` | `--start` 当日 00:00 | 区间 / 所选区间 | 按跨度推算 |

- **窗口语义**：「近一日」为滚动两日（昨日 00:00 至当前，与日报窗口重叠），「近两日」为滚动三日；此为既定预设语义，按需选用即可，不要修改。预设窗口终点取 `generated_at`（缺省当前时刻）；`--end` 仅给日期时自动补至 23:59:59。
- **文件名**：`商业财经简报 {类型标签} {yyyyMMdd}.html`（空格分隔，不用下划线），日期取**窗口起始日**而非运行时刻，例如 `商业财经简报 日报 20261210.html`。
- **`freshness` 与 `window_days`**：前者是用于 WebSearch 过滤的名义检索档位（预设固定，custom 按跨度推算），后者是实际统计跨度（截止日与起始日相差天数 + 1），二者均输出在 `REPORT_OK` 中。custom 档位映射见 `references/data-schema.md`。

## 工作流程

### 第 1 步 · 检索素材

- 按 `references/scoring.md` 的「检索矩阵」执行 6—10 组 WebSearch，时间过滤（`freshness`）与窗口匹配；周报 / 月报 / 近 N 日须覆盖窗口内较早的事件，不能只堆最近 24 小时。
- 检索方向与成稿分类口径不同：成稿每条只能归入七类之一——**宏观政策、海外市场、资本市场、公司动态、产业科技、消费地产、机构观点**（归类规则见 `scoring.md` 第五节）。
- 另行检索「A股 午盘/收盘 上证指数 涨跌幅」「恒生指数 收盘」「美股 三大指数 收盘」为行情板块取证。**指数点位、涨跌幅、成交额须经至少两个独立来源交叉核对**；来源冲突时采用交易所或主流财经媒体的收盘口径，并在 `market.note` 注明时点（如「A股 12月10日午间收盘 · 美股 12月9日收盘」）。

### 第 2 步 · 组稿与评分

收集 40—70 条候选，参照 `assets/brief.example.json` 编写 `brief.json`（完整字段契约与 `REPORT_OK` 字段说明见 `references/data-schema.md`）。四维分数按 0—100 打分（锚点见 `references/scoring.md`），脚本自动完成评分、分级、排序与截断：

```text
综合热度 = 影响力×0.4 + 关注度×0.25 + 时效性×0.15 + 热度×0.2
S ≥ 90 · A ≥ 80 · B ≥ 70 · C < 70
排序键：(-综合热度, -影响力, -关注度)，上限 64 条
```

字段要求：

- `title`：一句话说清「主体 + 动作 + 关键数字」，不超过 45 字，不堆砌书名号
- `summary`：2—4 句客观事实，必须包含具体数字（金额、比例、点位、时限），不写评论
- `value`：1—2 句说明「为何重要、如何传导」，可点明受益 / 受损链条
- `time`：`12月10日 03:00`；仅有日期时写 `12月10日`
- `source`：媒体名称，多家用 ` / ` 分隔，官方机构优先
- `url`：真实可访问的原文链接，禁止占位符或搜索结果页
- `category`：仅限上述七个标签之一；**四维分数（`impact` / `attention` / `timeliness` / `heat`）缺一不可**

### 第 3 步 · 渲染

将 `SKILL_DIR` 替换为本技能的实际安装目录（WorkBuddy / CodeBuddy 默认挂载路径如下）：

```bash
SKILL_DIR="$HOME/.workbuddy/skills/business-finance-brief"
python "$SKILL_DIR/scripts/build_report.py" --data ./brief.json --out-dir .
```

| 参数 | 作用 |
|---|---|
| `--mode 周报` | 覆盖 json 中的报告类型（日报 / 周报 / 月报） |
| `--preset recent_1w` | 指定统计窗口预设（取值见上表 `--preset` 列），覆盖 json 中的 `preset` |
| `--start / --end` | 自定义区间起止日期（对应 `custom` 预设） |
| `--date 2026-12-10` | 固定统计基准日（覆盖 `as_of`），便于复现 |
| `--out-dir` | 输出目录，缺省为当前目录 |
| `--dry` | 仅打印文件名、窗口、分级与告警，不写出文件 |
| `--lax` | 应急宽松模式（见下文），非必要不使用 |
| `--no-emit-data` | 不输出同名 `.json` 数据副本（默认输出，便于复现与增量更新） |

先运行 `--dry` 核对文件名、标题、统计窗口、`S+A` 占比与告警，确认无误后再正式渲染。

**严格模式与 `window_text`**（详细对照表见 `data-schema.md`「严格与宽松模式」）：

- 默认严格模式：分类越界、四维缺分、`generated_at` 与统计基准日（`as_of` / `--date`）不一致均直接报错退出。**应先修正数据，不要用 `--lax` 掩盖问题**。确需应急时使用 `--lax`：非法分类归入「其他」、缺分按 50 计、冲突的截止时间回填基准日 23:59:59，并附带告警；其中「其他」分类**必须人工重新归入七类**后才算严格交付。
- 自定义 `window_text` 必须同时包含计算出的窗口起始日（`X月X日`）与「数据截至」时分秒（`HH:MM:SS`），否则脚本回退为自动描述并告警。

### 第 4 步 · 校验

运行机器校验，结果必须为 `PASS`：

```bash
python "$SKILL_DIR/scripts/check_report.py" "<上一步生成的 HTML 路径>"
```

- **ERROR 一律修复**：板块缺失或错序、锚点悬空、时间戳降级、非法分类标签（非七类且非「其他」）、分类无法复位、涨跌方向错误、行情刻度不对称、引用外部资源等。
- **WARN 逐条评估**，重点关注：S 级为 0、S+A 占比偏离 15%—40% 目标区间、满格条形（WARN 而非 ERROR，需检查刻度是否覆盖最大涨跌幅）、存在「其他」分类（需人工重新归类）。

机器校验通过后进行人工复核：

1. 热点前五排序与正文一致，点击可跳转至对应卡片；
2. 每条摘要中的数字均可在原文核实，单位与口径一致（同比 / 环比、人民币 / 美元）；
3. 行情板块的每个数字均已在条目叙述中出现，未为图表单独编数；
4. 1440px 与 390px 两种宽度下无横向滚动和文字溢出，副标题第二行不折行；
5. 打印预览下筛选栏与原文链接隐藏，卡片不跨页断裂。

## 硬性约束

- **禁止主动创建定时任务或自动化**：报告仅由用户指令触发，脚本只手动执行。
- **版式固定**：文件名、标题、副标题、板块顺序、配色与断点非用户明确要求不得改动（规范见 `references/design.md`）。
- **宁缺毋滥**：条目最多 64 条、按热点价值降序，不用无信息量的纯行情播报凑数。
- **单文件自包含 HTML**：CSS / JS 全部内联，不得引用外部 CDN、字体、图片、音视频、`<object>` 等资源（校验会扫描 `url()` 及 `src` / `data` 外链）。
- **行文与行情规范**：简体中文、阿拉伯数字，金额使用「亿元 / 万亿港元 / 亿美元」等规范单位；行情涨跌采用涨红跌绿，条形正向右、负向左，数据与正文一致。

## 文件结构与自测

```text
business-finance-brief/
├── SKILL.md
├── scripts/
│   ├── build_report.py        # brief.json → 单文件 HTML（含全部样式与交互）
│   ├── check_report.py        # 交付前校验：结构、锚点、分类、配色、刻度
│   └── selftest.py            # 脚本自测：三模式 + 预设 + 边界
├── references/
│   ├── scoring.md             # 检索矩阵、四维打分锚点、去重与剔除规则
│   ├── data-schema.md         # brief.json 字段契约与完整样例
│   └── design.md              # 版式、配色、断点、图表机制
└── assets/
    └── brief.example.json     # 6 条示例数据，可直接复制改写
```

修改 `build_report.py` 或 `check_report.py` 后，须运行 `python "scripts/selftest.py"` 并确认输出 `SELFTEST_OK`。
