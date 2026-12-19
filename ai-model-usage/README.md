# ai-model-usage

命令行实时查询主要 AI 平台的余额与用量：

| 平台 | 查询页面 | 输出内容 |
| --- | --- | --- |
| WorkBuddy | <https://www.workbuddy.cn/profile/plans-usage> | 可用积分 / 总积分、套餐基础积分、套餐赠送积分、购买积分、平台奖励积分、当前套餐与到期时间 |
| DeepSeek | <https://platform.deepseek.com/usage> | 充值余额、赠送余额、累计消费金额，以及今日（或指定周期）消费金额、API 请求次数、Tokens |
| MiniMax | <https://platform.minimax.cn/console/usage> | 订阅配额（5h 限额、周限额的总额度 / 已用百分比 / 重置倒计时，有视频赠送时一并显示）、积分余额及构成（充值积分等）、当日语言模型 Token 与缓存命中率 |

## 安装

需要 Node.js 18+ 和本机已安装的 Microsoft Edge 或 Google Chrome（Windows 自带 Edge 即可，无需额外下载浏览器内核）。

```bash
cd ai-model-usage
npm install          # 只安装 playwright-core 一个依赖
npm link             # 把 ai-model-usage 命令链接到全局 PATH（或 npm install -g .）
```

不执行 `npm link` 也可以直接用 `node bin/ai-model-usage.js` 运行。

## 快速开始

```bash
ai-model-usage login workbuddy     # 打开浏览器窗口登录 WorkBuddy，登录成功后自动保存登录态并显示积分
ai-model-usage login deepseek      # 登录 DeepSeek 开放平台
ai-model-usage login minimax       # 登录 MiniMax 开放平台

ai-model-usage                     # 查询全部平台（默认就是 balance 命令）
ai-model-usage deepseek --period 7d
ai-model-usage wb mm --json
```

首次使用每个平台前都需要 `login` 一次；登录态保存在 `~/.ai-model-usage/browser-profile`（可用环境变量 `AI_MODEL_USAGE_HOME` 改数据目录），之后查询会复用这个浏览器配置目录里的 Cookie / localStorage，直到登录态过期。

## 命令

```
ai-model-usage [命令] [平台...] [选项]

命令
  balance [平台...]       查询余额与用量（默认命令，可省略）
  login <平台>            打开浏览器登录并保存登录态
  logout <平台|all>       清除已保存的登录态
  status                  实时检测各平台登录状态
  help                    帮助

平台
  workbuddy (wb)   DeepSeek (ds)   minimax (mm)   all

选项
  -p, --period <范围>   today（默认）| 7d | 30d
                        DeepSeek 另支持 yesterday | thisMonth | lastMonth
      --json            输出 JSON
      --no-color        关闭彩色输出（管道输出时也会自动关闭颜色）
  -t, --timeout <秒>    单个平台等待超时，默认 45 秒
      --browser <路径>  指定 Chrome/Edge/Chromium 可执行文件
  -h, --help / -v, --version
```

- `--period` 对 WorkBuddy 无效（页面只展示当前套餐周期），对 DeepSeek / MiniMax 生效。
- 不指定平台时按 WorkBuddy → DeepSeek → MiniMax 的顺序查询全部平台；某个平台未登录不会影响其他平台，命令会为未登录的平台给出 `ai-model-usage login <平台>` 的提示。
- 退出码：`0` 全部成功；`1` 全部失败；`2` 部分成功；`3` 浏览器启动失败；`64` 参数错误。

## 输出示例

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

### JSON 输出（`--json`）

```jsonc
{
  "generatedAt": "2026-12-19T11:30:00.000Z",
  "results": [
    {
      "provider": "workbuddy", "kind": "credits", "unit": "积分",
      "available": 8989.9, "capacity": 11681,
      "breakdown": [
        { "key": "plan_base", "label": "套餐基础积分", "value": 3785.24, "total": 5000 },
        { "key": "plan_bonus", "label": "套餐赠送积分", "value": 5000, "total": 5000 },
        { "key": "addon", "label": "购买积分", "value": 0, "total": 0 },
        { "key": "benefit", "label": "平台奖励积分", "value": 204.66, "total": 1681 }
      ],
      "planName": "标准版", "expireAt": "2027-01-15 10:00"
    },
    {
      "provider": "deepseek", "kind": "wallet", "period": "today",
      "balance": [{ "currency": "CNY", "amount": 51.4 }],
      "granted": [], "totalCost": [{ "currency": "CNY", "amount": 78.59 }],
      "usage": { "requests": 0, "tokens": 0, "cost": [{ "currency": "CNY", "amount": 0 }] },
      "range": { "startSec": 1797609600, "endSec": 1797696000, "tzSec": 28800 }
    },
    {
      "provider": "minimax", "kind": "quota", "period": "today",
      "credits": { "total": 2650, "buckets": [{ "source": 2, "label": "充值积分", "balance": 2650 }] },
      "quotas": [
        { "key": "fiveHour", "label": "5h 限额", "total": 100, "used": 0, "resetAt": 1797695720000 },
        { "key": "weekly", "label": "周限额", "total": 100, "used": 47, "resetAt": 1798113320000 }
      ],
      "usage": { "period": "today", "tokens": 139050000, "cacheHitPercent": 98.87 },
      "planName": "M Plan Pro", "subscribed": true
    }
  ],
  "errors": []
}
```

