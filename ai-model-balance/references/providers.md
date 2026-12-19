# 平台指标口径与取数方式

`ai-model-balance` 用 `playwright-core` 驱动本机 Edge / Chrome 的持久化配置目录（`<数据目录>/browser-profile`），复用 `login` 时留下的登录态，然后在**页面上下文**里调用各平台网页自己使用的接口（`fetch` 同源或跨域带 Cookie），因此：

- 输出数字与网页上看到的完全同口径（同一接口、同一字段、同样的拼接规则）；
- 不抓取、不解析页面 DOM，也不依赖页面改版后的 class 名；只依赖页面 URL 与这几个接口；
- 登录态判断以接口返回为准（HTTP 401 / 业务错误码 / 被重定向到登录页），不靠 URL 猜。

通用机制：

- **页面探测**：打开用量页后按 450ms 间隔轮询探测（`scripts/lib/probe.js` 的 `pollProbe`），页面处于跳转中间态（执行上下文销毁、空响应）时视为"尚无结论"继续等；`logout` 需连续保持约 1.5 秒才判定未登录，避免把"登录后正跳回控制台"误判为未登录。
- **超时**：单个平台默认 45 秒（`-t` 可调）。超时给出 `PROVIDER_ERROR`，而不是未登录。
- **并发**：持久化配置目录被另一个查询进程占用时，自动退回临时目录做只读查询（此时不带登录态）；一次 `balance` 只启动一次浏览器，多个平台复用一个上下文。
- **时间**：时间戳统一为毫秒；展示时间用本机时区。

## WorkBuddy

- 页面：`https://www.workbuddy.cn/profile/plans-usage`（未登录会跳到 `/login/?platform=usercenter&state=0&redirect_uri=...`）
- 登录态：同源 Cookie（`session` 等），页面内 `fetch` 自动携带。
- 取数：页面内 `POST` 三个接口，请求体 `{}`，`Content-Type: application/json`，`credentials: include`：

| 接口 | 用途 |
| --- | --- |
| `/billing/meter/get-user-resource-summary` | 套餐概览：`TotalCredits`、`CreditGroups`、`SubscriptionPackageCode`、`IsPaidUser` |
| `/billing/meter/get-user-resource-paid-packages` | 已购套餐 / 加购积分包：`Accounts[]` |
| `/billing/meter/get-user-resource-free-packages` | 平台赠送积分包：`Accounts[]` |

响应可能是 `{code, data}` 或 `{data: {code, data}}`，两种都兼容。`code !== 0` 视为接口异常；HTTP 401/403 或响应体含 `invalid_token` / `登录态已失效` 视为未登录。

### 指标口径

| 输出项 | 计算 |
| --- | --- |
| 可用积分（`available`） | `TotalCredits`；该字段缺失时用各 `CreditGroups` 的 `CycleRemainCapacity` 之和兜底 |
| 总积分（`capacity`） | 展示的各 `CreditGroups` 的 `CycleTotalCapacity` 之和（用于 `可用积分 / 总积分`） |
| 套餐基础积分（`plan_base`） | `CreditGroups[Kind=plan_base].CycleRemainCapacity` 之和 |
| 套餐赠送积分（`plan_bonus`） | `CreditGroups[Kind=plan_bonus].CycleRemainCapacity` 之和；**仅当该组 `CycleTotalCapacity` 之和 > 0 时展示** |
| 购买积分（`addon`） | `CreditGroups[Kind=addon].CycleRemainCapacity` 之和 |
| 平台奖励积分（`benefit`） | `CreditGroups[Kind=benefit].CycleRemainCapacity` 之和 |
| 模型专属积分（`model_exclusive`） | `CreditGroups[Kind=model_exclusive].CycleRemainCapacity` 之和；仅当总量 > 0 时展示 |
| 当前套餐（`planName`） | `SubscriptionPackageCode` 对照套餐枚举：`TCACA_code_002_*` 标准版、`TCACA_code_003_*` 标准版、`TCACA_code_023_*` 青春版、`TCACA_code_026_*` 高级版、`TCACA_code_027_*` 旗舰版、`TCACA_code_043_*` Buddy One VIP、`TCACA_code_008_*` / `001` / `035` 体验版；未知代码回退取 `Accounts` 里的 `PackageName` |
| 到期时间（`expireAt`） | 付费套餐有效账号里 `DeductionEndTime`（或 `ExpiredTime` / `CycleEndTime`）最晚的一条 |

