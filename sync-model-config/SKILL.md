---
name: sync-model-config
version: 1.7.0
display_name: 同步模型配置
display_name_en: Sync Model Config
description: "把 WorkBuddy / CodeBuddy 的 models.json 统一成 OneDrive 里的一份实体文件 wordbuddy-models.json，并在 %USERPROFILE%\\.workbuddy\\models.json 与 %USERPROFILE%\\.codebuddy\\models.json 建立符号链接，配合每 3 分钟一轮的 S4U 无窗口守护任务自愈断链与结构偏差。容器固定为对象结构 {\"models\":[...]}，发现裸数组先备份再就地归一；实体文件只按序认 %USERPROFILE%\\OneDrive 与 D:\\OneDrive 两处，都没有就中断并提示找不到 wordbuddy-models.json。内容差异按最近修改胜出或按 id 合并，支持卸载还原为独立文件。当用户要求同步 models.json、跨设备共用模型配置、把配置放进 OneDrive、修复断链、或在新机器复现同一套模型配置时使用。"
description_en: "Unify WorkBuddy / CodeBuddy models.json into one real file wordbuddy-models.json inside OneDrive and symlink the two fixed paths %USERPROFILE%\\.workbuddy\\models.json and %USERPROFILE%\\.codebuddy\\models.json to it, with a 3-minute windowless S4U guard task that heals broken links and normalizes bare arrays to {\"models\":[...]}. The real file is only looked up in %USERPROFILE%\\OneDrive then D:\\OneDrive; if absent from both, stop and report that wordbuddy-models.json was not found. Resolves divergence by newest-wins or merge-by-id, and supports uninstalling back to standalone files. Use when asked to sync models.json, share model config across devices, put model config into OneDrive, auto-repair broken config links, or reproduce the same model setup on a new machine."
agent_created: true
junction_enabled: true
---

# 同步模型配置

把「每个客户端各存一份 `models.json`」变成「云盘里一份实体文件 + 每个客户端一个符号链接」，让模型清单、上下文窗口、apiKey 在多台设备之间只有一份真相。方案依据（字段实测、为何只能符号链接、断链成因）见 `references/design-notes.md`。

**三条核心规则**

1. **固定两个链接**：WorkBuddy `%USERPROFILE%\.workbuddy\models.json`、CodeBuddy `%USERPROFILE%\.codebuddy\models.json`，永远指向同一个目标，顺序不影响结果。
2. **目标只认两处**：实体文件 `wordbuddy-models.json`（历史兼容名，非笔误）只按序在 `%USERPROFILE%\OneDrive`、`D:\OneDrive` 查找；两处都没有就报「找不到 wordbuddy-models.json」并中断，不新建、不换目录、不猜其它盘符。
3. **结构只有一种**：两端字段完全相同，容器固定统一为对象结构 `{"models":[...]}`；发现裸数组先备份再归一，守护每轮也会复检并就地修正。

> **执行约定**：`$SKILL_DIR` 指本技能目录，通常为 `%USERPROFILE%\.workbuddy\skills\sync-model-config`；PowerShell 里统一写 `$env:USERPROFILE`（`%USERPROFILE%` 只在 cmd 展开，PowerShell 会当成字面路径）。
>
> ```powershell
> $SKILL_DIR = "$env:USERPROFILE\.workbuddy\skills\sync-model-config"
> ```
>
> 建链接、注册任务、卸载都需要管理员终端：**不要尝试用 `Start-Process -Verb RunAs` 代跑**（会被安全策略拦截），把命令交给用户执行。

## 快速开始