未登录时对应平台进入 `errors`，带 `code: "LOGIN_REQUIRED"` 与 `loginCommand`。

## 工作原理

工具使用 Playwright（`playwright-core`）驱动本机 Edge / Chrome 的持久化配置目录，复用你在 `login` 时留下的登录态，然后在页面上下文里调用各平台网页自己使用的接口，因此输出口径与页面一致，也不需要抓取或解析页面 DOM：

| 平台 | 接口 | 说明 |
| --- | --- | --- |
| WorkBuddy | `POST /billing/meter/get-user-resource-summary`、`.../get-user-resource-paid-packages`、`.../get-user-resource-free-packages` | 同源请求，登录态是 Cookie `session`；`TotalCredits` 为可用积分，`CreditGroups` 按 `Kind` 拆分（`plan_base` 套餐基础、`plan_bonus` 套餐赠送、`addon` 购买、`benefit` 平台奖励、`model_exclusive` 模型专属） |
| DeepSeek | `GET /api/v0/users/get_user_summary`、`/api/v0/usage/by_api_key/amount`、`/api/v0/usage/by_api_key/cost` | 登录态是 localStorage 里的 `userToken`（页面脚本自动带 `Authorization: Bearer`）；`start/end/tz` 按本地时区切日，默认"今天" |
| MiniMax | `GET https://www.minimax.cn/backend/group/list`、`/backend/account/token_plan/remains_percent`、`/backend/account/token_plan_credit`、`/backend/account/token_plan/usage_overview?period=`、`/v1/api/openplatform/charge/combo/cycle_audio_resource_package` | 控制台页面在 `platform.minimax.cn`，接口在 `www.minimax.cn`（CORS 已放行 console 来源，请求带控制台登录 Cookie 和 `X-Group-Id`）；`remaining_percent` 是剩余百分比，页面"已用 X%"= 100 − 剩余 |

口径细节：

- **WorkBuddy**：可用积分取 `TotalCredits`；总积分是各 `CreditGroups` 的 `CycleTotalCapacity` 之和；"套餐赠送积分"仅在赠送总量 > 0 时显示，与页面一致。
- **DeepSeek**：充值余额 = `normal_wallets`；赠送余额 = `bonus_wallets`（余额 > 0 才显示）；累计消费金额 = `total_costs`；周期用量为 `amount` 与 `cost` 两个接口按币种汇总（Tokens = 缓存命中 + 缓存未命中 + 输出）。
- **MiniMax**：积分余额 = `balance_breakdown.total_balance`，`buckets` 的 `source`：0 其他 / 1 订阅积分 / 2 充值积分 / 3 赠送积分 / 4 团队共享池；5h 限额、周限额为百分比进度（总额度 100%），并给出距重置的剩余时间；视频赠送为"已用 / 总量"。某项接口失败时仍展示其余数据并在底部提示"部分数据获取失败"。

## 常见问题

- **提示"未登录或登录状态已过期"**：重新执行 `ai-model-usage login <平台>`。
- **`login` 打开的窗口里登录成功但终端一直没反应**：确认登录后页面已进入平台（WorkBuddy 个人中心 / DeepSeek 用量页 / MiniMax 控制台）；登录窗口最多等待 300 秒，关闭窗口会立即中止。
- **另一个查询进程正在运行**：配置目录被占用时，工具会自动退回临时目录做只读查询（此时不会读取到刚刚登录的登录态）；等前一个进程结束后再试即可。
- **找不到浏览器**：安装 Edge 或 Chrome，或 `ai-model-usage --browser "C:\path\to\chrome.exe"`，或设置环境变量 `AI_MODEL_USAGE_BROWSER`。
- **公司网络代理**：工具跟随系统代理（Chromium 默认行为）。
- **安全说明**：登录态只保存在本机 `~/.ai-model-usage/browser-profile`，工具不上传任何数据；`logout` 会清除对应平台的 Cookie 与本地存储。

## 开发与测试

```bash
npm test             # 单元测试：口径换算、格式化、参数解析、轮询逻辑
```

目录结构：

```
bin/ai-model-usage.js        命令行入口（参数解析、balance/login/logout/status）
src/config.js                数据目录、默认值
src/browser.js               查找并启动 Edge/Chrome，持久化配置目录
src/probe.js                 页面状态轮询（登录页 / 加载中 / 已登录）
src/runner.js                平台注册表、查询 / 登录 / 登出流程
src/display.js               终端输出与 --json 结构
src/util.js                  数字、金额、时长、宽度对齐
src/providers/workbuddy.js   WorkBuddy 接口、口径与探测
src/providers/deepseek.js    DeepSeek 接口、时间段计算与探测
src/providers/minimax.js     MiniMax 接口、口径与探测
test/                        单元测试（node:test）
```
