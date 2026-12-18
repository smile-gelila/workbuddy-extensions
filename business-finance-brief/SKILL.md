---
name: business-finance-brief
version: 1.4.2
display_name: 商业财经简报
display_name_en: Business & Finance Brief
description: "生成商业财经简报（日报 / 周报 / 月报 / 近一日 / 近两日 / 近一周 / 近一月 / 自定义区间）：多源检索统计窗口内的商业财经要闻，按事件影响力 40%、市场关注度 25%、时效性 15%、传播热度 20% 四维加权评分，去重排序后保留最多 64 条，输出含「中美证券市场行情」图表的响应式单文件 HTML 报告，交付前跑机器校验，并把报告 HTML 原文件上传到 ima 个人知识库「新闻资讯」，条目标题与输出报告文件名完全一致（含日期与 .html），同名只更新内容，不新建笔记。当用户提到商业财经简报、商业财经日报/周报/月报、business & finance brief 时使用。"
description_en: "Generate a business & finance brief (daily / weekly / monthly / rolling N days / custom range): research the window's business & finance news, score each item on impact 40%, attention 25%, timeliness 15%, buzz 20%, dedupe and keep up to 64 items, render a responsive single-file HTML report with a China/US market dashboard, validate it before delivery, then upload the report HTML file itself to the ima personal knowledge base \"新闻资讯\" with the entry title exactly equal to the output report filename (date and .html included), replacing the same-title entry in place without creating new notes."
agent_created: true
---

# 商业财经简报

把「检索 → 评分 → 排序去重 → 渲染 → 校验 → 归档」固化成一条可复现的流水线，产出与已确认版式完全一致的 HTML 报告。核心原则：**所有数字都必须来自可核验的公开报道，不编造点位、涨跌幅、金额与链接**。

## 何时使用

- 用户要求「商业财经简报 / 商业财经日报/周报/月报 / business & finance brief」
- 用户要求「近三天 / 最近一周的商业财经要闻」，或给定起止日期要一个区间简报
- 用户要求延续已有的「商业财经」报告体系，或在其上改版式、改条目、补行情
- 需要把成稿的报告 HTML 文件同步到 ima 个人知识库「新闻资讯」（条目标题与报告文件名完全一致，同名只更新内容、不新建笔记）

报告类型由用户指令决定，缺省为**日报**：

| 指令 | 窗口起点 | 文件名日期 | 副标题前缀 | 检索 freshness |
|---|---|---|---|---|
| 日报 | 今日 00:00 | 今日 | 今日 | `d1` |
| 周报 | 本周一 00:00 | 本周一 | 本周 | `d7` |
| 月报 | 本月 1 日 00:00 | 本月 1 日 | 当月 | `d30` |
| 近一日 / 近两日 | 昨天 / 前天 00:00 | 昨天 / 前天 | 近一日 / 近两日 | `d2` / `d3` |
| 近一周 | 上周一 00:00 | 上周一 | 近一周 | `d8` |
| 近一月 | 上月 1 日 00:00 | 上月 1 日 | 近一月 | `d31` |
| 自定义区间 | 用户给定的 `--start` | 起点当日 | 所选区间 | 按跨度推算 |

**近一日是滚动两日**（昨日 00:00 至当前，跨两个自然日，与今日 00:00 起的日报窗口重叠）；近两日是滚动三日（前天 00:00 至当前）。这是既有预设语义，不要改动，按需选日报或近一日即可。

表中的 `freshness` 是**名义检索过滤档位**（写入 `REPORT_OK.freshness`，用于 WebSearch 时间过滤）；`window_days` 是**实际统计跨度**（截止日与起始日相差天数 + 1，写入 `REPORT_OK.window_days`）。两者不再由同一公式推算：`custom` 的名义档位按跨度取 `≤1→d1`、`≤2→d2`、`≤3→d3`、`≤7→d7`、`≤8→d8`、`≤31→d31`，更大跨度按天数向上取整；实际跨度只看 `window_days`。

