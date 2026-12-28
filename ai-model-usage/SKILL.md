---
name: ai-model-usage
version: 1.0.0
display_name: AI 模型用量
display_name_en: AI Model Usage
description: "查询主要 AI 平台的账户用量与余额，输出与网页一致的数字：WorkBuddy 积分（可用积分 / 总积分，套餐基础 / 套餐赠送 / 购买 / 平台奖励拆分，当前套餐与到期时间）、DeepSeek 充值余额、赠送余额、累计消费金额与今日（或近 7 天 / 近 30 天）消费金额、API 请求次数、Tokens、Kimi 可用余额（充值余额 + 赠送余额）、今日消费金额、累计消费金额与近 7 天 / 近 30 天等周期消费金额、MiniMax 订阅配额（5h 限额、周限额的总额度与已用百分比及重置倒计时，视频赠送）、积分余额与构成（充值积分等）与当日语言模型 Token、缓存命中率。用 playwright-core 驱动本机 Edge/Chrome 复用各平台网页登录态，在页面上下文调用网页同款接口取数。支持查全部或指定平台、指定统计周期、--json 输出、登录状态检查（status）与登录态管理（login 扫码 / 验证码登录、logout 清除）。当用户询问 AI 模型用量、AI 平台余额与用量、API 余额、账户还剩多少钱或多少积分、WorkBuddy 积分还剩多少、DeepSeek 余额、Kimi 余额 / Kimi 消费 / Kimi 用量、MiniMax 额度 / 配额、模型调用花了多少、缓存命中率，或要求查今日 / 近 7 天 / 近 30 天的模型用量、余额不足提醒、检查登录状态、重新登录 AI 平台时使用。"
description_en: "Query account usage and balances for major AI platforms with numbers matching each web console: WorkBuddy credits (available / total credits, breakdown into plan base / plan bonus / top-up / platform reward, current plan and expiry), DeepSeek topped-up balance, granted balance, total cost and today's (or last 7 / 30 days) cost, API requests and tokens, Kimi available balance (topped-up + granted), today's cost, total cost and period cost (last 7 / last 30 days etc.), MiniMax plan quotas (5-hour and weekly limits as used percentage with reset countdown, bonus video quota), credit balance and its buckets, and daily LLM tokens and cache hit rate. Drives the locally installed Edge/Chrome via playwright-core to reuse each platform's web login state and calls the same web APIs from inside the page. Supports querying all or selected platforms, a period option, --json output, login status check and login-state management (login via QR / SMS, logout). Use when the user asks about AI model usage, AI platform balances and usage, API balance, how much credit or money is left, WorkBuddy credits remaining, DeepSeek balance, Kimi balance / spend / usage, MiniMax quota / limits, model spend, cache hit rate, today's / last 7 days / last 30 days usage, low-balance alerts, checking login status or signing in again."
examples_zh:
  - "查一下我的 AI 模型用量"
  - "我 WorkBuddy 的积分还剩多少？"
  - "DeepSeek 还有多少钱，今天用了多少？"
  - "看看 MiniMax 的 5h 限额和周限额用了百分之多少，积分还剩多少"
  - "DeepSeek 近 7 天的用量和消费金额，用 JSON 给我"
  - "重新登录一下 DeepSeek"
  - "看看这几个平台的登录状态"
examples_en:
  - "Check my AI model usage"
  - "How many WorkBuddy credits do I have left?"
  - "How much is left on DeepSeek and how much did I use today?"
  - "Show MiniMax 5-hour and weekly quota usage and remaining credits"
  - "Give me DeepSeek usage and cost for the last 7 days as JSON"
  - "Log me in to DeepSeek again"
  - "Check the login status of the AI platforms"
agent_created: true
---

# AI 模型用量

> **路径约定**：下文 `$SKILL_DIR` 指本 skill 所在目录（即包含本 `SKILL.md` 的 `ai-model-usage` 文件夹），命令在技能目录内执行。直接运行脚本不需要额外安装：
>
> ```bash
> node "$SKILL_DIR/scripts/ai-model-usage.js" [命令] [平台...] [选项]
> ```
>
> 若在技能目录执行过 `npm link`，也可把 `node "$SKILL_DIR/scripts/ai-model-usage.js"` 简写为 `ai-model-usage`。下文示例统一写 `node scripts/ai-model-usage.js ...`（当前目录 = 技能目录），在别的目录执行时把 `scripts/` 换成 `$SKILL_DIR/scripts/`。

