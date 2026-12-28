# ai-model-usage CLI 参考

本文件是 `ai-model-usage` 的命令行完整参考：调用方式、命令、选项、输出格式、JSON 结构、退出码与故障排查。各平台指标口径与接口见 [providers.md](providers.md)。

## 调用方式

脚本位于技能目录的 `scripts/` 下，不依赖全局安装即可运行（首次运行会把唯一依赖 `playwright-core` 自动装到数据目录，见「依赖与浏览器」）：

```bash
SKILL_DIR="<本技能目录>"      # 如 ~/.workbuddy/skills/ai-model-usage（或仓库路径）
node "$SKILL_DIR/scripts/ai-model-usage.js" [命令] [平台...] [选项]
```

首次使用前，各平台需要登录一次（打开有头浏览器窗口，需要桌面环境）：

```bash
node "$SKILL_DIR/scripts/ai-model-usage.js" login workbuddy
node "$SKILL_DIR/scripts/ai-model-usage.js" login deepseek
node "$SKILL_DIR/scripts/ai-model-usage.js" login kimi
node "$SKILL_DIR/scripts/ai-model-usage.js" login minimax
```

Windows PowerShell 下 `SKILL_DIR` 写成 `$env:USERPROFILE\.workbuddy\skills\ai-model-usage`。若希望直接输入 `ai-model-usage` 命令，在技能目录执行一次 `npm link`（或 `npm install -g .`）。下文示例简写为 `ai-model-usage ...`，实际执行时按 `node "$SKILL_DIR/scripts/ai-model-usage.js" ...` 替换即可。

## 命令

```
ai-model-usage [命令] [平台...] [选项]

命令
  usage [平台...]         查询用量与余额（默认命令，可省略）
  login <平台|all>...     打开浏览器窗口登录并保存登录态（多个平台共用一个窗口依次登录）
  logout <平台|all>       清除已保存的登录态
  status                  实时检测各平台登录状态
  help                    显示帮助

平台
  workbuddy (别名 wb)     WorkBuddy 积分
  deepseek  (别名 ds)     DeepSeek 充值余额与用量
  kimi      (别名 km)     Kimi 可用余额、累计消费与周期消费金额
  minimax   (别名 mm)     MiniMax 订阅配额、积分余额与当日用量
  all                     全部平台（不指定平台时的默认值）
```

- 不指定平台时按 WorkBuddy → DeepSeek → Kimi → MiniMax 的顺序查询全部平台。
- 某个平台失败或未登录不会中断其他平台：逐项给出成功结果或失败原因；有失败时退出码为 `2`（部分成功）或 `1`（全部失败）。
- `login` 支持多个平台（`login wb ds km mm`）或 `all`（也等于不写平台）：只启动一个浏览器实例/窗口，按顺序每个平台开一个标签页等待登录，成功后关掉该标签页再切到下一个；某个平台超时或失败会继续下一个，窗口被关闭则中止剩余平台。`logout` 不指定平台时清除全部平台的登录态。
- 浏览器窗口里始终保留一个空白保活标签页（`openPage` 不会关掉它，用户自己打开的网页标签也不会被清理）：Chromium 在关闭最后一个标签页时会退出整个浏览器进程，若没有保活标签，查完第一个平台关掉标签后浏览器就会退出，后续平台的查询 / 登录会以 “Target page, context or browser has been closed” 中断。
- 平台别名大小写不敏感：`wb` / `workbuddy` / `codebuddy`、`ds` / `deepseek`、`km` / `kimi` / `moonshot`、`mm` / `minimax`。

## 选项

