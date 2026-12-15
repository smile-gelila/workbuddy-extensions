---
name: ai-industry-trends
version: 2.1.0
display_name: AI 产业动态
display_name_en: AI Industry Trends
description: "生成 AI 产业动态（近一月 / 近 N 日 / 自定义区间）：多源检索统计窗口内的 AI 产业要闻，按事件影响力 40%、行业关注度 25%、时效性 15%、传播热度 20% 四维加权评分，去重排序后保留最多 64 条，输出含赛道分布与关键时点的响应式单文件 HTML，交付前跑结构校验，并可同名覆盖同步到资料库。当用户提到 AI 产业动态、AI 行业动态、AI 简报 时使用。"
description_en: "Generate AI Industry Trends reports (last month / last N days / custom range): multi-source retrieval of AI industry news within the statistical window, four-dimension weighted scoring (event impact 40%, industry attention 25%, timeliness 15%, buzz 20%), deduplication and ranking down to at most 64 items, output as a responsive single-file HTML with sector distribution and key timeline points, structural validation before delivery, and same-name overwrite sync to the library. Use when the user mentions AI Industry Trends or AI news briefs."
agent_created: true
---

# AI 产业动态

把「检索 → 四维评分 → 排序去重 → 渲染 → 校验 → 归档」固化成一条可复现的流水线，产出可离线打开的单文件 HTML。
核心原则：**每个数字都要能在原文找到，不编造参数、金额、基准分与链接。**

## 何时使用

- 用户要求「AI 产业动态 / AI 简报」
- 用户给定起止日期，或说「最近 15 天」「最近 30 天 / 近一月」「这个月」的 AI 行业动态
- 延续已有的 AI 产业动态体系，在其上改条目、补时点、更新数据
- 需要把成稿覆盖同步到资料库，保持同名条目只有一个

## 参数

| 指令 | 窗口 | 文件名标签 | 检索 freshness |
|---|---|---|---|
| 近一月 / 30 天（缺省） | 今日往前 29 天 00:00 → 当前时刻 | 近一月 | `d30` |
| 近半月 / 15 天 | 今日往前 14 天 00:00 → 当前时刻 | 近半月 | `d15` |
| 近 7 日 / 一周 | 往前 6 天 00:00 → 现在 | 近7日 | `d7` |
| 自定义区间 | 用户给的 `--start` → `--end` | 见下方跨度规则 | 按跨度 |

跨度规则（自定义区间的文件名标签，近似分桶，仅作展示；具名预设仍以上表为准）：窗口跨度 ≤1 天记「日报」，≤9 天记「近N日」，≤20 天记「近半月」，≤45 天记「近一月」，更长则记「近N日」。标签不改变实际统计窗口，窗口仍以 `--start` / `--end` 为准。

文件名取**统计窗口截止日**：`AI 产业动态 20261214.html`，各段用空格分隔，不用下划线。
窗口终点就是「数据截至」，不要写成当天 23:59（除非真的在那个时刻之后运行）。

## 工作流

### 第 1 步 · 确定窗口

从系统时间取当天日期，不靠记忆推断。用户没说默认近一月（30 天）。按「参数」表算出窗口起点、终点与文件名。

想让脚本帮忙核对时，直接拿示例数据跑 `--dry`（此时 `ai_brief.json` 还没建，不要引用它）：

```bash
python scripts/build_ai_brief.py --data assets/ai_brief.example.json \
  --days 30 --date 2026-12-14 --dry    # 把日期换成当天
```

`--date` 传窗口终点当天，用来覆盖示例里写死的 `as_of`，且必须与窗口终点同一天。`--dry` 只打印不落盘。先看输出标题里的日期和 `window` 是否正确，再进入检索。自定义区间把 `--days` 换成 `--start / --end`，`--date` 填 `--end` 当天。

### 第 2 步 · 检索素材

按 `references/scoring.md` 的 14 组检索矩阵跑 10—14 组 WebSearch，**中英文都要跑**，`freshness` 与窗口匹配。
检索方向覆盖：前沿模型、产品与智能体、办公与创作、算力芯片、基础设施与电力、资本、监管与诉讼、开源、具身智能、研究、中国大厂、美国大厂、安全事件、硬件入口。成稿时每条只能归入七个分类标签之一（模型前沿 / 产品应用 / 算力芯片 / 资本并购 / 政策监管 / 开源生态 / 研究突破）；七个标签是归类口径，与检索方向并非一一对应。