## 用途

一条命令查清四个主要 AI 平台的账户用量与余额，数字与各平台网页控制台一致：

| 平台 | 查询页面 | 一句话说明 |
| --- | --- | --- |
| WorkBuddy（别名 `wb`） | `https://www.workbuddy.cn/profile/plans-usage` | 积分余额：可用积分 / 总积分，按套餐基础、套餐赠送、购买积分、平台奖励积分拆分，附当前套餐与到期时间 |
| DeepSeek（别名 `ds`） | `https://platform.deepseek.com/usage` | 钱包：充值余额、赠送余额（> 0 时）、累计消费金额；周期用量：消费金额、API 请求次数、Tokens |
| Kimi（别名 `km` / `moonshot`） | `https://platform.kimi.com/console/account` | 余额：可用余额（充值余额 + 赠送余额）、充值余额、赠送余额（> 0 时）、今日消费金额、累计消费金额；非今日周期另给出该周期消费金额（按页面「消费分析」的按天消费明细汇总） |
| MiniMax（别名 `mm`） | `https://platform.minimax.cn/console/usage` | 订阅配额（5h 限额 / 周限额的 `总额度 100% · 已用 X%` 与重置倒计时、视频赠送）、积分余额及构成（充值积分等）、当日语言模型 Token 与缓存命中率、当前订阅 |

平台内部实现（接口、字段映射、口径）见 [references/providers.md](references/providers.md)；命令行全部选项、JSON 结构、退出码与排障见 [references/cli-reference.md](references/cli-reference.md)。

## 何时使用

- 用户说「查一下 AI 模型用量 / 模型余额 / 平台余额 / 账户还剩多少钱 / 还剩多少积分」
- 点名某个平台：WorkBuddy 积分、DeepSeek 余额、Kimi 余额 / 消费金额、MiniMax 额度 / 配额 / 积分
- 问用量与花费：今天 / 近 7 天 / 近 30 天用了多少 Token、调了多少次、花了多少钱、缓存命中率多少
- 要检查登录状态（`status`）、重新登录（`login <平台>`）或退出登录（`logout <平台|all>`）
- 典型触发：「查一下我的 AI 模型用量」「WorkBuddy 积分还剩多少」「DeepSeek 今天用了多少钱」「Kimi 余额还剩多少、今天花了多少」「MiniMax 5h 限额用了多少」「把 DeepSeek 近 7 天用量给我 JSON」

不适用：充值 / 购买 / 续费 / 改套餐；导出账单或发票；**添加或修改 API Key**；查看明细表（按 Key / 按模型 / 按小时的逐条记录）。这些都会产生账户变更或超出本技能范围，不要尝试。

## 硬性约束

- **只读，不碰账户**：只做查询、登录态检查与登录 / 登出，不发起任何充值、下单、续费、改套餐、修改 Key、删除 Key、打赏、领券等写操作；接口列表里没有这类调用。
- **数字不编造、不改写口径**：一律以脚本输出为准，不自行换算、不把元写成「块钱」、不把百分比说成绝对值。把结果转述给用户时保留原单位与精度（金额两位小数、Token 用 `K/M/B` 紧凑写法、百分比保留页面位数）。
- **登录只在桌面环境做**：`login` 会打开一个可见的浏览器窗口让用户自己完成扫码 / 验证码 / 密码登录。**不代填账号、验证码、密码**，不读取或索取用户的 Cookie / Token / 密码，不尝试绕过登录。终端是非交互环境或无图形界面时，明确告诉用户在桌面上执行 login 命令，或让用户自己先登录再回来查询。
- **登录态只在本机**：保存在 `~/.ai-model-usage/browser-profile` 的浏览器配置目录，不上传、不写入技能目录、不提交到仓库。不要打印、粘贴或落盘 Cookie / localStorage 原始值。
- **不静默安装大件**：唯一依赖 `playwright-core` 缺失时，脚本会自动装到 `~/.ai-model-usage/deps`（约 14 MB，不下载浏览器内核），这是预期行为；不额外执行 `npx playwright install chromium` 之类的浏览器下载，除非用户明确要求。
- **不并发乱跑**：避免同时跑多个登录窗口或查询（浏览器配置目录同一时刻只能被一个进程使用）；如遇占用提示，等另一个进程结束，不要反复重试刷屏。
- **登录窗口是独立 Edge 实例**：登录态保存在独立配置目录（不读写用户日常 Edge 的配置），而 Chromium 同一配置目录只能由一个进程使用，因此无法接管已运行的日常 Edge，`login` 会以独立的 Edge 实例打开；需要登录多个平台时用一条 `login all`（或 `login wb ds km mm`）在同一个窗口里依次完成，不要逐个平台重复启动。
- **不创建定时任务或自动化**：用量与余额查询由用户指令触发；用户要「每天提醒」时只给出命令建议，不擅自注册计划任务。