```powershell
$SKILL_DIR = "$env:USERPROFILE\.workbuddy\skills\sync-model-config"

# 1. 定位云盘目标（两处都没有会直接抛错中断）
$target = @((Join-Path $env:USERPROFILE 'OneDrive'),'D:\OneDrive') |
  ForEach-Object { Join-Path $_ 'wordbuddy-models.json' } |
  Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $target) { throw '找不到 wordbuddy-models.json（已查 %USERPROFILE%\OneDrive 与 D:\OneDrive）' }

# 2. 结构归一（已是对象结构则一个字节都不改；-DryRun 只探测）
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\scripts\normalize_models_json.ps1"

# 3. 管理员终端执行安装（省略 -TargetPath 即自动定位；-Merge 按 id 求并集）
powershell -NoProfile -ExecutionPolicy Bypass -Command "& '$SKILL_DIR\scripts\install_models_sync.ps1' -LinkPath @((Join-Path $env:USERPROFILE '.workbuddy\models.json'),(Join-Path $env:USERPROFILE '.codebuddy\models.json')) -Merge"

# 4. 卸载（管理员；任务名从配置读取）
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\scripts\uninstall_models_sync.ps1"
```

安装时 `-Merge` 按 `id` 求并集（同 id 取最新一份，不同 id 全保留）；不加 `-Merge` 只采用修改时间最新的那一份。两种方式都会先备份，统一后只有一份生效。

## 何时使用

- 用户要求「同步 models.json」「让模型配置跨设备一致」「把模型配置放进 OneDrive」「两个客户端共用一套模型」。
- 换新机器，复现同一套模型清单与密钥。
- 链接断了、配置两边不一致、目标结构跑偏，需要排查或修复。
- 需要卸载这套链接、把配置恢复成两份独立文件。

**不适用**：只想备份、不需要实时一致（直接复制即可）；配置目录位于非 NTFS 卷；需要不改动应用读取路径的纯云端方案（应用不支持改路径，做不到）。

## 前提与限制

- Windows + NTFS，云盘目录已在本机完成同步（OneDrive 的 `Files On-Demand` 占位符可用，首次读取会自动水合）。
- **符号链接权限**：未开启「开发者模式」时必须是管理员；开启后普通用户也能建。安装脚本不靠角色判断，而是在任何写操作之前做一次真实的符号链接能力预检（临时目录探针），失败即 `ABORT` 且不改动任何文件。
- 守护任务默认每 **3 分钟**跑一轮，以 **S4U**（非交互会话）注册：`powershell.exe` 是控制台程序，Interactive 会话下即使 `-WindowStyle Hidden` 也会先建窗再隐藏（这就是「闪屏」），S4U 不建窗。若 S4U 因缺「作为批处理作业登录」权限起不来，才用 `-InteractiveLaunch` 退回交互模式，代价是每次触发闪一下。
- `models.json` 内含明文 `apiKey`，放进云盘等于把密钥同步到所有绑定设备。执行前提醒用户开启两步验证，必要时先轮换密钥。
- 写入目标时会把内容规范化重写为对象结构文本；合并或取最新前均已备份到 `~\.workbuddy\sync\backup\<时间戳>\`。

## 工作流

### 1. 勘察现状

先定位 `$target`（快速开始第 1 段）。两处都没有就立即把「找不到 wordbuddy-models.json」报给用户，**不要继续后面的步骤**。再看两端实际形态与目标首字符，不要凭假设动手：

```powershell
Get-Item "$env:USERPROFILE\.workbuddy\models.json","$env:USERPROFILE\.codebuddy\models.json" -Force |
  Select-Object FullName,LinkType,Target,Length,LastWriteTime
