# WorkBuddy Extensions

**简体中文** | [English](README.md)

**WorkBuddy 自研扩展集合**：1 个工具 · 10 个技能 · 0 个连接器。

技能源码集中在一个 Git 仓库里：Windows 上用 NTFS 目录联接（Junction）接入本地 skills 目录，其它平台自动改用目录符号链接；再配合提交规范与机器校验，让「改技能」和「用技能」共用同一份文件——仓库是唯一真相源，本地 skills 目录只是它的入口。

- **兼容性**：WorkBuddy、CodeBuddy，以及任何遵循 SKILLS 规范的 AI 智能体。
- **安全策略**：[SECURITY.md](SECURITY.md)（漏洞报告方式与敏感数据边界）。
- **许可**：MIT（见 [LICENSE](LICENSE)）。
- **参考资料**：[WorkBuddy 使用手册](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market) · [WorkBuddy 开放平台](https://open.workbuddy.cn/docs/skill)

**快速导航**：[环境要求](#环境要求) · [路径约定](#路径约定) · [快速开始](#快速开始) · [扩展](#扩展) · [使用约定](#使用约定) · [提交规范](#提交规范) · [新增技能](#新增技能) · [回滚与卸载](#回滚与卸载) · [常见问题](#常见问题) · [目录结构](#目录结构)

## 环境要求

- **全部**：Git；WorkBuddy 或 CodeBuddy（或其他兼容 SKILLS 规范的智能体）
- **提交规范校验**：POSIX sh + Git（Git Bash / WSL / MSYS 任选），零依赖，不需要 Node.js
- **联接技能仓库**：Windows + NTFS（使用目录联接 Junction）
- **同步模型配置**：Windows + PowerShell + 计划任务（注册 S4U 任务需管理员权限）
- **同步终端代理**：Windows + PowerShell 5.1+；Git Bash / MSYS2 / PowerShell 7 / VS Code / Git 按需存在，缺哪个自动跳过；GitHub SSH 代理需要 Git for Windows 自带的 `connect.exe`
- **报告与数据脚本**：Python 3；第三方依赖见各 `SKILL.md`，目前只有 `reset-yinxiangbiji-updatedtime` 需要（`evernote3`、`thrift`）
- **AI 模型余额（ai-model-balance）**：Node.js 18+；需要本机已安装 Microsoft Edge 或 Google Chrome（驱动浏览器复用网页登录态）；唯一依赖 `playwright-core`（首次运行自动装到 `~/.ai-model-balance/deps`，离线安装命令见 `SKILL.md`）；`login` 需要桌面环境弹出登录窗口

## 路径约定

仓库位置与模型实体文件位置都是硬约束，不是偏好设置。两条规则分别写死在两个技能的脚本里，互不依赖：

- **仓库位置**（仅 `junction-skill-repository`）：只认 `%USERPROFILE%\OneDrive\workbuddy-extensions` 与 `D:\OneDrive\workbuddy-extensions`，判定标准是目录下直接包含 `.git` 子文件夹。两处都没有就报「未找到仓库文件夹」并退出，不会再去搜索其它磁盘或云盘目录，可用 `--repo` 显式指定。
- **模型实体文件位置**（仅 `sync-model-config`）：云盘里的实体文件叫 `wordbuddy-models.json`，只认 `%USERPROFILE%\OneDrive` 与 `D:\OneDrive` 两处，按顺序查找、找到即用；两处都没有就报「找不到 wordbuddy-models.json」并中断，不新建、不换目录。它不依赖仓库位置——被符号链接的 `models.json` 是客户端侧配置文件，位于 `%USERPROFILE%\.workbuddy\models.json` 与 `%USERPROFILE%\.codebuddy\models.json`。

因此改动仓库位置前先读 `junction-skill-repository` 的路径约定，挪动云盘模型文件前先读 `sync-model-config` 的路径约定。另外，提交规范钩子写入 `core.hooksPath` 的是 `git-commitlint/hooks` 的绝对路径，仓库搬家后需重跑一次 `install.sh`。

## 快速开始

1. **接入技能**——让本地 skills 目录指向仓库。推荐用[联接技能仓库](junction-skill-repository/SKILL.md)，直接说：

   - 「把仓库里的技能全部 Junction 到本地 skills，先预演一遍」
   - 「只联接 business-finance-brief 和 taleb-mind-map」
   - 「把仓库里的技能全部挂上去，顺便清理失效链接」
   - 「这个技能的 SKILL.md 写了 junction_disabled: true，重新同步把它的链接去掉」

   非 Windows 平台由脚本自动改用目录符号链接。若本地 skills 所在卷不是 NTFS（Junction 不可用），只能把目录**复制**到 `%USERPROFILE%\.workbuddy\skills`（CodeBuddy 为 `%USERPROFILE%\.codebuddy\skills`）：复制会让仓库与本地各存一份，改动需手动同步，只作兜底。

2. **启用提交规范校验**——在仓库根目录执行一次：

   ```bash
   ./git-commitlint/install.sh            # 只对当前仓库生效
   ./git-commitlint/install.sh --global   # 对所有仓库生效
   ```

   接入后每次 `git commit` 都会校验提交信息，规则取仓库根目录的 [`.commitlintrc`](.commitlintrc)。机制与例外见[提交规范文档](git-commitlint/README.md)。

3. **按需安装依赖**——多数技能只用标准库，需要外部包的会在 `SKILL.md` 里给出安装命令。目前只有一项：

   ```bash
   python -m pip install -r ./reset-yinxiangbiji-updatedtime/scripts/requirements.txt
   ```

4. **验证**——运行 `./git-commitlint/bin/commitlint status` 确认钩子已接入；再运行 `python junction-skill-repository/scripts/link_skills.py --dry-run`（或说「逐个校验本地技能与仓库是否一致」），确认各技能的链接状态与预期一致。

## 扩展

### 工具

- **Git 提交规范校验** — Conventional Commits 提交信息校验钩子：POSIX sh 实现、零依赖，可全局或单仓库接入，支持透传仓库原有钩子与 CI 历史校验。（平台：跨平台；文档：[git-commitlint](git-commitlint/README.md)）

### 技能

**基础设施**

- **联接技能仓库** — 用 NTFS Junction 把仓库技能目录挂到本地 skills 目录，实现单一真相源；支持只挂指定技能、预演、强制覆盖、`junction_disabled: true` 禁用单个技能、自动清理失效链接与逐项校验。（平台：Windows，非 Windows 回退符号链接；文档：[junction-skill-repository](junction-skill-repository/SKILL.md)）
- **同步模型配置** — 把 WorkBuddy / CodeBuddy 的 `models.json` 归一成云盘里的实体文件 `wordbuddy-models.json`，两端路径建符号链接，配计划任务做断链与结构自愈（每 3 分钟一轮、S4U 无窗口）。（平台：Windows；文档：[sync-model-config](sync-model-config/SKILL.md)）
- **同步终端代理** — 把 Windows 系统代理同步到 Git Bash、MSYS2、PowerShell 7、VS Code、Git 与 GitHub：各 Shell / `pwsh` 启动时读取注册表并导出代理变量，子会话自动刷新、关闭代理时清理旧值；清理 VS Code 集成终端里硬编码的陈旧代理键；在 `~/.gitconfig` 维护 `http.proxy` 受管块、在 `~/.ssh/config` 维护 `github.com` 的 `ProxyCommand` 受管块（经 Git 自带 `connect.exe` 走 HTTP/SOCKS 代理），保留手动代理配置并支持预演、状态检查、卸载与备份。（平台：Windows；文档：[sync-terminal-proxy](sync-terminal-proxy/SKILL.md)）

**数据修正**

- **重置印象笔记更新时间** — 扫描 `updated ≠ created` 的笔记并批量对齐到创建时间，逐条落回滚日志；服务端未保留指定值即中止。（平台：跨平台；文档：[reset-yinxiangbiji-updatedtime](reset-yinxiangbiji-updatedtime/SKILL.md)）

**余额与用量**

- **AI 模型余额** — 一条命令查清 WorkBuddy、DeepSeek、MiniMax 的余额与用量，数字与网页控制台一致：WorkBuddy 可用积分 / 总积分及套餐基础 / 赠送 / 购买 / 平台奖励拆分，DeepSeek 充值余额、赠送余额、累计消费金额与周期消费金额 / API 请求次数 / Tokens，MiniMax 订阅配额（5h 限额、周限额的总额度与已用百分比及重置倒计时、视频赠送）、积分余额与构成、当日语言模型 Token 与缓存命中率；用 `playwright-core` 驱动本机 Edge/Chrome 复用网页登录态、在页面上下文调用网页同款接口；支持 `--period`（today / 7d / 30d）、`--json`、`status` / `login` / `logout` 登录态管理。（平台：跨平台，需 Chrome 或 Edge 与桌面环境；文档：[ai-model-balance](ai-model-balance/SKILL.md)）

**报告与写作**

- **塔勒布的思想地图** — 把塔勒布七部中文版著作串成一条思想链（五步收束 → 七部原著推进路线 → 七部译作观点与论据 → 全链收束）；输出单文件响应式 HTML，按需导出公众号内联版，并支持同名覆盖同步资料库。（平台：跨平台；文档：[taleb-mind-map](taleb-mind-map/SKILL.md)）
- **AI 大模型选型报告** — 生成或按季度更新《AI 大模型选型报告》：对比国产主流模型的能力、价格与适用场景，输出含能力 / 成本 / 长上下文图表、价格总表、场景卡、三层路由与来源的单文件 HTML。（平台：跨平台；文档：[ai-llm-selection-report](ai-llm-selection-report/SKILL.md)）
- **AI 产业动态** — 生成 AI 产业动态（近一月 / 近 N 日 / 自定义区间）；四维加权评分去重后保留最多 64 条，输出含赛道分布与关键时点的响应式单文件 HTML。（平台：跨平台；文档：[ai-industry-trends](ai-industry-trends/SKILL.md)）
- **商业财经简报** — 生成日报 / 周报 / 月报 / 近 N 日 / 自定义区间的商业财经简报；四维加权评分去重后保留最多 64 条，输出含中美证券市场行情图表的响应式单文件 HTML；交付后把 HTML 原文件上传到 ima 个人知识库「新闻资讯」，条目标题与输出报告文件名完全一致（含日期与 .html），同名只更新内容，不新建笔记。（平台：跨平台；文档：[business-finance-brief](business-finance-brief/SKILL.md)）
- **A 股复盘** — 生成 A 股当日收盘复盘：结论先行 + 市场概览 / 盘面主线 / 资金面 / 技术面 / 驱动与日历 / 后市研判 / 数据来源与口径七章，含离线可用的 ECharts 图表与图 / 表切换、顶部吸顶章节导航和红涨绿跌配色；交付前机器校验，输出报告后自动同步资料库（已有同名文件则原地覆盖更新内容、链接不变，无同名才新建）。（平台：跨平台；文档：[a-share-review](a-share-review/SKILL.md)）

> 每项末尾的「文档」链接一律指向该扩展的说明文件：工具指向 `README.md`，技能指向 `SKILL.md`。技能的具体用法与边界以各自的 `SKILL.md` 为准，本页只做索引。

### 连接器

暂无。接入后按「连接器 / 说明 / 平台 / 文档」四项补一条列表项，并更新开头的数量统计。

## 使用约定

- **仓库只保留源码**：模板、脚本、参考资料和 `assets/` 里的范本进仓库；每次生成的报告成品、截图、临时导出物属于交付物。产物目录在技能级 `.gitignore` 里忽略（如 `reset-yinxiangbiji-updatedtime/out/`），不要提交。
- **密钥不入库**：`sync-model-config` 会把含 `apiKey` 的 `wordbuddy-models.json` 放进云同步目录，`~\.workbuddy\sync\backup\` 下的本地备份同样是明文；请确认云盘账户与共享设置可信，并确保这些文件不被提交。`ai-model-balance` 查询时复用的平台登录态只保存在本机 `~/.ai-model-balance/browser-profile`，不写入技能目录，也不要把 Cookie / localStorage 内容贴进仓库或对话。
- **优先机器校验**：报告类交付物以**单文件自包含 HTML** 为主，交付前先跑技能自带的校验脚本；提交规范钩子只校验提交信息，不能代替内容校验。
- **归档走同名覆盖**：报告需要归档时按同名覆盖同步到资料库，避免同一份报告在库里堆出多个版本。
- **终端代理不写死地址**：`sync-terminal-proxy` 用 `# >>> sync-terminal-proxy: <tag> >>>` 受管块维护启动文件、PowerShell 7 profile、`~/.gitconfig` 与 `~/.ssh/config`，改动前把原文件备份到 `%USERPROFILE%\.sync-terminal-proxy\backup\`；Shell / PowerShell 每次启动读取注册表，Git 与 GitHub 受管块在同步时按当前系统代理写入（切换代理后重跑同步）；VS Code 只清理 `terminal.integrated.env.windows` 里的代理键，不修改用户显式设置的 `http.proxy`（仅告警）；`~/.gitconfig` 手动 `http.proxy` 与 `~/.ssh/config` 中作用于 `github.com` 的 `ProxyCommand`/`ProxyJump` 同样保留并只告警。

## 提交规范

- **工具**：[git-commitlint](git-commitlint/README.md)，格式遵循 [Conventional Commits](https://www.conventionalcommits.org/)。
- **消息与粒度**：语言与拆分规则见 [git-commitlint](git-commitlint/README.md) 的 FAQ。
- **临时跳过**：`COMMITLINT_SKIP=1 git commit ...` 只跳过信息校验；`--no-verify` 会跳过全部钩子，救急才用。
- **手动校验**：`echo 'feat(api): add endpoint' | ./git-commitlint/bin/commitlint check -`，不提交也能先验格式。

### 版本号

`SKILL.md` frontmatter 的 `version` 是技能版本的唯一来源，不跟随仓库 tag。改动行为时同步 bump：

- **patch**：措辞澄清、错别字、不影响执行的注释
- **minor**：新增能力、参数、分支流程
- **major**：输出结构、文件布局、调用方式变更

## 新增技能

1. 在仓库根目录新建 `<skill-name>/`，至少包含 `SKILL.md`。frontmatter 里 `name` 与目录名一致，并补齐 `version`、`display_name`、`description`（建议同时给 `description_en`，写清触发词；有固定句式时加 `examples_zh` / `examples_en`）。
2. 资源按用途放进 `assets/`、`references/`、`scripts/`，脚本要能在技能目录内独立运行；有产物目录时在技能目录内加一条 `.gitignore`。
3. 更新本 README 与英文版 `README.md` 三处：开头的数量统计、对应的技能列表、目录结构。
4. 用「联接技能仓库」先 `--only <新技能> --dry-run` 预演，确认后再联接并逐项校验。
5. 按 `feat(<skill>): ...` 提交，首版即带 `version: 1.0.0`。

## 回滚与卸载

- **取消某个技能联接**：在技能 `SKILL.md` 的 frontmatter 写 `junction_disabled: true` 后重新同步（自动移除本地链接），或手动 `rmdir` 本地链接；悬空链接在同步时自动清理。（出处：[junction-skill-repository](junction-skill-repository/SKILL.md)）
- **恢复两份独立配置**：管理员运行 `sync-model-config\scripts\uninstall_models_sync.ps1`（配置不在默认位置时加 `-ConfigPath "<config>"`），删任务并把实体内容还原成两份 `models.json`。（出处：[sync-model-config](sync-model-config/SKILL.md)）
- **取消终端代理同步**：运行 `sync-terminal-proxy\scripts\sync_terminal_proxy.ps1 -Uninstall`（可先加 `-DryRun` 预演），移除受管块（含 `~/.gitconfig`、`~/.ssh/config`）与本技能生成的同步脚本；已清理的 VS Code 代理键不回滚，可从 `%USERPROFILE%\.sync-terminal-proxy\backup\` 手动恢复。（出处：[sync-terminal-proxy](sync-terminal-proxy/SKILL.md)）
- **撤销时间戳批量改写**：用技能 `out/` 目录下的 `rollback_*.csv` 按原值回写。（出处：[reset-yinxiangbiji-updatedtime](reset-yinxiangbiji-updatedtime/SKILL.md)）
- **取消提交钩子**：`./git-commitlint/bin/commitlint uninstall`（全局加 `--global`）。（出处：[git-commitlint](git-commitlint/README.md)）

## 常见问题

- **改了技能，客户端里没反应**：本地 skills 是 Junction 还是早期复制的副本；必要时重启客户端重扫
- **本地 skills 缺少某个技能**：检查该技能 `SKILL.md` frontmatter 是否写了 `junction_disabled: true`（禁用项不建链接）；改回 `false` 后重跑 `link_skills.py`
- **技能全部失效**：仓库被移动或重命名，重跑 `install.sh` 与 `link_skills.py`
- **提交被拦，报「类型不在允许列表」**：仓库根 `.commitlintrc` 的 `CL_TYPES`；`commitlint config` 可打印当前生效规则
- **提交钩子完全不触发**：`git config --get core.hooksPath`；仓库自己设过仓库级 `core.hooksPath`（如 husky）时优先它的配置
- **`models.json` 又变回实体文件**：应用用「临时文件 + 重命名」写配置，守护任务 3 分钟内自愈，属预期
- **同步模型配置提示找不到 `wordbuddy-models.json`**：确认 OneDrive 已登录并同步完成；自动查找只认 `%USERPROFILE%\OneDrive` 与 `D:\OneDrive`，仍没有就显式传 `-TargetPath` / `-Path`，不要擅自新建或换目录
- **切换代理端口后终端环境变量还是旧的**：已打开的旧终端不会自动刷新，新开终端即可；或在当前会话手动重新加载：Git Bash `. ~/.system-proxy.sh`、MSYS2 `. /etc/profile.d/zz-system-proxy.sh`、PowerShell 7 `. $PROFILE.CurrentUserAllHosts`；VS Code 集成终端需重开。可运行 `sync_terminal_proxy.ps1 -Status` 核对各目标状态
- **切换代理端口后 Git 或 GitHub SSH 还是旧地址**：Git 与 SSH 不执行启动脚本，重新运行 `sync_terminal_proxy.ps1` 刷新 `~/.gitconfig` 与 `~/.ssh/config` 受管块；`-Status` 会报告 `[DRIFT] Git` / `[DRIFT] GitHub`；若存在手动 `http.proxy` 或作用于 `github.com` 的 `ProxyCommand`/`ProxyJump`，技能只告警不接管
- **VS Code 仍不跟随系统代理**：先看 `settings.json` / `profiles\*\settings.json` 是否显式设置了 `http.proxy`（技能只告警不修改，需清空）；再确认集成终端代理键未被重新写死，运行 `sync_terminal_proxy.ps1 -DryRun` 预演或 `-Status` 检查漂移
- **系统代理使用 PAC 自动配置**：Shell 与 PowerShell 7 仅保留 `SYSTEM_PROXY_PAC` 供参考，不会展开 PAC 规则；依赖 PAC 分流的工具请使用支持 PAC 的代理客户端或手动配置

## 目录结构

```
.
├── .commitlintrc                       # 提交信息规则，随仓库生效
├── .gitignore
├── LICENSE
├── README.md                           # 英文说明
├── README_CN.md                        # 中文说明
├── SECURITY.md                         # 安全策略
├── ai-model-balance/                   # AI 模型余额
├── business-finance-brief/             # 商业财经简报
├── git-commitlint/                     # 提交规范校验
├── junction-skill-repository/          # 联接技能仓库
├── ai-industry-trends/                 # AI 产业动态
├── a-share-review/                     # A 股复盘
├── ai-llm-selection-report/            # AI 大模型选型报告
├── reset-yinxiangbiji-updatedtime/     # 重置印象笔记更新时间
├── sync-model-config/                  # 同步模型配置
├── sync-terminal-proxy/                # 同步终端代理
└── taleb-mind-map/                     # 塔勒布的思想地图
```

## 许可

MIT，见 [LICENSE](LICENSE)。`git-commitlint/` 内另附一份 MIT 许可副本，随该工具单独分发。