文件名中的日期取**统计窗口起始日**，不是运行时刻：`商业财经 日报 20261210.html`。各段之间用**空格**分隔，不使用下划线。窗口终点按类型确定：预设取 `generated_at`（缺省当前时刻），自定义区间取 `--end`（只给日期时补到 23:59:59，起止同日也能得到整日窗口）。脚本把「数据截至」写到秒，并保证它与统计区间自洽。

## 工作流

### 第 1 步 · 确定参数

确认报告类型与统计窗口。若用户没说类型，按日报处理，不要反问。当前日期从系统时间取，不靠记忆推断。

用户给了起止日期就用 `--start / --end`；只说「近几天」就按上表选预设，不要自己编窗口。

### 第 2 步 · 检索素材

按 `references/scoring.md` 的「检索矩阵」执行 6—10 组 WebSearch，覆盖宏观政策、海外市场、A股港股、美股、公司动态、产业科技、消费地产、资本市场制度、机构观点、风险事件等方向；时间过滤与窗口匹配（见上表 freshness）。周报/月报/近 N 日要补齐窗口内前几天的事件，不能只堆最近 24 小时。

成稿时每条只能归入七个分类标签之一：宏观政策、海外市场、资本市场、公司动态、产业科技、消费地产、机构观点。七个标签是归类口径，与上面的检索方向并非一一对应。同时单独检索「A股 午盘/收盘 上证指数 涨跌幅」「恒生指数 收盘」「美股 三大指数 收盘」，为行情板块取证。

**行情数据必须至少两个独立来源交叉核对**（指数点位、涨跌幅、成交额）。来源冲突时取交易所或主流财经媒体的收盘口径，并在 `market.note` 注明时点（如「A股 12月10日午间收盘 · 美股 12月9日收盘」）。

### 第 3 步 · 组稿与评分

先收集 40—70 条候选，再写 `brief.json`。每条按四维打 0—100 分（锚点见 `references/scoring.md`），脚本会自动算综合热度、分级、排序、截断：

```
综合热度 = 影响力×0.4 + 关注度×0.25 + 时效性×0.15 + 热度×0.2
S ≥ 90 · A ≥ 80 · B ≥ 70 · C < 70
排序键：(-综合热度, -影响力, -关注度)，上限 64 条
```

字段写法要求（完整契约见 `references/data-schema.md`）：

- `title`：一行讲清「谁 + 做了什么 + 关键数字」，不超过 45 字，不堆书名号
- `summary`：2—4 句，必须含具体数字（金额、比例、点位、时限），是事实而非评论
- `value`：1—2 句，回答「为什么重要、怎么传导」，可点出受益/受损链条
- `time`：`12月10日 03:00` 格式；只有日期时写 `12月10日`
- `source`：媒体名，多家用 ` / ` 分隔；官方机构优先
- `url`：必须是真实可打开的原文链接，禁止占位符与搜索页
- `category`：**只能**用七个既定标签之一
- 四维分数：**四条必填**，缺一条脚本就拒绝渲染

可直接复制 `assets/brief.example.json` 改写。

### 第 4 步 · 渲染

```bash
SKILL_DIR="<本技能目录>"   # 如 ~/.workbuddy/skills/business-finance-brief
python "$SKILL_DIR/scripts/build_report.py" --data ./brief.json --out-dir .
```

`SKILL_DIR` 要换成实际安装路径（WorkBuddy / CodeBuddy 下本技能在 `~/.workbuddy/skills/business-finance-brief`，与上方示例一致），不要照抄别人机器上的绝对路径。

常用参数：