- 页面示例：`可用积分 8,989.9 / 11,681`，下方 `套餐基础积分 3,785.24`、`套餐赠送积分 5,000`、`购买积分 0`、`平台奖励积分 204.66`；接口返回 `TotalCredits = 8989.9`、`CreditGroups = [{plan_base, remain 3785.24, total 5000}, {plan_bonus, remain 5000, total 5000}, {addon, 0, 0}, {benefit, remain 204.66, total 1681}]`。
- `--period` 对 WorkBuddy 无效：页面只展示当前套餐周期。
- 未取到的账号包信息不影响积分显示。

## DeepSeek

- 页面：`https://platform.deepseek.com/usage`（未登录会跳到 `/sign_in`）
- 登录态：localStorage 的 `userToken`，实际存的是带版本的 JSON 包装 `{"value":"<token>","__version":"..."}`（需取 `.value`，兼容旧版纯字符串）。接口要求请求头 `Authorization: Bearer <token>`（页面自己的请求拦截器会加；页面上下文里直接 `fetch` 不会自动带，需读 `localStorage.getItem('userToken')` 解析后手动附带）。缺请求头返回 `code=40002` / `Missing Token`，把原始包装串直接当令牌则返回 `code=40003` / `Authorization Failed`，两者都会导致已登录被误判为未登录。
- 取数（同源 `GET`）：

| 接口 | 用途 |
| --- | --- |
| `/api/v0/users/get_user_summary` | `biz_data.normal_wallets[]`（充值余额）、`bonus_wallets[]`（赠送余额）、`total_costs[]`（累计消费金额） |
| `/api/v0/usage/by_api_key/amount?start&end&tz` | 周期用量 tokens 与请求次数 |
| `/api/v0/usage/by_api_key/cost?start&end&tz` | 周期消费金额（按币种） |

- 响应包裹：`{code, msg, data:{biz_code, biz_data}}`；`code` 为 `40002`（Missing Token）/`40003`（Invalid Token）视为未登录；其他非 0 视为接口异常。
- 实测未登录时 `get_user_summary` 返回 HTTP 200 + `{"code":40002,"msg":"Missing Token","data":null}`。

### 指标口径

| 输出项 | 计算 |
| --- | --- |
| 充值余额（`balance`） | `normal_wallets[]` 逐币种 `{currency, balance}` |
| 赠送余额（`granted`） | `bonus_wallets[]` 逐币种 `{currency, balance}`；**仅当存在余额 > 0 的币种时展示** |
| 累计消费金额（`totalCost`） | `total_costs[]` 逐币种 `{currency, amount}` |
| 周期消费金额（`usage.cost`） | `cost` 接口 `biz_data.data[]` 每个币种里 `series` + `function_series` 所有 bucket 的 `cost` 之和 |
| API 请求次数（`usage.requests`） | `amount` 接口 `series[].buckets[].usage.REQUEST` 之和 + `function_series[].buckets[].usage.REQUEST`（无 `REQUEST` 时用 `FUNCTION_CALL`） |
| Tokens（`usage.tokens`） | `series[].buckets[].usage` 里 `PROMPT_CACHE_HIT_TOKEN + PROMPT_CACHE_MISS_TOKEN + RESPONSE_TOKEN` 之和 |

- 字段大小写兼容：接口原始 usage 键为全大写（`REQUEST` / `PROMPT_CACHE_HIT_TOKEN` / `PROMPT_CACHE_MISS_TOKEN` / `RESPONSE_TOKEN` / `FUNCTION_CALL`），代码同时接受驼峰写法（页面内层转换后的形状）。
- 用量接口异常（如未实名导致无权查看）不影响余额三项：此时结果里 `usage: null` 并带 `usageError`，终端不显示周期用量区。
- 金额展示固定两位小数：`¥51.40 CNY`（USD 为 `$`）；页面 `< ¥0.01` 的极小值展示为 `< ¥0.01 CNY` 的语义，这里 JSON 保留原始数值，文本按两位小数四舍五入（四舍五入前先做浮点误差修正）。

### 周期与时间参数

页面默认 `today`（今天），本地时区切日。`computeRange(period, now)` 生成：

- `start` = 起始本地日 00:00:00 对应的 UTC 秒；
- `end` = 结束日的**次日**本地 00:00:00 对应的 UTC 秒（左闭右开）；
- `tz` = 本地时区偏移秒数（东八区 28800，页面 `timezoneOffsetSeconds`）。

