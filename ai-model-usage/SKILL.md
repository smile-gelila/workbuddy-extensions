---
name: ai-model-usage
version: 1.1.0
display_name: AI 模型用量
display_name_en: AI Model Usage
description: "查询 WorkBuddy、DeepSeek、Kimi、MiniMax 四个 AI 平台的账户余额与用量，数值与网页控制台一致：WorkBuddy 积分余额与套餐拆分、DeepSeek 余额与消费/请求次数/Tokens、Kimi 可用余额与今日/累计/周期消费、MiniMax 订阅配额（5h/周限额）与积分构成、Token 及缓存命中率。通过 playwright-core 驱动本机 Edge/Chrome 复用网页登录态取数，支持指定平台与统计周期、--json 输出、登录状态检查（status）和登录/登出管理（login/logout），全程只读、不改动账户。当用户询问 AI 模型用量、平台余额或剩余积分、WorkBuddy 积分、DeepSeek 或 Kimi 余额与消费、MiniMax 额度/配额、模型调用花费、缓存命中率、今日/近 7 天/近 30 天用量、余额不足检查、登录状态查询或重新登录这些平台时使用。"
description_en: "Queries account balances and usage for WorkBuddy, DeepSeek, Kimi, and MiniMax with figures matching each web console: WorkBuddy credit balance and plan breakdown, DeepSeek balance plus cost/requests/tokens, Kimi available balance and daily/total/period spend, and MiniMax plan quotas (5-hour and weekly limits), credit buckets, token usage, and cache hit rate. Drives local Edge/Chrome via playwright-core to reuse web login sessions in a strictly read-only flow. Supports filtering by platform and period, --json output, login status checks (status), and login/logout management. Use when the user asks about AI model usage, platform balances or remaining credits, WorkBuddy credits, DeepSeek or Kimi balance/spend, MiniMax quotas, model spend, cache hit rate, usage for today or the last 7 / 30 days, low-balance checks, or checking and re-establishing logins on these platforms."
examples_zh:
  - "帮我查一下所有 AI 平台还剩多少余额和积分"
  - "WorkBuddy 的积分还剩多少？按不同类型给我拆一下"
  - "Kimi 可用余额还有多少，近 7 天消费了多少钱"
  - "MiniMax 的 5 小时和周限额各用了百分之多少？积分还剩多少"
  - "把 DeepSeek 近 7 天的消费金额和 Tokens 用量用 JSON 给我"
  - "DeepSeek 提示登录过期了，帮我重新登录一下"
examples_en:
  - "Check how much balance and credits I have left across all AI platforms"
  - "How many WorkBuddy credits do I have left? Break it down by credit type"
  - "What's my Kimi available balance and how much did I spend over the last 7 days?"
  - "What percentage of my MiniMax 5-hour and weekly quotas have I used, and how many credits are left?"
  - "Give me DeepSeek's cost and token usage for the last 7 days in JSON format"
  - "DeepSeek says my login has expired — help me sign in again"
agent_created: true
---

# AI 模型用量

> **调用约定**：`$SKILL_DIR` 指本技能所在目录（包含本 `SKILL.md` 的 `ai-model-usage` 文件夹）。执行时将 `$SKILL_DIR` 替换为实际路径或预先设为 shell 变量：
>
> ```bash
> node "$SKILL_DIR/scripts/ai-model-usage.js" [命令] [平台...] [选项]
> ```
>
> 下文命令统一使用该完整写法；若在技能目录执行过 `npm link`，可简写为 `ai-model-usage ...`。

## 平台与参考文档

| 平台（别名，大小写不敏感） | 查询指标 |
| --- | --- |
| WorkBuddy（`wb`） | 可用积分 / 总积分，套餐基础、套餐赠送、购买、平台奖励积分拆分，当前套餐与到期时间 |
| DeepSeek（`ds`） | 充值余额、赠送余额（> 0 时）、累计消费金额；周期内的消费金额、API 请求次数、Tokens |
| Kimi（`km` / `moonshot`） | 可用余额（充值 + 赠送）、充值余额、赠送余额（> 0 时）、今日消费金额、累计消费金额；非今日周期另给出该周期消费金额（按页面按天明细汇总） |
| MiniMax（`mm`） | 订阅配额（5h / 周限额 `总额度 100% · 已用 X%` 与重置倒计时、视频赠送）、积分余额及构成、当日语言模型 Token 与缓存命中率、当前订阅 |