| 参数 | 作用 |
|---|---|
| `--mode 周报` | 覆盖 json 中的类型（日报 / 周报 / 月报） |
| `--preset recent_2d` | 滚动预设：`today` / `recent_1d`(近一日) / `recent_2d`(近两日) / `recent_1w`(近一周) / `recent_1m`(近一月)；另有 `this_week` / `this_month` |
| `--start / --end` | 自定义区间；`--end` 只给日期时自动补到 23:59:59 |
| `--date 2026-12-10` | 固定统计基准日，便于复现 |
| `--out-dir` | 输出目录，缺省当前目录 |
| `--dry` | 只打印文件名、窗口、分级与告警，不写文件 |
| `--lax` | 宽松模式：非法分类归入「其他」、缺评分按 50 分；产物可交付但带 WARN，「其他」需人工重新归类才能严格交付 |
| `--no-emit-data` | 不写出同名 `.json` 数据副本（默认会写，便于复现与下午增量更新） |

先跑 `--dry` 核对文件名、标题、统计窗口、`S+A` 占比与告警，再正式渲染。脚本末尾输出 `REPORT_OK {json}`，其中 `file` 是产物路径、`sa_ratio` 是 S+A 占比、`freshness` 是名义检索档位、`window_days` 是实际统计跨度、`warnings` 是全部告警。自定义 `window_text` 必须包含计算出的窗口起始日与「数据截至」时分秒，否则脚本回退到自动文本并告警。

默认**严格校验**：分类不在七类、四维缺字段、`generated_at` 与统计基准日冲突，都会直接报错退出。这些错误不该用 `--lax` 糊过去，先修数据。加了 `--lax` 时产物可交付但带 WARN，不代表数据已达标。

### 第 5 步 · 校验

先跑机器校验：

```bash
python "$SKILL_DIR/scripts/check_report.py" "<上一步的产物>.html"
```

必须 `PASS`。ERROR 一律必修（缺板块、板块错序、锚点悬空、时间戳降级、非七类且非「其他」的标签、分类无法复位、涨跌方向反了、行情面板刻度不对称、外部资源引用）；WARN 逐条判断，重点看「S 级为 0」「S+A 占比偏离 15—40%」「满格条形（WARN，不是 ERROR）」「其他分类（`--lax` 产物，需人工重新归类）」。

再做人工复核（机器查不出的内容问题）：

1. 热点前五的排序与正文一致，点击能跳到对应卡片
2. 每条摘要里的数字都能在原文找到，单位与口径一致（同比/环比、人民币/美元）
3. 行情板块的每个数字都出现在条目叙述里，没有为图表单独编数
4. 1440px 与 390px 两个宽度下无横向滚动、无文字溢出；副标题第二行不折行
5. 打印预览下筛选栏与原文链接隐藏，卡片不跨页断裂

### 第 6 步 · 同步到 ima 个人知识库「新闻资讯」

```bash
python "$SKILL_DIR/scripts/sync_to_ima.py" "<上一步的产物>.html" --if-changed
```

把报告同步到 ima 个人知识库，按「条目标题与输出报告文件名完全一致 + 同名只更新内容、不新建笔记」执行：