| 选项 | 说明 |
| --- | --- |
| `-p, --period <范围>` | 统计周期：`today`（默认）\| `7d` \| `30d`；DeepSeek 与 Kimi 另支持 `yesterday` \| `thisMonth` \| `lastMonth`。对 WorkBuddy 无效（页面只展示当前套餐周期） |
| `--json` | 以 JSON 输出（结构见下），适合脚本处理 |
| `--no-color` | 关闭 ANSI 颜色（输出不是 TTY 或设置了 `NO_COLOR` 时自动关闭） |
| `-t, --timeout <秒>` | 单个平台等待页面数据的超时，默认 45 秒 |
| `--login-timeout <秒>` | `login` 等待登录完成的时长，默认 300 秒 |
| `--browser <路径>` | 指定 Chrome / Edge / Chromium 可执行文件；也可用环境变量 `AI_MODEL_USAGE_BROWSER` |
| `-h, --help` / `-v, --version` | 帮助 / 版本号 |

周期口径：`today` = 本地时区今天 00:00 至现在；`7d` = 含今天在内的最近 7 个自然日；`30d` = 含今天在内的最近 30 个自然日；DeepSeek 与 Kimi 的 `yesterday` / `thisMonth` / `lastMonth` 同样按自然日切分（DeepSeek 按本机时区，Kimi 固定按页面口径的北京时间 UTC+8）。页面每次只带你给的一个周期。

## 环境变量

| 变量 | 默认值 | 作用 |
| --- | --- | --- |
| `AI_MODEL_USAGE_HOME` | `~/.ai-model-usage` | 数据目录：`browser-profile/`（浏览器配置目录，保存登录态）与 `deps/`（自动安装的 `playwright-core`） |
| `AI_MODEL_USAGE_DEPS` | `<数据目录>/deps` | 指定已安装 `playwright-core` 的目录（其下有 `node_modules/playwright-core`） |
| `AI_MODEL_USAGE_BROWSER` | 空 | 指定浏览器可执行文件，等价于 `--browser` |
| `NO_COLOR` | 空 | 设置后关闭彩色输出 |

## 依赖与浏览器

- 需要 **Node.js 18+** 与本机已安装的 **Microsoft Edge 或 Google Chrome**（Windows 自带 Edge 即可，不下载浏览器内核）。
- 唯一依赖 `playwright-core`，加载顺序：常规 `require`（含技能目录自带的 `node_modules`）→ `AI_MODEL_USAGE_DEPS` → `<数据目录>/deps/node_modules`。都找不到时自动执行 `npm install --no-save playwright-core` 到 `<数据目录>/deps`（约 14 MB，首次十几秒，之后复用；不写技能目录）。
- 离线或 npm 不可用时：手动 `npm install --prefix "<数据目录>/deps" playwright-core`，或把已有 `playwright-core` 的目录通过 `AI_MODEL_USAGE_DEPS` 指过去。

## 输出示例（文本）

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

未登录时该平台输出（命令前缀随调用方式变化：在技能目录内直接运行为 `node scripts/ai-model-usage.js`，在其它目录或经 `npm link` 运行时为 `node "<技能目录>/scripts/ai-model-usage.js"` 的绝对路径写法）：

```
✗ DeepSeek 查询失败：未登录或登录状态已过期
  → 请先登录：ai-model-usage login deepseek
  → 在浏览器窗口中登录 DeepSeek 开放平台（手机号 / 密码 / 微信扫码），登录成功后会自动检测。
```

## JSON 输出（`--json`）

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
      "provider": "kimi", "kind": "wallet", "period": "today",
      "available": [{ "currency": "CNY", "amount": 65 }],
      "balance": [{ "currency": "CNY", "amount": 50 }],
      "granted": [{ "currency": "CNY", "amount": 15 }],
      "todayCost": 0,
      "totalCost": [{ "currency": "CNY", "amount": 0 }],
      "totalRecharge": 50, "giftedTotal": 15, "giftedExpired": 0, "frozen": 0,
      "usage": { "cost": [{ "currency": "CNY", "amount": 0 }] },
      "range": { "startMs": 1798473600000, "endMs": 1798559999999 }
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