## 快速开始

```bash
# 1) 首次使用前，每个平台登录一次（会打开浏览器窗口，用户自己完成登录；成功即自动保存并打印一次结果）
node scripts/ai-model-usage.js login workbuddy
node scripts/ai-model-usage.js login deepseek
node scripts/ai-model-usage.js login kimi
node scripts/ai-model-usage.js login minimax
# 也可以只开一个窗口、依次登录多个平台（或全部）：登录完一个自动关掉该标签页，再切到下一个平台（窗口里始终保留一个空白保活标签）
node scripts/ai-model-usage.js login all
node scripts/ai-model-usage.js login wb ds kimi

# 2) 查询（默认命令 usage 可省略；不写平台 = 全部四个）
node scripts/ai-model-usage.js                       # 查全部平台（WorkBuddy → DeepSeek → Kimi → MiniMax）
node scripts/ai-model-usage.js workbuddy             # 只查 WorkBuddy（也可写 wb）
node scripts/ai-model-usage.js deepseek --period 7d  # DeepSeek 近 7 天用量
node scripts/ai-model-usage.js kimi --period 7d      # Kimi 近 7 天消费金额（也可写 km / moonshot）
node scripts/ai-model-usage.js wb mm --json          # 指定平台 + JSON
```

## 标准流程

### 第 1 步 · 确认范围

- **平台**：用户点名的平台（`workbuddy` / `deepseek` / `kimi` / `minimax`，别名 `wb` / `ds` / `km`（或 `moonshot`）/ `mm`）；没说就查全部（按 WorkBuddy → DeepSeek → Kimi → MiniMax 顺序）。
- **周期**（`--period`）：缺省 `today`；用户说「近 7 天 / 一周」用 `7d`，「近 30 天 / 近一月」用 `30d`；DeepSeek 与 Kimi 另支持 `yesterday` / `thisMonth` / `lastMonth`。周期只影响 DeepSeek、Kimi 与 MiniMax 的用量数据；WorkBuddy 只展示当前套餐周期，不管传什么周期都相同。
- **格式**：默认终端文本（带对齐的彩色输出）；用户要 JSON、要喂给脚本、要程序处理时加 `--json`。

### 第 2 步 · 执行查询

```bash
node scripts/ai-model-usage.js [平台...] [--period today|7d|30d] [--json] [--no-color] [-t 秒]
```

- 第 1 步的结果直接决定参数；不要为了「保险」反复重跑同一命令。
- 首次在该机器运行会在后台自动准备 `playwright-core`，可能多花十几秒；之后每次查询约 5—15 秒（一次启动浏览器、四个平台各开一个标签页、用完即关；窗口里始终留一个空白保活标签，避免关掉最后一个标签页导致浏览器进程退出、中断后续平台查询 / 登录）。
- 输出示例（文本）：

```
WorkBuddy  积分  更新于 2026-12-19 19:30:00
  当前套餐 标准版 · 到期 2027-01-15 10:00

  可用积分
  8,989.9 / 11,681

  套餐基础积分    套餐赠送积分    购买积分    平台奖励积分
  3,785.24        5,000           0           204.66

DeepSeek  余额  更新于 2026-12-19 19:30:00

  充值余额
  ¥51.40 CNY
  累计消费金额
  ¥78.59 CNY

── 今日用量 ──
  消费金额     API 请求次数    Tokens
  ¥0.00 CNY    0 次            0

Kimi  余额  更新于 2026-12-29 02:41:22

  可用余额
  ¥65.00 CNY
  充值余额
  ¥50.00 CNY
  赠送余额
  ¥15.00 CNY
  今日消费金额
  ¥0.00 CNY
  累计消费金额
  ¥0.00 CNY

MiniMax  可用额度  更新于 2026-12-19 19:30:00
  当前订阅 M Plan Pro

  订阅配额
  5h 限额    总额度 100% · 已用 0%  4 小时 58 分钟后重置
  周限额     总额度 100% · 已用 47%  4 天 23 小时后重置

  积分余额
  2,650 积分   充值积分 2,650

── 当日用量 ──
  语言模型         缓存命中率
  139.05M Token    98.9%
```