- **同步标题**：与输出报告文件名**逐字符一致**（含日期与 `.html` 扩展名），例如 `商业财经 日报 20261217.html` → 条目在 ima 里显示为 `商业财经 日报 20261217.html`。`create_media` 的 `file_name` 与 `add_knowledge` 的 `title` 都传这个完整文件名；入库后脚本回读条目，若平台给标题加了时间戳后缀、去掉了扩展名或沿用了旧标题，立即用 `rename_knowledge` 改回完整文件名。需要覆盖时用 `--title` 指定。
- **首次同步**：目标知识库「新闻资讯」中没有该标题 → 直接上传报告 HTML 原文件（`text/html`、`media_type=20`）新建一个条目（`action=created`），ima 会解析并在客户端内提供 HTML 预览。
- **后续同步**：已有同名条目 → 上传新版本 HTML 并带 `duplicate_name_strategy=REPLACE` 原地替换内容（`action=updated`），**绝不再新建笔记/条目**；ima 的重名匹配是标题逐字符相等，所以标题必须保持完全一致。
- **旧标题条目兼容**：升级本规则前同步过的条目若仍是旧标题（去掉 `.html` 的文件名主干，如 `商业财经 日报 20261217`），脚本先 `rename_knowledge` 把它原地改名为完整文件名，再按同名 `REPLACE` 更新内容，仍是同一条目、不新增重复；`IMA_OK` 里会带 `renamed_from`。若新旧标题条目同时存在或旧标题不止一条，脚本报错不写入，需先在 ima 人工清理到一条。
- **同步内容**：直接上传报告 HTML 原文件本体（CSS/JS 内联的单文件），保留交互与图表，不再依赖 `.json` 数据副本生成 Markdown 快照。
- **知识库定位**：默认按名称精确匹配个人知识库 `新闻资讯`（可用 `--kb-name` 改）；找不到会报错并列出搜索到的知识库名称，不会乱写。
- `--if-changed` 只在「内容哈希未变且同名条目仍在」时跳过（`action=unchanged`）；`--dry-run` 只判定 `would_create` / `would_update` 不写入。
- 写入前若发现同名条目已多于 1 条、旧标题条目多于 1 条、或新旧标题条目同时存在，或写入后复核发现同名/旧标题条目残留，脚本直接报错并**不继续制造重复**；需先在 ima 人工清理到只剩一条再同步。
- **凭证**：在 <https://ima.qq.com/agent-interface> 获取 Client ID 与 API Key，设置环境变量 `IMA_OPENAPI_CLIENTID`、`IMA_OPENAPI_APIKEY`，或写入 `~/.config/ima/client_id` 与 `~/.config/ima/api_key`。凭证只发往 `ima.qq.com` 与 `create_media` 返回的腾讯云 COS 上传地址，不写入日志。若本机无 OpenAPI 凭证但 WorkBuddy 的 `ima-mcp` 连接器已连接，也可直接用该连接器完成上传入库（`create_media` → 预签名直传 → `add_knowledge`，`title`/`file_name` 传报告完整文件名（含 `.html`），同名已有条目时带 `DUPLICATE_NAME_STRATEGY_REPLACE`）。
- 成功后把 `IMA_OK` 里的 `action`、`title`、`kb_name`、`media_id` 回报给用户；失败会输出 `IMA_ERR ...` 并以非 0 退出，如实说明，不得谎称已同步。

## 硬性约束

- **不要创建定时任务或自动化**。报告由用户指令触发，脚本只手动执行。
- 文件名、标题、副标题、板块顺序、配色与断点是已确认的版式，除用户明确要求外不要改动；细节见 `references/design.md`。
- 最多 64 条，按热点价值降序；宁缺毋滥，不拿无信息量的行情播报凑数。
- 分类只用七类，四维分数必填；不要为了跑通而加 `--lax`。若确需 `--lax`，产物中的「其他」分类属带 WARN 的交付，严格交付前必须人工重新归类。
- 单文件 HTML，CSS/JS 内联，不引外部 CDN、字体、图片、音视频或 `<object>` 等外部资源（校验会扫描 `url()` 与 `src`/`data` 外链）。
- 简体中文；数字用阿拉伯数字；金额用「亿元 / 万亿港元 / 亿美元」等规范单位。
- 行情板块数字必须与条目内已核实的数据一致，不得为图表单独编数。涨红跌绿，正向右、负向左。
- 同步到 ima 时条目标题与输出报告文件名完全一致（含日期与 `.html` 扩展名）；同名条目只更新内容，绝不新建重复笔记/条目。

## 文件结构