- `results[i].provider` 为 `workbuddy` / `deepseek` / `kimi` / `minimax`，`kind` 分别为 `credits` / `wallet` / `wallet` / `quota`。
- Kimi 结果的金额均为**元**（接口原始金额以 1/100000 元为单位，已除以 `1e5` 换算；最多 5 位小数）：`available`（可用余额 = 充值余额 + 赠送余额）、`balance`（充值余额）、`granted`（赠送余额，余额 > 0 时非空）、`todayCost`（今日消费金额，页面「今日消费」）、`totalCost`（累计消费金额，页面「总消费」）与 `usage.cost`（周期消费金额）。`totalCost` / `usage.cost` 为 `[{currency, amount}]`；`totalRecharge` / `giftedTotal` / `giftedExpired` / `frozen` / `todayCost` 为数值，对应页面账户总览的累计充值 / 赠送金额 / 已失效赠送金额 / 冻结金额 / 今日消费。`usage` 为 `null` 且带 `usageError` 表示余额已取到但周期消费明细接口失败。
- 失败项进入 `errors`：`provider`、`code`（`LOGIN_REQUIRED` / `PROVIDER_ERROR` 等）、`message`、`hint`；未登录时附带 `loginCommand`。
- MiniMax 部分指标失败时仍算成功项，缺失说明在 `partialErrors`（字符串数组）；`credits.total` 为 `null` 表示积分余额未取到，`quotas` 为空数组表示配额未取到。
- 浏览器启动失败（退出码 3）时不输出 JSON：错误写到 stderr。

## 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 全部成功（`status` / `logout` / `login` 成功同样为 0） |
| `1` | 全部失败（或 `login` / `logout` 失败） |
| `2` | 部分平台成功、部分失败 |
| `3` | 浏览器启动失败（含缺少依赖且自动安装失败） |
| `64` | 参数错误（未知选项、未知平台、非法周期等） |

## 登录态管理

- `login <平台|all>...`：以有头模式打开平台登录页（WorkBuddy 登录页 / DeepSeek 登录页 / Kimi 登录页 / MiniMax 控制台），轮询到该平台用量接口可用为止；登录成功后自动打印一次查询结果。多个平台共用同一个浏览器窗口，依次登录。窗口关闭或超过 `--login-timeout`（按平台计时）即中止该平台。
- 登录窗口以独立 Edge/Chrome 实例打开：登录态保存在独立的浏览器配置目录，与用户日常浏览器隔离（不读写日常配置，Chromium 同一配置目录也只能由一个进程使用，无法接管已运行的日常浏览器）；多平台请用一条 `login all` 只开一个窗口，而不是逐个平台分别启动。
- 有头窗口不模拟视口（使用真实窗口尺寸与系统 DPI），避免 Windows 高缩放下微信扫码等跨域 iframe 被按物理像素放大而裁切。
- 登录态保存在 `AI_MODEL_USAGE_HOME/browser-profile` 这个浏览器配置目录（Cookie 与 localStorage），不上传、不写技能目录。
- `status`：逐个平台打开用量页实时探测，输出 `未登录` / `已登录（<平台> 数据正常）` 或失败原因。
- `logout <平台|all>`：删除该平台域名下的 Cookie，并打开页面清理 localStorage / sessionStorage。
- 登录态过期（DeepSeek 的 token 失效、Kimi 的 Bearer 令牌过期、MiniMax 会话过期等）时查询判为 `LOGIN_REQUIRED`，重新 `login` 即可。

## 故障排查