| `--period` | 页面预设 | 起止（本地日） |
| --- | --- | --- |
| `today`（默认） | `today` | 今天 00:00 → 明天 00:00 |
| `yesterday` | `yesterday` | 昨天 00:00 → 今天 00:00 |
| `7d` | `last7Days` | 今天往前 6 天 00:00 → 明天 00:00 |
| `30d` | `last30Days` | 今天往前 29 天 00:00 → 明天 00:00 |
| `thisMonth` | `thisMonth` | 本月 1 日 00:00 → 明天 00:00 |
| `lastMonth` | `lastMonth` | 上月 1 日 00:00 → 本月 1 日 00:00 |

- 页面还会把用户最近一次选择的时间范围存在 localStorage（`deepseek.platform.usage.boardPreference.v1.<用户id>`）；本工具不读该偏好，始终按 `--period` 计算，避免依赖用户历史操作。
- 页面导出/展示里的消费金额另有「按 API Key / 模型 / 类型分组」等明细，本工具只汇总总额，不出明细。

## MiniMax

- 页面：`https://platform.minimax.cn/console/usage`（未登录先跳 `account.minimax.cn/unified-login` 的 OAuth 流程，登录后回到控制台）。审批/团队空间等情况下可能落在其它 `/console/*` 页面，只要是 `*.minimax.cn` 的控制台页面即可探测。
- 接口域名与页面域名不同：控制台页面在 `platform.minimax.cn`，页面内调用的业务接口在 `https://www.minimax.cn`。实测 CORS 允许 `https://platform.minimax.cn` 来源（`access-control-allow-origin: https://platform.minimax.cn`、`allow-credentials: true`、`allow-headers` 含 `X-Group-Id`），所以页面内 `fetch(url, {credentials:'include'})` 跨域可带登录 Cookie。
- 取数（页面内 `GET`，按顺）：

| 接口 | 用途 |
| --- | --- |
| `/backend/group/list` | 登录态与空间列表；取 `is_default === true` 的 `group_id` 作为个人空间 |
| `/backend/account/token_plan/remains_percent` | 订阅配额（`model_remains[]`） |
| `/backend/account/token_plan_credit` | 积分余额（`balance_breakdown.total_balance`、`balance_breakdown.buckets[]`） |
| `/backend/account/token_plan/usage_overview?period=day\|7d\|30d` | 用量概览（`language_model_token`、`cache_hit_percent`、`image_count`、`speech_char_count`、`video_count`） |
| `/v1/api/openplatform/charge/combo/cycle_audio_resource_package?biz_line=2&cycle_type=1&resource_package_type=7` | 当前订阅（`current_subscribe`） |

- `/backend/*` 请求都带 `X-Group-Id: <个人空间 group_id>`。
- 响应携带 `base_resp: {status_code, status_msg}`；`status_code === 1004` 或 HTTP 401 视为未登录（实测未登录时 `/backend/group/list` 返回 HTTP 401 + `{"base_resp":{"status_code":1004,"status_msg":"not login"}}`）；`status_code === 0` 或缺失视为成功。`remains_percent` 不带 Cookie 时返回 `status_code 1016 invalid api key`。
- 部分失败：积分 / 配额 / 用量三项任意一项业务失败都不让整次查询失败，能展示的照常展示，缺失项写入 `partialErrors`，终端底部提示「部分数据获取失败：…」；三项都没有任何数据时才判为 `PROVIDER_ERROR`。

### 指标口径

**订阅配额**（`quotas[]`）：`model_remains` 里主配额取 `model_name === 'general'` 的记录，否则取第一条非视频模型（`/video/i`）记录。主配额给出两项：

| 输出项 | 计算 |
| --- | --- |
| `fiveHour`（5h 限额） | 对照页面 `queryPercent`：总额度 `current_interval_total_percent`（缺失或 ≤0 记 100），已用 `current_interval_used_percent`（缺失记 0），展示 `总额度 {total}% · 已用 {used}%`；`current_interval_status === 3` 时为无限制（展示「无限制」）；`resetAt` 取 `end_time`。兼容旧版只有 `*_remaining_percent` 时按 `100 − 剩余` 计算 |
| `weekly`（周限额） | 总额度 `current_weekly_total_percent`，已用 `current_weekly_used_percent`（同样口径与兜底）；`current_weekly_status === 3` 为无限制；`resetAt` 取 `weekly_end_time` |
| `video`（视频赠送） | 仅当存在 `model_name` 匹配 `/video/i` 且 `current_interval_total_count > 0` 的记录；`total = current_interval_total_count`，`used = max(0, total − current_interval_usage_count)`（页面把 `usage_count` 当剩余可用次数），展示 `{used} / {total} 已用` |