Kimi 的「今日消费金额」来自账户总览（排在「累计消费金额」之前），默认 `today` 不再重复展示用量区块；传 `--period 7d` / `30d` / `yesterday` / `thisMonth` / `lastMonth` 时会在下方追加 `── 近 7 天用量 ──` 之类的周期消费金额。

### 第 3 步 · 读结果并回复用户

- 把每个平台的关键数字用自己的话复述清楚（平台名 + 指标 + 数值 + 单位），不要只贴原始输出；用户问的是「还剩多少」就先答余额，再答用量。
- 命令输出里已经是「部分平台失败 / 未登录」时，如实说明哪些平台没拿到数据、原因是什么，不要把别的平台的结果当成全部。
- 退出码含义：`0` 全部成功；`1` 全部失败；`2` 部分成功；`3` 浏览器启动失败；`64` 参数错误。非 0 时也要把已经成功的结果讲给用户。

### 第 4 步 · 按失败类型处理

**情况 A：提示未登录 / 登录状态已过期（`LOGIN_REQUIRED`，退出码 1 或 2）**

- 告诉用户哪个平台需要登录，并给出对应命令 `node scripts/ai-model-usage.js login <平台>`（若已 `npm link` 则可简写为 `ai-model-usage login <平台>`）。
- `login` 需要在有桌面的环境执行（会弹出浏览器窗口）；在当前终端无法弹窗或用户不方便时，说明原因并给出命令让用户自己在桌面终端执行，完成后可再次查询。
- 用户说「帮我登录」且当前能打开浏览器时，执行 `node scripts/ai-model-usage.js login <平台> --login-timeout 600`，等待用户在弹出的窗口里自己完成登录；检测到登录成功脚本会自动打印一次结果。用户关闭窗口则中止，**不要重试超过一次**。
- 登录后如果页面上有验证码 / 二次验证 / 风控提示，属于平台侧要求，转为请用户自行在浏览器里完成。

**情况 B：查询超时（`PROVIDER_ERROR`，消息含「等待页面数据超时」）**

- 网络慢或页面加载被拦：加 `-t 90` 重试一次；仍失败则告知用户该平台网页本身可能打开缓慢，建议稍后再试或先用 `status` 确认登录态。
- 不要因为超时就断定用户未登录；只有输出明确说未登录时才按情况 A 处理。

**情况 C：浏览器启动失败（退出码 3）**

- 「未找到可用的 Chrome / Edge / Chromium 浏览器」：让用户安装 Edge 或 Chrome，或用 `--browser "<浏览器可执行文件路径>"` 指定，或设置环境变量 `AI_MODEL_USAGE_BROWSER`。
- 「缺少依赖 playwright-core，且自动安装失败」：让用户执行 `npm install --prefix "<数据目录>/deps" playwright-core`（数据目录默认 `~/.ai-model-usage`，可用 `AI_MODEL_USAGE_HOME` 更改），或把已有的 `playwright-core` 目录通过 `AI_MODEL_USAGE_DEPS` 环境变量指出。
- 「浏览器配置目录正被另一个 ai-model-usage 进程占用」：等前一个查询或登录窗口结束后重试。

**情况 D：MiniMax 提示「部分数据获取失败」**

- 这是成功结果：照常展示拿到的配额 / 积分 / 用量，并补一句哪些项没取到（例如「积分余额接口返回权限不足」）。
- 三项都没有数据时才会变成失败，按 A / B 处理。

**情况 E：用户想退出 / 换账号 / 隐私清理**

```bash
node scripts/ai-model-usage.js logout workbuddy     # 清除单个平台登录态
node scripts/ai-model-usage.js logout all           # 清除全部
node scripts/ai-model-usage.js status               # 实时查看各平台登录状态
```

## 资源

