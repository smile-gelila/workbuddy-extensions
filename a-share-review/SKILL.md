---
name: a-share-review
version: 1.1.0
display_name: A 股复盘
display_name_en: A-Share Review
description: "生成 A 股当日复盘：先取数并交叉核验，再按已确认版式产出单文件自包含的响应式 HTML（结论先行 + 市场概览 / 盘面主线 / 资金面 / 技术面 / 驱动与日历 / 后市研判 / 数据来源与口径 七章），含离线可用的 ECharts 图表与图/表切换、顶部吸顶章节导航和红涨绿跌配色；交付前跑机器校验，并在输出报告后自动同步到资料库：已有同名文件则原地覆盖更新内容、链接不变，无同名才新建。当用户提到 A 股复盘、今日复盘、收盘复盘、盘面复盘、复盘报告，或要求把复盘同步到资料库时使用。"
description_en: "Generate a same-day A-share review: gather and cross-check market data first, then deliver a self-contained responsive single-file HTML report in the approved layout (verdict first, then seven sections: market overview, themes, capital flows, technicals, drivers & calendar, outlook, sources & definitions) with offline ECharts charts, chart/table toggles, a sticky section nav and China's red-up/green-down colors; validate it before delivery, then automatically sync it to the Library: if a same-name file exists, overwrite its content in place (link unchanged); only create a new one when no same-name file exists. Use when the user asks for an A-share review, today's closing recap, market wrap or a review report, or to sync the review to the Library."
agent_created: true
---

# A 股复盘

把「取数 → 核验 → 成稿 → 校验 → 归档」固化成一条可复现的流水线，产出一份与已确认版式一致的 A 股收盘复盘。核心原则：**所有数字必须来自可核验的公开来源并标注口径与时点；判断先行、数据说话，不编造、不预测涨跌方向**。

## 何时使用

- 用户要求「复盘 A 股 / 今日复盘 / 收盘复盘 / 盘面复盘 / 复盘报告」
- 用户要在已有复盘稿上改版式、补数据、加章节，或把复盘同步到资料库
- 每次按本技能产出或修订复盘报告后，**默认自动执行同步资料库**（已有同名文件更新内容、链接不变），不需要用户另行要求
- 典型触发：「复盘A股，今日，输出 HTML 报告」「帮我做今天的 A 股收盘复盘」「把这份复盘同步到资料库，同名更新保持链接」

不适用：盘前简报 / 盘中异动盯盘（没有收盘数据，不要硬套本模板）；个股深度研究；非交易日请用**最近一个已收盘的交易日**并在首屏与页脚写明日期，不要编造"今日"行情。

## 产出物

| 文件 | 说明 |
|---|---|
| `A 股复盘 YYYYMMDD.html` | 交付物：单文件自包含、离线可用的响应式 HTML（文件名用**空格**分段，日期 = 复盘交易日） |
| `.library_sync.json` | `sync_to_library.py` 自动写在 HTML 同目录的同步登记（已在仓库 `.gitignore` 中忽略，不要提交） |

## 工作流

### 第 0 步 · 定日期与交易状态

按**北京时间**取当前时间（系统时间，不靠记忆）：

- 交易日 **15:00 之后** → 复盘当日，`YYYYMMDD` = 今日；
- 交易日 15:00 前、周末或节假日 → 用最近一个已收盘交易日，文件名与首屏日期都用那一天，首屏日期行写「收盘后」；
- 全篇时点口径统一：指数/成交/涨跌停为 T 日收盘，两融为 T-1（最新披露日，须写明"当日数据待披露"），ETF/央行操作注明日期。

### 第 1 步 · 读三份参考

落笔前先读，不要凭印象套模板：

1. `references/data-playbook.md` —— 取数路由、必备数据块与字段、口径红线、三遍一致性核对、常见踩坑；
2. `references/outline.md` —— 首屏 + 结论先行 + 七章的逐块结构、写作规则与交付清单；
3. `references/design.md` —— 色板、组件类名、7 张图表规格、导航与切换交互、响应式断点、改稿禁区。