$txt = ([IO.File]::ReadAllText($target)).TrimStart([char]0xFEFF).Trim()
"首字符=$($txt[0])  尾字符=$($txt[$txt.Length - 1])"
```

- `LinkType=SymbolicLink` 说明已同步；两端 `Length` 不同意味着内容有差异，安装时用 `-Merge` 或明确让谁胜出。
- 任一端父目录缺失不用手建：安装脚本会在建链接前自动创建（`.workbuddy` / `.codebuddy`）。
- 目标首字符 `{`（且尾字符 `}`）：已是对象结构；首字符 `[`：裸数组，转步骤 2。

### 2. 结构归一：发现即改

**容器固定统一为对象结构 `{"models":[...]}`。** 勘察时发现云盘目标不是这个结构（典型是裸数组 `[...]`）不要只写进报告等确认，直接归一，这是本技能的既定动作：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\scripts\normalize_models_json.ps1"
```

- 省略 `-Path` 自动按 `%USERPROFILE%\OneDrive` → `D:\OneDrive` 定位；两处都没有时输出「找不到 wordbuddy-models.json」并以非零码退出。要钉死某个文件时再加 `-Path`。
- 已是对象结构：原样不动，连字节都不改；拿不准先加 `-DryRun` 只探测。
- 裸数组：包成 `{"models":[...]}`，写前备份到 `~\.workbuddy\sync\backup\<时间戳>\`，写后回读校验 `models` 键与条目数，失败自动还原；不改任何模型字段、不打印 apiKey；日志在 `~\.workbuddy\sync\normalize.log`。
- 根对象缺 `models` 数组、`models` 为 null、数组为空或 JSON 非法：脚本 `ABORT` 不改动，转人工判断。
- 实现要点：按首字符区分 `{` / `[`；解析统一 `ConvertFrom-Json -InputObject ... -ErrorAction Stop`，不要用管道写法 `@($text | ConvertFrom-Json)`（整个数组会被包成 1 个元素、内容套两层）；`$null` 被 `@()` 包起来也算 1 个元素，解析后必须先显式判空。

### 3. 选定目标文件

默认沿用云盘已有的 `wordbuddy-models.json`（`$target`），**不要**为每个客户端各建目标文件，也不要在候选目录之外新建一份。确需全新搭建时先问清用户落在 `%USERPROFILE%\OneDrive` 还是 `D:\OneDrive`，写好后回到步骤 2 归一。

```json
{ "models": [ { "id": "...", "name": "...", "apiKey": "...", "...": "..." } ] }
```

### 4. 管理员安装

把快速开始第 3 条命令交给用户在**管理员终端**执行。`-TargetPath` 省略即自动定位并打印 `TARGET 自动定位 ...`；两处都找不到时先打「找不到 wordbuddy-models.json：已查 …」再退出，**不会**建链接、不会注册任务。确实要指向别处才显式加 `-TargetPath '<完整路径>'`。

- **必须用 `-Command` + `@(...)` + 单引号，不要用 `-File` 传多个路径**：`powershell -File script.ps1 -LinkPath "a","b"` 会把两条路径当成**一个带字面引号的字符串**（实测 `[string[]]` 的 Count=1），随后 `GetFullPath` 抛「路径中具有非法字符」。该异常发生在参数解析阶段，早于所有写操作，不会改动文件。`-Command` 形态还必须带 `-ExecutionPolicy Bypass`。
- 脚本顺序固定：**权限门槛（符号链接能力预检）→ 链接预检 → 备份 → 内容归一 → 建链接 → 写配置 → 注册守护 → 验收**。权限门槛在任何目录创建/日志/备份之前完成，失败直接 `ABORT` 且不改动任何文件。
- 后续步骤失败**不做全量回滚**：只对被替换的单个本地链接尽力回滚，云盘目标与配置可能已写入；日志以 `PARTIAL failed=N` 标注并以非零码退出。退出码：`0` 成功、`1` 找不到目标或缺辅助脚本、`2` 符号链接预检失败、`4` 无可用内容或写目标失败、`5` 部分成功。
- 其他开关：`-SkipTask` 只建链接不注册任务；`-SyncDir` 改默认 `~\.workbuddy\sync`；`-TaskName` 自定义任务名（写入配置）；`-KeepSnapshots` 快照保留数（默认 10）。

### 5. 验收（五条都要过，缺一即失败）

```powershell
# 1. 两端链接形态
Get-Item "$env:USERPROFILE\.workbuddy\models.json","$env:USERPROFILE\.codebuddy\models.json" -Force | Select-Object FullName,LinkType,Target
# 2. 两端与目标 SHA256（三条哈希必须完全相同）
Get-FileHash "$env:USERPROFILE\.workbuddy\models.json","$env:USERPROFILE\.codebuddy\models.json",$target -Algorithm SHA256 | Select-Object Path,Hash
# 3. 触发守护并检查心跳
Start-ScheduledTask -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard; Start-Sleep 6
Get-Content "$env:USERPROFILE\.workbuddy\sync\guard.log" -Tail 3 -Encoding UTF8
# 4. 任务 LastTaskResult
(Get-ScheduledTaskInfo -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard).LastTaskResult
# 5. 任务指向的脚本是否仍然存在（技能目录改过名就这里露馅）
(Get-ScheduledTask -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard).Actions.Arguments
```

期望：两端 `LinkType=SymbolicLink` 且指向 `$target`；三处 SHA256 相同；日志出现 `HEARTBEAT 链接正常 N/N`；`LastTaskResult=0`；`Actions.Arguments` 里的 `-File` 路径确实存在；`LogonType=S4U`（不是 S4U 就会每次闪窗）。

- **日志与退出码必须同时满足**：本轮 `guard.log` 中没有任何 `ERROR` / `STRUCT FAILED` / `STRUCT ERROR` / `GUARD FAILED`，并且 `LastTaskResult=0`。任何链接错误、结构失败、修复异常都会让守护 `exit 1`，只看日志或只看退出码都不够。
- `LastTaskResult` 必须用 `Get-ScheduledTaskInfo` 单独取：`Get-ScheduledTask | Select ...` 在表格宽列下可能把它截断显示为空。
- 任务记的是**注册那一刻的绝对路径**：技能目录改名或搬家后任务每次秒失败（`guard.log` 停更、`LastTaskResult` 非 0，但状态仍显示 `Ready`）。用管理员重跑步骤 4 命令覆盖同名任务（`Register-ScheduledTask -Force`，不会多出第二个）。
- 日志出现 `HEARTBEAT 链接正常 0/0` 表示配置的 `links` 为空或配置损坏（同时 `exit 1`），不是瞬态；检查 `sync-config.json` 并重装。

### 6. 验证自愈（可选但强烈建议）

**6.1 断链自愈**：把一端变回实体文件并刷新时间，触发任务后日志应出现 `BROKEN → PUSH/PULL → RELINKED`，路径恢复 `SymbolicLink`：

```powershell
$p="$env:USERPROFILE\.workbuddy\models.json"; $t=$target
[IO.File]::Delete($p); Copy-Item $t $p -Force; (Get-Item $p -Force).LastWriteTime = Get-Date
Start-ScheduledTask -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard; Start-Sleep 6
Get-Content "$env:USERPROFILE\.workbuddy\sync\guard.log" -Tail 4 -Encoding UTF8
```

**6.2 结构合规自愈**：守护每轮在链接检查之后复检目标容器：首字符 `{` 且尾字符 `}` 且存在 `models` 数组才合规；是裸数组就当场包成 `{"models":[...]}`——改前存快照到 `backup\<时间戳>-structure\`，改后用共享校验函数复核，不合规立刻还原。判定走文本级检查，不解析 JSON，密钥读入内存但不打印、不写日志；`{"foo":...}` 这类缺 `models` 数组的对象记为 `STRUCT ERROR`，首尾不配对记为 `STRUCT SKIP`（疑似写到一半，下轮重试）。

发现首字符是 `[` 时不等下一轮，直接跑步骤 2 的 `normalize_models_json.ps1`，改完复读首字符并看 `guard.log` 最近几行：出现 `STRUCT 数组 -> 对象结构，已归一（快照 …）` 说明守护也修过；出现 `STRUCT SKIP 首尾不是 [ ]` 说明读到写入未完成的半截文件，等应用写完再复查，别抢写。结构快照在 `~\.workbuddy\sync\backup\<时间戳>-structure\`，可直接回滚。

### 7. 运维与卸载

- **日常**：看 `guard.log` 的心跳与 `PRUNE`；守护产生的快照目录（`yyyyMMdd-HHmmss-<应用名>` / `-structure`）只保留最近 10 个（`keepSnapshots`），安装时创建的 `<时间戳>` 快照不参与自动清理；日志超过 256KB 自动裁剪为最近 300 行。
- **换设备**：在新机器重复步骤 1–4，云盘里已有目标文件，脚本直接复用。
- **卸载**（管理员终端运行 `scripts\uninstall_models_sync.ps1`，可带 `-ConfigPath` / `-TaskName` / `-KeepBackup`）：从配置读取 `taskName` 后先停再注销任务 → 把每端从目标复制还原为独立实体文件并比对哈希 → 校验每个路径无重解析点残留 → 清理本地 `sync-config.json` / `guard.log` / `install-result.log` / `normalize.log` / `backup\`（`-KeepBackup` 保留 `backup\`），全过程写入 `uninstall-result.log` 作为审计记录并保留。云盘目标文件按既定规则保留。删除均为**永久删除，不走回收站**，脚本也没有 `-WhatIf` / `-Confirm`。
- **非管理员且任务仍存在时，卸载在任何改动之前中止**：明确报 `TASK 未删除` 并以非零码退出，不计为成功；否则留下的计划任务会继续每 3 分钟运行并指向已删除的配置。请改用管理员终端重跑。

## 脚本说明

| 脚本 | 作用 | 关键参数 |
|---|---|---|
| `scripts/install_models_sync.ps1` | 预检 → 备份 → 归一 → 建链接（自动建缺失父目录）→ 写配置 → 注册每 3 分钟 S4U 守护 → 验收 | `-LinkPath`（必填，多个）、`-TargetPath`（省略自动定位）、`-Merge`、`-SyncDir`、`-TaskName`、`-SkipTask`、`-InteractiveLaunch`、`-KeepSnapshots` |
| `scripts/normalize_models_json.ps1` | 把目标文件归一为 `{"models":[...]}`；已是对象结构则不动 | `-Path`（省略自动定位）、`-DryRun`、`-SyncDir` |
| `scripts/models_link_guard.ps1` | 断链自愈（整文件按时间戳 LWW，不按条目合并；重建失败回滚本地实体文件）、结构合规自愈、快照限量、日志裁剪、心跳；有错误时 `exit 1` | `-ConfigPath`（默认 `~\.workbuddy\sync\sync-config.json`） |
| `scripts/uninstall_models_sync.ps1` | 停任务注销、链接还原为实体文件、残留校验、清理本地配置/日志/快照，落盘卸载日志 | `-ConfigPath`、`-TaskName`（覆盖配置值）、`-KeepBackup`（保留 `backup\`） |
| `scripts/sync_helpers.ps1` | 四个脚本共用的结构校验、重解析点（含悬空链接）判断/删除、`keepSnapshots` 与任务名解析 | 由脚本 dot-source，无需直接调用 |

安装脚本写入 `sync-config.json` 的字段：`version / taskName / guardPath / syncDir / target / links / backupRoot / logPath / keepSnapshots`。守护与卸载只读这份配置，换路径不用改脚本；`taskName` 由安装写入、卸载读取，旧配置缺该键时卸载会自动写回完成迁移。四个 `.ps1` 必须 **UTF-8 带 BOM** 落盘（PowerShell 5.1 会把无 BOM 的 UTF-8 中文注释当 GBK 解析而报语法错）。

## 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `GetFullPath` 报「路径中具有非法字符」 | 用了 `-File` + `-LinkPath "a","b"`，两条路径被并成一个带字面引号的字符串 | 改用 `-Command` + `-LinkPath @(...)` + 单引号；此阶段未写文件，直接重跑 |
| `ABORT 符号链接预检失败：需要管理员权限或开启开发者模式` | 未提权且未开开发者模式，或卷不支持重解析点 | 在管理员终端重跑，或开启开发者模式；预检早于任何写操作，失败时未改动文件 |
| 提示「找不到 wordbuddy-models.json」 | `%USERPROFILE%\OneDrive` 与 `D:\OneDrive` 两处都没有该文件 | 确认 OneDrive 已登录并同步完成；仍没有就问清用户要落在哪一处，**不要**换目录、自行新建或继续建链接 |
| 传了 `%USERPROFILE%` 却提示路径不存在 | `%VAR%` 在 PowerShell 不展开，被当成字面目录名 | 改用 `$env:USERPROFILE` 或 `Join-Path` |
| 链接反复变成实体文件 | 应用用「临时文件 + 重命名」写配置 | 守护每 3 分钟自愈，属预期；改周期需重新注册任务 |
| 每次触发都闪一下控制台 | 任务以 Interactive 运行（`-InteractiveLaunch` 注册），`powershell.exe` 启动瞬间必建窗 | 管理员按默认（S4U）重跑安装命令 |
| 重装后 `guard.log` 仍无心跳 | S4U 缺「作为批处理作业登录」权限，任务起不来 | 管理员重跑安装并加 `-InteractiveLaunch`：会闪窗但必定能跑 |
| `guard.log` 长时间没有心跳 | 任务被删、被禁用或权限变化 | `Get-ScheduledTask <TaskName>` 查状态并 `Start-ScheduledTask` |
| `guard.log` 停更但任务状态是 `Ready`，或满屏 `FATAL 找不到配置` | 任务 `-File` 指向旧路径（技能目录改名/搬家），或 `sync-config.json` 丢失/损坏 | 检查 `Actions.Arguments` 路径是否存在；用管理员重跑步骤 4 的安装命令重建配置并覆盖同名任务 |
| `guard.log` 出现 `HEARTBEAT 链接正常 0/0` | 配置的 `links` 为空或配置损坏 | 检查 `sync-config.json` 的 `links` 并重装 |
| 应用读不到模型 | 目标文件是裸数组等非对象结构 | 跑步骤 2 的 `normalize_models_json.ps1` 归一；仍读不到再查 apiKey 与模型 id |
| `normalize` 报 `ABORT JSON 非法…` / `ABORT 结构不合规：根对象没有 models 数组` | 前者是 JSON 本身解析失败；后者是合法 JSON 但缺 `models` 数组 | JSON 非法先修文件内容；结构不合规则人工看根键再决定，脚本不会猜着改 |
| `guard.log` 出现 `STRUCT SKIP 首尾不是 [ ]` | 读到半截文件（应用正在写） | 等下一轮（3 分钟）重试，不要抢写 |
| `guard.log` 出现 `STRUCT FAILED 写出后结构不合规，已还原` | 归一写入后校验失败，守护已回滚 | 手动跑 `normalize_models_json.ps1` 看备份与校验输出 |
| 两台设备同时改配置 | 云盘按修改时间覆盖，LWW 丢掉一边 | 改完等云盘同步完成再切设备；冲突时看云盘版本历史 |

## 交付口径

- 报告事实，不要美化：链接形态、三条 SHA256、任务状态与 `LastTaskResult`、日志原文都要给出。
- 说清目标命中的是 `%USERPROFILE%\OneDrive` 还是 `D:\OneDrive`；两处都没有时原样报「找不到 wordbuddy-models.json」。
- 做过结构归一就说明：原结构 → 对象结构、条目数、备份路径、归一后 SHA256 前 16 位；守护做过就贴 `STRUCT` 那行日志（含快照目录名）。
- 涉及删除或覆盖时先列出受影响路径、说明影响并等用户确认；脚本执行的是**永久删除，不走回收站**，也没有 `-WhatIf` / `-Confirm`。
- 配置里的 `apiKey` 是既有事实：交付时提示风险，但不要打印密钥内容。