目标：收集 **70—80 条候选**，让脚本截断到 64 条。只收集 64 条会因为去重和砍掉低分项而不足。

对聚合类日报（每天的 AI 日报页）可以用 WebFetch 批量提取标题、关键数字与来源，但**每条都要能追到可打开的原文**；只有聚合页、找不到原文的条目，用聚合页链接并在 `source` 注明。

### 第 3 步 · 组稿与评分

复制 `assets/ai_brief.example.json` 改写。字段契约见 `references/data-schema.md`，四条评分必填，缺一条脚本就报错。

写法要求：

- `title`：谁 + 做了什么 + 关键数字，不超过 45 字
- `summary`：2—4 句，必须含具体数字（参数、金额、比例、基准分、日期），是事实不是评论
- `value`：1—2 句，回答「为什么重要、怎么传导」，可点出受益/受损链条
- `time`：`12月10日 03:00`，只有日期就写 `12月10日`
- `source`：官方机构优先，多家用 ` / ` 分隔
- `url`：真实可打开，禁止占位符、首页、搜索页；这三类链接在第 4 步渲染时就会被 build 直接拒绝并报错
- `category`：只能是七类之一（模型前沿 / 产品应用 / 算力芯片 / 资本并购 / 政策监管 / 开源生态 / 研究突破）

### 第 4 步 · 渲染

```bash
SKILL_DIR="<本技能目录>"   # 如 ~/.workbuddy/skills/ai-industry-trends
python "$SKILL_DIR/scripts/build_ai_brief.py" --data ./ai_brief.json --days 30 --out-dir .
```

| 参数 | 作用 |
|---|---|
| `--days N` | 滚动窗口天数，缺省 30；给了 `--start` 时忽略 |
| `--start / --end` | 自定义区间；可传 `YYYY-MM-DD` 或 `YYYY-MM-DD HH:MM`，`--end` 缺省当前时刻 |
| `--date YYYY-MM-DD` | 覆盖 json 的 `as_of`、固定统计基准日便于复现；须与窗口终点同一天，否则报错 |
| `--out-dir` | 输出目录，缺省当前目录 |
| `--dry` | 只打印文件名、窗口、分级分布与告警，不写文件 |
| `--no-emit-data` | 不写同名 `.json` 数据副本（默认会写） |

脚本末尾输出 `REPORT_OK {json}`，含 `file`（产物路径）、`total`、`tiers`、`sa_ratio`、`categories`、`sources`、`dropped_duplicates`。
默认还会在产物旁写一份同名 `.json` 副本，其中 `as_of` 归一化为窗口终点当天、`generated_at` 归一化为窗口终点时刻；`--no-emit-data` 可关闭。
若 `as_of` 与窗口终点不同天，脚本会直接报错——改 json 的 `as_of` 或传匹配的 `--date`，不要绕过。

### 第 5 步 · 校验

```bash
python "$SKILL_DIR/scripts/check_ai_brief.py" "<产物>.html"
```

必须 `CHECK_OK`。ERROR 一律必修，覆盖：缺 DOCTYPE / 内联样式、标题不含「AI 产业动态」、引用外链 CSS/JS/图片、卡片数为 0 或超过 64、锚点重复或编号不连续、分级标记或标题/时间/来源/摘要/热点价值/原文链接数量与卡片数不符、非七类 `data-cat`、空字段、原文链接非绝对地址或为占位/搜索页、缺「数据截至」。占位域名、搜索页、首页这三类链接在第 4 步渲染时就会被 build 拒绝，不要指望靠校验兜底。WARN 逐条判断，重点看「S 级为 0」「S 级超过 10 条」「S+A 占比偏离 12%—45%」。

再做人工复核：

1. 热点前五排序与正文一致，点击能跳到对应卡片
2. 每条摘要的数字都能在原文找到，口径一致（总参/激活参、投前/投后、同比/环比）
3. 1440px 与 390px 两个宽度下无横向滚动、无文字溢出
4. 打印预览下筛选栏与原文链接隐藏，卡片不跨页断裂

### 第 6 步 · 同步资料库

```bash
python "$SKILL_DIR/scripts/sync_to_library.py" "<产物>.html" --if-changed
```