### 第 2 步 · 取数（先取数，后成稿）

按固定优先级取数，禁止跳级、禁止凭记忆写数：

1. 用户已连接的金融类 MCP（如有）；
2. `WebSearch mode="deep"`，通常两次即可：
   - 第 1 次：当日 A 股收盘复盘（指数、成交额、涨跌家数、涨跌停、板块、资金流向、当日消息）；
   - 第 2 次：近期行情背景（近 1—3 周走势/量能/两融）+ 本周事件日历 + 机构观点。
   - 给 deep 的任务写成**一句话检索意图**（标的/日期 + 大方向），不要拆成字段清单；返回过长时先存文件再分段读。
3. 前两层拿不到才用 `mode="lite"`，并标注媒体名 + 日期、说明非实时。

拿到数据后先过一遍 `data-playbook.md` 的「口径红线」与「三遍一致性核对」：冲突数据标口径、取主流来源；缺失数据直接写「数据源未覆盖，未作估算」（例如北向资金当日净买卖额）。

### 第 3 步 · 复制模板起稿

```bash
SKILL_DIR="<本技能目录>"   # 如 ~/.workbuddy/skills/a-share-review
cp "$SKILL_DIR/assets/template.html" "A 股复盘 YYYYMMDD.html"
```

之后**只改内容、不改骨架**（模板已是定稿版式，内含 2026-12-14 的示例数据）：

1. **首屏与日期**：`<title>`、`· 2026-12-14` 品牌行、`hero-date`、kicker、h1、lede、3 个 tag、4 张指数卡、底部 5 格指标条；
2. **数据数组**（报告脚本内）：`idx`（指数涨跌）、`secUp` / `secDown`（概念涨跌前十）、`flowIn` / `flowOut`（概念资金）、`kDates` / `kOhlc` / `kAmt`（上证日 K + 沪市成交额）、`mDates` / `mBal`（两融余额）；数组改了，**对应的切换表也要同步改**；
3. **正文七章**：按 `outline.md` 逐块重写文案、表格行、列表项与来源行；
4. **来源与页脚**：更新 `reflist` 链接与日期、页脚「数据截至」与生成时间、免责声明保持原文不动。

改稿禁区和组件契约见 `design.md`（id/class 不可改、`minmax(0,1fr)` 不可回退、ECharts 只能内联、涨红跌绿）。

### 第 4 步 · 校验（必须全过）

```bash
# 1) 内联脚本语法自检：抽出最后一段 <script> 存 js 后 node --check
python "$SKILL_DIR/scripts/check_brief.py" "A 股复盘 YYYYMMDD.html"   # 必须 PASS + BRIEF_OK
```

- `check_brief.py` 查：骨架顺序、`id="sec1..7"` 与 `.sec-no`、导航锚点/`data-sec`、7 个图表容器、图/表切换视图、单文件自包含（无外链脚本/样式/图片）、ECharts 已内联、无残留占位符、标签配平、来源标注数量、固定免责声明逐字一致、`--up` 红 / `--down` 绿、文件名 ↔ title ↔ 首屏 ↔ 页脚日期一致、首屏指数卡 ↔ 指数表收盘价与涨跌幅一致。
- ERROR 一律修到零；WARN 逐条判断（模板文件本身因文件名不带日期会有一条 WARN，属正常）。
- 改过校验脚本或模板后跑一次 `python "$SKILL_DIR/scripts/selftest.py"`，须 `SELFTEST_OK`。

再做机器查不出的人工复核：

1. 正文引用的数字与表格/图表一致（成交额：沪市 + 深市 = 两市；涨 + 平 + 跌 = 总数；封板率 = 涨停 ÷（涨停 + 炸板））；
2. 每个 `class="src"` 都有来源 + 时点，约数与精确值没有混写，口径差异已显式说明；
3. 1280px、820px、390px 三个宽度下无横向滚动，表格在自身容器内横向滚动；
4. 顶部导航吸顶、滚动高亮正确，图/表切换正常，回到顶部按钮可用；
5. 结论有观点也有反向声音；不出现「必涨 / 必跌」类绝对表述；
6. 示例日期（2026-12-14）的旧数字没有被带进新一期。