| 现象 | 处理 |
| --- | --- |
| 提示「未登录或登录状态已过期」 | 执行 `login <平台>` 重新登录 |
| `login` 窗口里已登录但终端没反应 | 确认登录后页面已进入平台（WorkBuddy 个人中心 / DeepSeek 用量页 / Kimi 控制台 / MiniMax 控制台）；`login` 以用量接口可用为准 |
| Kimi 已登录仍提示未登录 | Kimi 用 `localStorage.token` 作 Bearer 令牌（`rtoken` 负责续期），页面会自行刷新；探针对 401 留了约 6 秒宽限。确认登录后页面已到 `https://platform.kimi.com/console/account`；仍失败重新 `login kimi` |
| 登录页二维码显示不全 / 只显示一条 | 旧版有头窗口在高 DPI 缩放下强制 1x 视口模拟所致；现已改为有头模式使用真实视口（`viewport: null`），重新运行 `login` 即可 |
| 网页里已确认登录，`login` 却一直停在 DeepSeek 等待 | DeepSeek 接口要求 `Authorization: Bearer <token>`，令牌在 `localStorage.userToken`（JSON 包装取 `.value`）；旧版探针未带请求头返回 40002/40003 被判未登录，现已修复。更新后重新 `login` 或直接 `status` 验证 |
| 每次 `login` 都新开一个 Edge 实例，能否复用日常 Edge | 登录态存放在独立配置目录，Chromium 同一配置目录只能单进程使用，自动化无法接管已在运行的日常 Edge；多平台用 `login all` 共用一个窗口 |
| 多平台查询 / 登录时，前一个平台处理完就报「浏览器进程已退出」或后续平台全部失败 | 旧版关掉平台标签后窗口里没有标签页，浏览器进程随之退出。现已改为启动时认领 / 新建一个空白保活标签并全程保留（`openPage` 清理空白标签时跳过它）；更新后重试即可，无需再手工开空标签 |
| 并发查询时读不到刚登录的登录态 | 配置目录被另一个查询进程占用时，后启动的进程退回临时目录做只读查询（不带登录态）；等前一个查询或登录窗口结束 |
| 提示「未找到可用的 Chrome / Edge / Chromium 浏览器」 | 安装 Edge 或 Chrome；或用 `--browser` / `AI_MODEL_USAGE_BROWSER` 指定路径；或 `npx playwright install chromium` |
| 提示「缺少依赖 playwright-core，且自动安装失败」 | 手动安装：`npm install --prefix "<数据目录>/deps" playwright-core`；或设置 `AI_MODEL_USAGE_DEPS` 指向已有 `node_modules/playwright-core` 的目录 |
| 首次运行较慢 | 首次会把 `playwright-core` 装到 `<数据目录>/deps`，之后复用 |
| 查询超时 | 网络慢或页面被登录/验证码拦住：加 `-t 90` 重试；先 `login` 一次再查询更稳 |
| 想确认某平台拿到的原始结构 | `ai-model-usage <平台> --json`；字段映射见 [providers.md](providers.md) |

## 开发与测试

```bash
# 在技能目录内执行；单元测试只用 Node.js 内置的 node:test，不需要 node_modules
node --test tests/*.test.js
```

目录结构：

```
ai-model-usage/
├── SKILL.md
├── package.json
├── references/
│   ├── cli-reference.md        # 本文件
│   └── providers.md            # 四平台指标口径、接口与字段映射
├── scripts/
│   ├── ai-model-usage.js       # 命令行入口（usage/login/logout/status）
│   ├── args.js                 # 参数解析、别名与帮助文本
│   └── lib/
│       ├── config.js           # 数据目录、默认值
│       ├── deps.js             # playwright-core 定位与自动安装
│       ├── browser.js          # 查找并启动 Edge/Chrome，持久化配置目录，保活标签页
│       ├── probe.js            # 页面状态轮询（登录页 / 加载中 / 已登录）
│       ├── runner.js           # 平台注册表、查询 / 登录 / 登出流程
│       ├── display.js          # 终端输出渲染
│       ├── util.js             # 数字、金额、时长、宽度对齐
│       ├── errors.js           # 错误类型
│       └── providers/
│           ├── workbuddy.js    # WorkBuddy 接口、口径与探测
│           ├── deepseek.js     # DeepSeek 接口、时间段计算与探测
│           ├── kimi.js         # Kimi 接口、时间段计算与探测
│           └── minimax.js      # MiniMax 接口、口径与探测
└── tests/
    ├── logic.test.js           # 参数解析、轮询状态机
    └── providers.test.js       # 四平台口径换算、格式化、渲染
```