```
business-finance-brief/
├── SKILL.md
├── scripts/
│   ├── build_report.py        # brief.json → 单文件 HTML（含全部样式与交互）
│   ├── check_report.py        # 交付前校验：结构、锚点、分类、配色、刻度
│   ├── sync_to_ima.py         # 上传报告 HTML 原文件到 ima 个人知识库「新闻资讯」：条目标题与报告文件名完全一致，同名只更新内容
│   └── selftest.py            # 改脚本后自测：三模式 + 预设 + 边界
├── references/
│   ├── scoring.md             # 检索矩阵、四维打分锚点、去重与剔除规则
│   ├── data-schema.md         # brief.json 字段契约与完整样例
│   └── design.md              # 版式、配色、断点、图表机制
└── assets/
    └── brief.example.json     # 6 条示例数据，可直接复制改写
```

改过 `build_report.py` 或 `check_report.py` 后，跑一次 `python "scripts/selftest.py"`，应输出 `SELFTEST_OK`。

## 常见问题

| 现象 | 处理 |
|---|---|
| 渲染报「缺少必填字段」 | 补齐 title / summary / value / url，空字符串也算缺失 |
| 渲染报「分类不在七类内」 | 改成七个标签之一；不确定归类规则看 `scoring.md` 第五节 |
| 渲染报「缺少评分字段」 | 四维都要打分；确实要用默认 50 分才加 `--lax`，并看告警 |
| 渲染报「参数冲突」 | `generated_at` 与 `as_of` 不是同一天；改 json，或去掉 `--date` |
| 条目数少于预期 | 标题去重（忽略空格与标点）会合并同题条目，看 `dropped_duplicates` |
| 提示「疑似重复」 | 只是提示，脚本没删；人工确认后删掉信息量少的那条重渲染 |
| 行情条形几乎看不见 | 面板刻度按最大值自适应；极端值会扩张刻度，也可显式给 `scale_cn` / `scale_us` |
| 提示「满格条形」 | 这是 WARN 不是 ERROR；刻度可能小于实际涨跌幅，看 `--dry` 的告警与 `maxis` 两端数值 |
| 近一日与日报窗口重叠 | 近一日是滚动两日（昨日 00:00 至当前，跨两个自然日），与今日 00:00 起的日报重叠；这是既有语义，不要改预设，按需选日报或近一日 |
| check_report 提示「其他」分类 | `--lax` 归类的产物会 PASS 但带 WARN；严格交付需把「其他」重新归入七类后重渲染 |
| 自定义 `window_text` 没生效 | 文本必须包含计算出的窗口起始日与「数据截至」时分秒，否则脚本回退自动文本并告警 |
| 同步报「缺少 ima OpenAPI 凭证」 | 在 <https://ima.qq.com/agent-interface> 获取 Client ID / API Key，设环境变量 `IMA_OPENAPI_CLIENTID`、`IMA_OPENAPI_APIKEY`，或写入 `~/.config/ima/client_id` 与 `~/.config/ima/api_key` |
| 同步报「未找到名为新闻资讯的知识库」 | 确认 ima 个人知识库里已创建「新闻资讯」，或用 `--kb-name` 指定实际名称；可先 `--dry-run` 验证 |
| 同步后出现两条同名条目 | 脚本写入前后都会复核同名数量，超过 1 条直接报错不写入；先在 ima 人工删到只剩一条，再重跑 `--if-changed` |
| ima 里条目名少了 `.html` 或是旧标题 | 脚本入库后会回读并 `rename_knowledge` 改回与报告文件名一致的完整标题；若仍不一致看 stderr 的「标题纠偏失败」，在 ima 手动改名后再重跑 `--if-changed` |
| 同步报「同时存在…与旧标题条目」 | 库里同一份报告有新旧两条，先在 ima 人工删到只剩一条（建议留完整文件名那条），再重跑 |
| 同步后 HTML 条目预览为空白 | ima 解析 HTML 是异步的，`media_state=1 / parse_progress<100` 表示仍在解析；等状态变为 `MEDIA_PARSE_SUCCESS` 后再看，不要重复上传 |
| `--if-changed` 没有跳过 | 本地 `.ima_sync.json` 登记丢失或同名条目 `media_id` 变了；重跑会按同名 REPLACE 更新，不会新建 |