### 第 5 步 · 同步资料库（输出报告后必须执行）

**触发时机：每次生成或修订 `A 股复盘 YYYYMMDD.html` 并通过第 4 步校验后，立即执行本步，无需用户额外要求；不要等用户说「同步到资料库」。**

```bash
python "$SKILL_DIR/scripts/sync_to_library.py" "A 股复盘 YYYYMMDD.html" --if-changed   # 首次或排查时可先加 --dry-run 看判定
```

同步按「先查同名、再决定动作」：

- **无同名** → 上传新文件（`action=created`，落在「我的资料」）；新的一期（文件名日期不同）走这条路；
- **已有同名** → 用 `--node-block-id` 原地覆盖该节点内容，生成新版本、**链接不变**，绝不新建条目（`action=updated`）；同一期修改重出（改稿、补数据、重跑）走这条路；
- 同名判断以资料库实时列表为准（文件名/标题精确匹配），本地 `.library_sync.json` 只是加速缓存；登记丢失或节点失效会自动改按同名匹配；
- `--if-changed` 在「内容未变且同名节点仍在」时跳过（`unchanged`）；
- 同名节点存在但无管理员权限时后端返回 `56161`，脚本报错且**不新建**，避免重复条目；
- 成功后记录 `LIB_OK` 里的 `url`，在交付回复中附「资料库链接：…」；`duplicates > 1` 说明库里原本就有多条同名，需人工清理；
- 同步失败（无权限 `56161`、找不到 `import_html.py`、网络或鉴权错误）时如实告知用户失败原因，说明本地文件已生成，不得为绕过失败而新建重复条目；环境修复后重跑同一条命令即可（同名覆盖、链接不变）；
- 提示找不到 `import_html.py` 时，设环境变量 `WB_LIBRARY_IMPORTER` 指向 `<WorkBuddy 安装目录>/…/skills/library/page/import_html.py`。

> 如需重命名资料库条目（如与本地同步改名），可在节点信息核对后用 `space.workspace.rename-node --node-id <id> --title "<新文件名>"`，链接不变；改完用 `node-info` 复核 `title` 与 `name`。

### 第 6 步 · 交付

对话里给 200—300 字摘要（核心结论 3—5 条 + 文件路径 + 第 5 步得到的**资料库链接**），不要把全文粘进聊天。只要包含具体配置/操作判断，回复末尾与报告内都要有固定免责声明原文。

若同步失败，交付回复中如实说明失败原因与本地文件路径，不得省略或谎称已同步。

## 硬性约束

- **不编造数据**：不虚构点位、涨跌幅、金额、公司、事件、链接；数据缺失写缺口，不估算。
- **口径显式**：沪深两市 vs 沪深京三市成交额、数据宝/Wind/腾讯自选股主力资金、概念板块 vs 申万一级 vs 细分行业、两融 T-1——差异随文标注，不混用、不加总。
- **约数不装精确**：原文「逾 / 超 / 近 N 亿」保留约数措辞，图表标注「约数」仅示量级。
- **红涨绿跌**：`--up` 红、`--down` 绿，图表 `UP`/`DOWN` 同色；不得反用。
- **单文件自包含**：CSS/JS/ECharts 全部内联，不引外部 CDN、字体、图片、脚本；仅来源列表可用 `<a href>` 外链。
- **免责声明固定文案**（逐字一致，不得改写或省略）：

  > **免责声明**：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。过往表现不预示未来收益。