详细资料按需查阅，不在本文重复：

- [references/cli-reference.md](references/cli-reference.md)：完整命令与选项、环境变量、文本输出样例、JSON 结构、退出码、依赖与浏览器配置、故障排查、目录结构与测试说明。
- [references/providers.md](references/providers.md)：各平台指标口径、接口与字段映射、周期时间计算、平台已知边界（含 Kimi 令牌续期等机制）。

## 适用范围与硬性约束

**适用**：查询上述平台的余额、积分、配额、用量与花费，检查登录状态（`status`），登录（`login`）或退出登录（`logout`）。

**不适用（禁止尝试）**：充值、购买、续费、改套餐；导出账单或发票；添加、修改或删除 API Key；查询按 Key / 模型 / 小时的逐条明细。用户询问「哪个平台更划算 / 是否该充值」时，只客观转述用量与余额数据，不作消费决策。

执行时必须遵守：

- **严格只读**：仅调用查询接口与登录态检查，绝不发起任何账户写操作。
- **数据忠实原样**：以脚本输出为准，不编造、不自行换算单位或口径。转述时保留原单位与精度（金额保留页面小数位、Token 沿用 `K/M/B` 紧凑格式、百分比保留原位数）。
- **登录由用户本人完成**：`login` 会弹出可见浏览器窗口，由用户自行扫码、输入验证码或密码；绝不代填凭证，不索取、读取、打印或落盘用户的密码、Cookie、Token 或 localStorage 原始值，不绕过验证。无图形界面或非交互终端中不要尝试 `login`，应给出命令让用户在桌面终端自行执行。
- **登录态仅存本机**：保存在数据目录（默认 `~/.ai-model-usage/browser-profile`）的独立浏览器配置中，与日常浏览器隔离，不上传、不写入技能目录、不提交 git。
- **依赖与并发纪律**：唯一依赖 `playwright-core` 缺失时脚本会自动安装到数据目录 `deps/`（约 14 MB，不下载浏览器内核），属正常行为；除非用户明确要求，不执行 `npx playwright install chromium` 等浏览器下载。浏览器配置目录同一时刻只能被一个进程占用，避免并发运行查询或登录；遇占用提示时等待前一进程结束，不要反复重试。
- **不创建定时任务**：查询与提醒均由用户指令触发；用户要求「每天自动提醒」时只提供命令建议，不擅自注册计划任务或自动化。

## 标准工作流

### 1. 确认平台、周期与格式

- **平台**：用户点名的平台（`workbuddy` / `deepseek` / `kimi` / `minimax` 或上表别名）；未指定时查询全部，顺序为 WorkBuddy → DeepSeek → Kimi → MiniMax。
- **周期**（`--period` / `-p`）：默认 `today`；「近 7 天 / 一周」用 `7d`，「近 30 天 / 近一月」用 `30d`；DeepSeek 与 Kimi 另支持 `yesterday` / `thisMonth` / `lastMonth`。周期仅影响 DeepSeek、Kimi、MiniMax 的用量区块；WorkBuddy 恒展示当前套餐周期。
- **格式**：默认彩色对齐文本；用户要求 JSON 或供脚本处理时加 `--json`（JSON 字段结构见 `cli-reference.md`）。

### 2. 执行命令