```
ai-model-usage/
├── SKILL.md
├── package.json
├── references/
│   ├── cli-reference.md        # 完整命令 / 选项 / JSON 结构 / 退出码 / 环境变量 / 排障与目录结构
│   └── providers.md            # 四平台指标口径、接口、字段映射、周期计算、已知边界
├── scripts/
│   ├── ai-model-usage.js       # 命令行入口（usage / login / logout / status）
│   ├── args.js                 # 参数解析、平台别名、帮助文本
│   └── lib/
│       ├── config.js           # 数据目录、默认值
│       ├── deps.js             # playwright-core 定位与自动安装
│       ├── browser.js          # 查找并启动 Edge/Chrome（持久化配置目录、占用回退临时目录）
│       ├── probe.js            # 页面状态轮询（登录页 / 加载中 / 已登录）
│       ├── runner.js           # 平台注册表、查询 / 登录 / 登出流程
│       ├── display.js          # 终端输出渲染
│       ├── util.js             # 数字、金额、时长、宽度对齐
│       ├── errors.js           # 错误类型
│       └── providers/          # workbuddy.js / deepseek.js / kimi.js / minimax.js：接口、口径与探测
└── tests/
    ├── logic.test.js           # 参数解析、轮询状态机
    └── providers.test.js       # 四平台口径换算、格式化、渲染
```

- 改过 `scripts/` 后跑 `node --test tests/*.test.js`（只用 Node.js 内置 `node:test`，不需要 `node_modules`），应全部通过。
- 数据目录（默认 `~/.ai-model-usage`）：`browser-profile/` 存各平台登录态；`deps/` 是自动安装的 `playwright-core`。两者都不在技能目录里，不会被提交。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 提示「未登录或登录状态已过期」 | `node scripts/ai-model-usage.js login <平台>` 重新登录；登录窗口需要桌面环境 |
| `login` 窗口里已登录但终端没反应 | 确认登录后页面已进入平台（WorkBuddy 个人中心 / DeepSeek 用量页 / Kimi 控制台 / MiniMax 控制台）；`login` 以用量接口可用为准，最多等 `--login-timeout` 秒（默认 300） |
| Kimi 刚登录成功仍提示未登录 / 偶尔超时 | Kimi 用 localStorage `token` 作为 Bearer 令牌、`rtoken` 自动续期，页面打开后会自行刷新令牌；探针对 401 有约 6 秒宽限等待续期。确认页面已到 `https://platform.kimi.com/console/account`；仍失败则重新 `node scripts/ai-model-usage.js login kimi` |
| 并发查询时拿不到刚登录的登录态 | 浏览器配置目录被另一个进程占用时，后启动的进程会退回临时目录做只读查询（不带登录态）；等前一个进程结束再查 |
| 为什么登录窗口总是新开一个 Edge 实例 | 登录态存放在独立配置目录，Chromium 同一配置目录只能单进程使用，自动化也无法接管已在运行的日常 Edge；多平台请用 `login all` 在一个窗口内依次登录 |
| `login all` 已在网页里登录成功却一直停在某个平台 | 多数是该平台探针判为未登录：DeepSeek 需从 `localStorage.userToken`（JSON 包装取 `.value`）读令牌并加 `Authorization: Bearer`，否则接口返回 40002/40003 被当未登录。更新技能后重新 `login` 或直接 `status` 验证 |
| 登录页二维码显示不全 / 只剩一条 | 旧版有头窗口在高 DPI（如 200% 缩放）下强制 1x 视口模拟，导致跨域扫码 iframe 按 2 倍尺寸布局被裁切；现改为有头模式 `viewport: null`（使用真实窗口尺寸与系统 DPI）。更新技能后重新运行 `login` 即可 |
| 首次运行等很久 | 首次会把 `playwright-core` 装到 `<数据目录>/deps`（约 14 MB），之后复用；离线环境见 `references/cli-reference.md` |
| 找不到浏览器 | 安装 Edge 或 Chrome，或用 `--browser` / `AI_MODEL_USAGE_BROWSER` 指定路径 |
| 查询超时 | 加 `-t 90` 重试一次；先 `login` 一次再查更稳；不要因超时判定未登录 |
| 用户问「哪个平台最划算 / 该充值吗」等建议 | 只转述用量与余额数字；消费决策与充值操作不在本技能范围内 |
| 想让 AI 每天自动提醒用量 / 余额 | 给出命令建议由用户自行配置；本技能不创建定时任务或自动化 |