先按「本地登记 → 资料库根目录同名 → 全库搜索」找目标节点：找到就用 `--node-block-id` 原地覆盖（`action=updated`，链接不变，**绝不再新建**），找不到才上传新文件（`action=created`）。`LIB_OK.matched_by` 标明命中来源（`state` / `library` / `search` / `new`）。

| 参数 | 作用 |
|---|---|
| `--if-changed` | 内容与库内版本一致且节点仍在时返回 `unchanged`，跳过写入（推荐） |
| `--dry-run` | 只打印判定（`would_create` / `would_update`），不写入 |
| `--space-id <id>` | 指定目标空间，缺省「我的资料」 |
| `--state-dir <dir>` | 指定 `.library_sync.json` 所在目录，缺省产物所在目录 |

成功后把 `LIB_OK.url` 回报给用户；`duplicates > 1` 说明库内原本就有多条同名，需要人工清理。

如果报 `LIB_ERR 未找到资料库导入脚本`，本机插件路径不在自动探测范围，先定位再设环境变量：

```bash
find ~/.workbuddy/plugins -name import_html.py
export WB_LIBRARY_IMPORTER="<上一步找到的 import_html.py 完整路径>"
```

Windows PowerShell 下用 `Get-ChildItem -Recurse -Filter import_html.py "$HOME\.workbuddy\plugins"` 定位，再用 `$env:WB_LIBRARY_IMPORTER = "<完整路径>"` 设置。

## 硬性约束

- **不要创建定时任务或自动化**。报告由用户指令触发。
- 最多 64 条，宁缺毋滥；不拿无信息量的行情播报、榜单、评测汇总凑数。
- 分类只用七类，四条评分必填；不要为了跑通而放宽校验。
- 单文件 HTML，CSS/JS 内联，不引外部 CDN、字体、图片。
- 简体中文；数字用阿拉伯数字；金额用「亿美元 / 亿元 / 万亿」等规范单位。
- 同一事件只出现一次；同一公司的模型、产品、盘面反应合并叙述。
- 不要改动版式（标题、板块顺序、配色、断点），除非用户明确要求。

## 文件结构

```
ai-industry-trends/
├── SKILL.md
├── scripts/
│   ├── build_ai_brief.py   # ai_brief.json → 单文件 HTML
│   ├── check_ai_brief.py   # 交付前结构校验
│   └── sync_to_library.py  # 同名覆盖同步（无同名才新建）
├── references/
│   ├── scoring.md         # 检索矩阵、四维锚点、去重与七分类
│   └── data-schema.md     # JSON 字段契约与完整样例
└── assets/
    └── ai_brief.example.json
```

## 常见问题

| 现象 | 处理 |
|---|---|
| 第 1 步 `--dry` 报「as_of 与窗口终点不一致」 | 示例数据的 `as_of` 写死为 `2026-12-14`；用 `--date` 传窗口终点当天覆盖，不要把示例直接当正式数据 |
| 渲染报「缺少 title/summary/value/url」 | 补齐字段，空字符串也算缺失 |
| 渲染报「分类不在七类内」 | 改成七个标签之一，归类看 `scoring.md` 第五节 |
| 渲染报「缺少评分」 | 四维都要打分，不要留空 |
| 渲染报「as_of 与窗口终点不一致」 | 改 json 的 `as_of` 或传匹配的 `--date`；去掉 `--date` 时以 json 为准 |
| 渲染报「缺少 as_of」 | json 顶层补 `as_of`（`YYYY-MM-DD`，与窗口终点同一天），或渲染时传 `--date`；不再有静默默认值 |
| 条目数少于预期 | 标题去重会合并同题条目，看 `dropped_duplicates`；候选要收到 70 条以上 |
| 文件名日期不是运行当天 | 文件名取窗口**截止日**，这是设计而非 bug |
| 校验报锚点不连续或链接数量不符 | 不要手改产物 HTML，回到 json 修正后重新渲染 |
| 同步后出现两条同名 | 先 `--dry-run` 看 `duplicates`；确认后保留最新一条，人工清理旧的 |
| 资料库改名后旧链接失效 | `rename-node` 会更换节点标识，旧链接打不开。**需要保链接就不要改资料库节点名**，只改本地文件名；改完记得把 `.library_sync.json` 的键改成新文件名 |
| 同步报 56161 | 同名节点存在但当前账号无该空间管理员权限，脚本不会退化成新建；换有权限的账号或空间 |