- 页面实见：`5h 限额 总额度 100% · 已用 0% 4 小时 59 分钟后重置`、`周限额 总额度 100% · 已用 47% 5 天后重置`。倒计时按 `resetAt − 当前时间` 计算，展示规则与页面一致（`X 小时 Y 分钟后重置`，只剩一级时只写一级；`<= 0` 写「即将重置」）。
- 剩余百分比兼容数字与 `"53%"` 字符串两种写法。

**积分余额**（`credits`）：

| 输出项 | 计算 |
| --- | --- |
| `credits.total` | `balance_breakdown.total_balance`；缺省用 `remaining_credits`；都没有则 `null` |
| `credits.buckets[]` | `balance_breakdown.buckets[]` 映射为 `{source, label, balance}`，`source`：`0` 其他积分、`1` 订阅积分、`2` 充值积分、`3` 赠送积分、`4` 团队共享池；未知 source 显示 `其他积分(<source>)` |

- 终端展示 `2,650 积分   充值积分 2,650`：总额后跟余额 > 0 的构成项。页面示例即 `2,650 积分` 与 `充值积分 2,650`。
- 响应还含 `token_plan_credit_fallback_enabled`（积分自动消耗开关）与 `enable_credit_first_for_high_cost`（视频&图片生成优先消耗积分），JSON 里以 `fallbackEnabled` / `creditFirstForHighCost` 保留，仅供查看。

**用量概览**（`usage`）：

| 输出项 | 计算 |
| --- | --- |
| `tokens` | `language_model_token`（当日语言模型 Token 总量），终端用紧凑写法 `139.05M Token`（`>=1e9 → B`、`>=1e6 → M`、`>=1e3 → K`，保留两位小数） |
| `cacheHitPercent` | `cache_hit_percent`（页面展示一位小数：`98.87 → 98.9%`）；缺失为 `null` |
| `imageCount` / `speechCharCount` / `videoCount` | `image_count` / `speech_char_count` / `video_count`，> 0 时终端追加「图片 N 张 / 语音 N 字符 / 视频 N 条」 |

- `--period` 映射：`today → day`、`7d → 7d`、`30d → 30d`（页面「当日 / 近 7 天 / 近 30 天」）。页面还会按来源（全部 / 订阅 API Key / MiniMax Code / 团队订阅 Key）筛选，本工具始终取「全部来源」。
- 页面默认记住上次选择的周期（localStorage `minimax-console-usage-period`）；本工具不读该偏好，按 `--period` 传入，缺省 `today`。

**当前订阅**（`planName` / `subscribed`）：优先 `usage_overview` 返回的 `current_subscribe`（`current_subscribe_combo_id` 存在即视为已订阅，标题取 `current_subscribe_title`），否则用订阅接口的 `current_subscribe`。

### 已知边界

- 团队空间不提供套餐用量（页面会提示「套餐用量仅在个人空间展示」）：接口以个人空间 `group_id` 请求；若个人空间无权限或账号只有团队空间，配额 / 用量可能返回业务错误，此时按「部分数据获取失败」展示其余数据。
- 配额接口返回的 `current_interval_used_percent` / `current_weekly_used_percent` 即页面「已用 X%」；`current_*_total_percent` 即「总额度 X%」（缺失或 ≤0 时页面按 100 兜底，已用缺失按 0）。旧版响应只有 `*_remaining_percent` 时按 `100 − 剩余` 兼容。
- `usage_overview` 的 `period` 参数必须是 `day` / `7d` / `30d`（传 `today` 会返回 `invalid params（2013）`），本工具在 `FETCH_SCRIPT` 内把 `today` 映射为 `day`。
- 视频赠送的总量/已用为次数（`current_interval_total_count` / `current_interval_usage_count`），非百分比。

## 验证历史

- 三个平台的口径均对照网页前端源码（下载页面 bundle 后定位到用量页组件与接口定义）与用户提供的网页截图核对，并用单元测试固定（`tests/providers.test.js`）。
- 页面探测、页面内接口调用、登录轮询（模拟登录跳转）、登出清理 Cookie 在真实 Edge + 网络拦截（mock 响应）下端到端验证通过。
- 真实账号的线上数据需在已登录环境执行 `login` 后由用户验证；若平台接口有变，优先调整对应 `scripts/lib/providers/<平台>.js` 的 `FETCH_SCRIPT` 与 `buildResult`，并同步更新本文件与 `tests/providers.test.js`。