- **不预测涨跌方向**：用「基准情形 / 转强信号 / 转弱信号 + 触发条件 + 应对」的条件式框架；机构观点标注「公开观点、媒体转引、非一手、需核实原文」。
- **输出即同步**：每期复盘通过校验后必须执行第 5 步（`sync_to_library.py --if-changed`）；同名条目只更新内容、不改链接、不新建重复条目；同步得到的资料库链接必须写进交付回复。
- **不创建定时任务或自动化**：报告由用户指令触发。
- **模板即版式契约**：`assets/template.html` 的示例数字（2026-12-14）不得直接交付；不要另起一套版式。

## 文件结构

```
a-share-review/
├── SKILL.md
├── assets/
│   └── template.html          # 定稿版式模板（含 2026-12-14 示例数据、内联 ECharts 5.6.x）
├── references/
│   ├── data-playbook.md       # 取数路由、数据块清单、口径红线、三遍核对、踩坑
│   ├── outline.md             # 首屏 + 结论 + 七章结构与写作规则、交付清单
│   └── design.md              # 色板/组件/图表/交互/响应式契约与改稿禁区
└── scripts/
    ├── check_brief.py         # 交付前机器校验（PASS + BRIEF_OK）
    ├── selftest.py            # 校验脚本自测（SELFTEST_OK，11 个用例）
    └── sync_to_library.py     # 同名检测 + 覆盖式同步（与 ai-industry-trends / business-finance-brief 同源）
```

改过 `check_brief.py` 或模板后，跑 `python "$SKILL_DIR/scripts/selftest.py"` 与 `python "$SKILL_DIR/scripts/check_brief.py" "$SKILL_DIR/assets/template.html"`。

## 常见问题

| 现象 | 处理 |
|---|---|
| check 报「首屏日期与文件名不一致」 | 文件名日期、`<title>`、`.hero-date`、页脚、正文「数据截至」五处统一为复盘交易日 |
| check 报「首屏 X 收盘价/涨跌幅与指数表不一致」 | 改了指数卡忘了改指数表（或反之）；两处收盘价、涨跌额、涨跌幅、涨跌配色要同步 |
| check 报「固定免责声明缺失或被改写」 | 从 `assets/template.html` 的 `.disclaimer` 原样复制，勿改标点与措辞 |
| check 报「导航锚点 #xx 指向不存在的 id」 | `sec1..sec7` / `verdict` / `top` 的 id 被改坏；对照 `design.md` 的 id 清单恢复 |
| check 报「引用了外部资源」 | 不要把 ECharts 换成 CDN、不要加外链图片/字体；来源链接只放在 `<a href>` 里 |
| 窄屏出现整页横向滚动 | 某个含表格的网格轨道被撑宽：确认 `.grid2` 等用 `repeat(n,minmax(0,1fr))`、媒体查询里用 `minmax(0,1fr)`，`.panel` 有 `min-width:0` |
| 两融图最大点标签压住 Y 轴刻度 | 给 `markPoint` 的 max 标签设 `position:'right'`，并给 `grid.top` 留白；竖线标注改用图下 HTML 图例，不用旋转的 markLine label |
| K 线成交额副图刻度挤成一团 | 第二根 yAxis 显式给 `min/max/interval`（如 6000/10000/2000） |
| 图/表切换或滚动高亮在无头浏览器里不生效 | 自动化环境不派发原生 scroll 事件：用 `dispatchEvent(new Event('scroll'))` 验证；代码侧直接监听 scroll 计算，不依赖 requestAnimationFrame 才更新 |
| 交付后忘记同步资料库 | 第 5 步为必做：跑 `sync_to_library.py "A 股复盘 YYYYMMDD.html" --if-changed`，把 `LIB_OK.url` 写进交付回复 |
| 同期报告修订后资料库没更新 | 直接重跑同一条命令：命中同名节点后 `--node-block-id` 原地覆盖（`action=updated`），链接保持不变 |
| 同步报「找不到 import_html.py」 | 设 `WB_LIBRARY_IMPORTER` 指向本机 `…/skills/library/page/import_html.py` |
| 同步后出现两条同名 | 先 `--dry-run` 看 `duplicates`；脚本按同名覆盖不新建，历史重复需在资料库手动清理 |