```bash
# 查询（默认 usage 命令可省略）
node "$SKILL_DIR/scripts/ai-model-usage.js"                        # 全部平台
node "$SKILL_DIR/scripts/ai-model-usage.js" wb mm --json           # 指定平台 + JSON
node "$SKILL_DIR/scripts/ai-model-usage.js" deepseek --period 7d   # DeepSeek 近 7 天用量

# 登录态管理（login 需桌面环境；多平台共用同一窗口依次登录，无需逐个启动）
node "$SKILL_DIR/scripts/ai-model-usage.js" login all              # 或 login wb ds kimi
node "$SKILL_DIR/scripts/ai-model-usage.js" status                 # 实时检查各平台登录状态
node "$SKILL_DIR/scripts/ai-model-usage.js" logout <平台|all>      # 清除指定或全部平台登录态
```

- 首次运行会自动安装 `playwright-core`，耗时约十几秒；之后每次查询约 5–15 秒。参数确定后直接执行一次，不要为「保险」重复查询。
- Kimi 的「今日消费金额」已包含在账户总览中：默认 `today` 不再追加用量区块；传 `7d` / `30d` / `yesterday` / `thisMonth` / `lastMonth` 时才追加对应周期消费金额区块。

### 3. 汇报结果

- 用自然语言按「平台 + 指标 + 数值 + 单位」清晰复述关键数字，不要只粘贴原始输出。用户问「还剩多少」时先答余额/可用额度，再答已用量。
- 若部分平台失败或未登录，明确说明哪些平台未取到数据及原因，不得将部分结果表述为全部。
- 退出码：`0` 全部成功；`1` 全部失败；`2` 部分成功；`3` 浏览器启动失败；`64` 参数错误。退出码非 0 时也要汇报已成功的平台结果。

### 4. 异常处理

| 异常类型 | 处理方式 |
| --- | --- |
| 未登录 / 登录过期（`LOGIN_REQUIRED`，退出码 1 或 2） | 告知用户具体平台并给出 `login <平台>` 命令。当前环境可弹窗且用户要求登录时，执行 `login <平台> --login-timeout 600`（多平台用 `login all`），等待用户在窗口内自行完成登录，成功后脚本自动打印结果；用户关闭窗口即中止，重试不超过一次。页面出现验证码、二次验证或风控提示时，交由用户在浏览器中完成 |
| `login` 窗口已登录但终端未继续 | `login` 以平台用量接口可用为成功标准（默认最长等待 300 秒，由 `--login-timeout` 控制）。确认页面已进入对应平台控制台；仍失败则按 `cli-reference.md` 故障排查表处理（如 Kimi 令牌续期、DeepSeek 令牌读取等已知边界） |
| 查询超时（`PROVIDER_ERROR`，含「等待页面数据超时」） | 加 `-t 90` 重试一次；仍失败则告知用户网页加载缓慢或受网络影响，建议稍后重试或先用 `status` 检查登录态。**不要因超时判定为未登录**，仅当输出明确提示未登录时才按 `LOGIN_REQUIRED` 处理 |
| 浏览器启动失败（退出码 3） | 「未找到可用浏览器」：请用户安装 Edge / Chrome，或用 `--browser "<路径>"` / 环境变量 `AI_MODEL_USAGE_BROWSER` 指定。「playwright-core 自动安装失败」：提示用户执行 `npm install --prefix "<数据目录>/deps" playwright-core`（默认数据目录 `~/.ai-model-usage`，可用 `AI_MODEL_USAGE_HOME` 更改），或设 `AI_MODEL_USAGE_DEPS` 指向已有依赖目录。「配置目录被占用」：等前一查询或登录进程结束后再查（占用期间新进程可能退回临时目录做无登录态的只读查询） |
| MiniMax 提示「部分数据获取失败」 | 属于成功结果：照常展示已获取的配额 / 积分 / 用量，并补充说明未取到的项目及原因（如权限不足）；仅当所有指标均无数据时才按失败处理 |
| 用户要求退出 / 换账号 / 清理隐私 | 执行 `logout <平台>` 或 `logout all`，完成后可用 `status` 复核 |

## 开发与测试

修改 `scripts/` 后，在技能目录内运行单元测试（仅依赖 Node.js 内置 `node:test`，无需 `node_modules`）：

```bash
node --test tests/*.test.js
```
