---
name: sync-model-config
version: 1.6.0
display_name: 同步模型配置
display_name_en: Sync Model Config
description: "把 WorkBuddy / CodeBuddy 的模型配置文件 models.json 统一成一份实体文件，放进云同步目录（OneDrive 等），并在两端固定路径 %USERPROFILE%\\.workbuddy\\models.json 与 %USERPROFILE%\\.codebuddy\\models.json 上建立符号链接，再用计划任务做断链自愈，从而让多台设备共用同一套模型清单与密钥。两端字段完全相同，容器固定统一为对象结构 {\"models\":[...]}；发现不是对象结构（裸数组等）时直接归一并先备份，守护任务每轮也会复检结构并就地归一。实体文件只在 %USERPROFILE%\\OneDrive 或 D:\\OneDrive 两处，都没有就中断并提示找不到 wordbuddy-models.json。内容差异时按修改时间取新或按 id 合并。当用户要求「同步 models.json」「模型配置跨设备同步」「把模型配置放到 OneDrive」「两个客户端共用一套模型」「配置链接断了自动修复」，或在新设备上复现同一套模型配置时使用。"
description_en: "Unify the WorkBuddy / CodeBuddy models.json into one real file inside a cloud-synced folder (OneDrive etc.), symlink the two fixed config paths %USERPROFILE%\\.workbuddy\\models.json and %USERPROFILE%\\.codebuddy\\models.json to it, and register a scheduled task that heals broken links, so every device shares one model catalog and key set. The two clients share identical fields and both use the object container {\"models\":[...]}; a bare array is normalized proactively, with a backup first, and the guard task re-checks the container on every run and wraps it in place. The entity file lives only in %USERPROFILE%\\OneDrive or D:\\OneDrive — if absent from both, stop and report that wordbuddy-models.json was not found. Resolves content divergence by newest-wins or merge-by-id. Use when asked to sync models.json, share model config across devices, put model config into OneDrive, make two clients share one catalog, auto-repair broken config links, or reproduce the same model setup on a new machine."
agent_created: true
---

# 同步模型配置

## 用途

把「每个客户端各存一份 `models.json`」变成「云盘里一份实体文件 + 每个客户端一个符号链接」，让模型清单、上下文窗口、apiKey 在多台设备之间只有一份真相。

两端要链接的路径在这个技能里是**固定的**，不需要每次向用户确认：

- WorkBuddy：`%USERPROFILE%\.workbuddy\models.json`
- CodeBuddy：`%USERPROFILE%\.codebuddy\models.json`

这套方案能成立，靠三个已经验证过的事实（见 `references/design-notes.md`）：

1. WorkBuddy 与 CodeBuddy 的 `models.json` **字段完全相同**，容器也**固定统一为对象结构** `{"models":[...]}`——两端都能直接读，不存在「哪个客户端要裸数组」的分歧，所以一份对象结构的文件可以同时服务两边。
2. OneDrive 与用户配置目录常常不在同一盘符，**跨盘只能符号链接**：目录联接（Junction）只能指向目录，硬链接不能跨卷。
3. 应用若用「临时文件 + 重命名」的方式写配置，会把符号链接顶替成实体文件，**必须有守护任务自愈**。

## 固定路径

本技能只服务这两个位置，`-LinkPath` 永远传这两个值，顺序不影响结果：

| 端 | 配置路径 | 链接后应当是什么 |
|---|---|---|
| WorkBuddy | `%USERPROFILE%\.workbuddy\models.json` | 指向云盘实体文件的符号链接 |
| CodeBuddy | `%USERPROFILE%\.codebuddy\models.json` | 指向云盘实体文件的符号链接 |

`%USERPROFILE%` 是当前用户目录（如 `C:\Users\smile`）。**下文的 PowerShell 命令一律写成 `$env:USERPROFILE\.workbuddy\models.json` 这类形式**，因为 `%VAR%` 只在 cmd 里展开，在 PowerShell 里会原样当成字面路径。

脚本带有**默认路径**（云盘两个候选目录、默认 `SyncDir`、`sync-config.json` 位置、默认任务名），并非完全无硬编码路径；但这些默认值都可以用 `-TargetPath` / `-SyncDir` / `-ConfigPath` / `-TaskName` 覆盖。链接清单由 `sync-config.json` 承载；这里写死的是「默认该传哪两个路径」，真要换路径用新的 `-LinkPath` 重装一次即可。

### 云盘目录与目标文件

实体文件 `wordbuddy-models.json` 只在下面这两处，按顺序找，找到即用。文件名是**历史兼容名，非笔误**，两端与脚本常量都沿用这个拼写：

| 顺序 | 目录 |
|---|---|
| 1 | `%USERPROFILE%\OneDrive` |
| 2 | `D:\OneDrive` |

**两处都没有该文件就直接中断**：不新建、不换目录、不去猜别的云盘路径或其它盘符，原样报「找不到 wordbuddy-models.json」，并列出已查的这两个位置。脚本与命令都按这条规则执行——`-Path` / `-TargetPath` 省略即自动定位，定位失败以非零码退出，不会继续建链接或写文件。

```powershell
$target = @((Join-Path $env:USERPROFILE 'OneDrive'),'D:\OneDrive') |
  ForEach-Object { Join-Path $_ 'wordbuddy-models.json' } |
  Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $target) { throw '找不到 wordbuddy-models.json（已查 %USERPROFILE%\OneDrive 与 D:\OneDrive）' }
$target
```

定位结果要在交付时说明：命中的是 `%USERPROFILE%\OneDrive` 还是 `D:\OneDrive`。

## 何时使用

- 用户要求「同步 models.json」「让模型配置跨设备一致」「把模型配置放进 OneDrive」「两个客户端共用一套模型」。
- 换新机器，需要复现同一套模型清单与密钥。
- 链接断了、配置两边不一致，需要排查或修复。
- 需要卸载这套链接、恢复成两份独立配置文件。

**不适用**：只想备份、不需要实时一致（直接复制即可）；配置目录位于非 NTFS 卷；需要不改动应用读取路径的纯云端方案（应用不支持改路径，做不到）。

## 前提与限制

- Windows + NTFS，且云盘目录已在本机完成同步（OneDrive 的 `Files On-Demand` 占位符可用，首次读取会自动水合）。
- **创建符号链接需要相应权限**：未开启「开发者模式」时必须是管理员；开启后普通用户也能建。安装脚本不靠角色判断，而是在任何写操作之前做一次真实的符号链接能力预检，失败即中止且不改动文件。
- 提权必须由用户自己在管理员终端完成：**不要尝试用 `Start-Process -Verb RunAs` 代跑**，安全策略会拦截；应把命令交给用户执行。
- 两端若原本内容不同，统一后只有一份生效。先用 `-Merge`（按 `id` 求并集）或接受「最新文件胜出」，脚本会先备份。
- 容器没有选择余地：两端都固定用对象结构 `{"models":[...]}`。遇到裸数组就按步骤 2 直接归一，不需要征询。
- 云盘目录只认 `%USERPROFILE%\OneDrive` 与 `D:\OneDrive` 两处。两处都没有 `wordbuddy-models.json` 就中断，不新建、不换目录。
- 守护任务默认每 **3 分钟**跑一轮，以 **S4U**（非交互会话）注册——powershell.exe 是控制台程序，Interactive 会话下即使 `-WindowStyle Hidden` 也会先建窗再隐藏，这就是「闪屏」的来源；S4U 压根不建窗。若 S4U 因权限起不来，才用 `-InteractiveLaunch` 退回交互模式，代价是每次触发闪一下。
- `models.json` 内含明文 `apiKey`，放进云盘等于把密钥同步到所有绑定设备。执行前提醒用户开启两步验证，必要时先轮换密钥。

## 工作流

### 1. 勘察现状

先定位云盘目标。两个候选目录都没有就直接中断，把「找不到 wordbuddy-models.json」报给用户，**不要继续后面的步骤**：

```powershell
$target = @((Join-Path $env:USERPROFILE 'OneDrive'),'D:\OneDrive') |
  ForEach-Object { Join-Path $_ 'wordbuddy-models.json' } |
  Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $target) { throw '找不到 wordbuddy-models.json（已查 %USERPROFILE%\OneDrive 与 D:\OneDrive）' }
$target
```

再看清两端的实际形态，不要凭假设动手：

```powershell
Get-Item "$env:USERPROFILE\.workbuddy\models.json","$env:USERPROFILE\.codebuddy\models.json" -Force |
  Select-Object FullName,LinkType,Target,Length,LastWriteTime
```

判断要点：`LinkType=SymbolicLink` 说明已同步过；两边 `Length` 不同意味着内容有差异，安装时要用 `-Merge` 或明确谁胜出。任一端路径不存在时，先建父目录（`.workbuddy` / `.codebuddy`），否则建链接会失败。

顺便看一眼目标文件的首字符：`{` 说明已是对象结构，`[` 说明是裸数组、需要归一。

### 2. 结构归一：发现即改

**两端的 `models.json` 字段完全相同，容器固定统一为对象结构 `{"models":[...]}`。** 勘察时只要发现云盘目标（`wordbuddy-models.json`）不是这个结构——典型是裸数组 `[...]`——不要只写进报告等用户确认，直接改过来，这是本技能的既定动作：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<SKILL_DIR>\scripts\normalize_models_json.ps1"
```

省略 `-Path` 即按 `%USERPROFILE%\OneDrive` → `D:\OneDrive` 顺序自动定位；两处都没有该文件时脚本输出「找不到 wordbuddy-models.json」并以非零码退出。要钉死某个文件时再显式加 `-Path`。

- 已是对象结构：原样不动，连字节都不改；拿不准时先加 `-DryRun` 只探测。
- 裸数组：包成 `{"models":[...]}`，写前备份到 `~\.workbuddy\sync\backup\<时间戳>\`，写后回读校验 `models` 键与条目数，失败自动还原。
- 根对象没有 `models` 键、或数组为空：脚本 `ABORT` 不改动，转人工判断——这种文件不该猜。
- 全过程不改任何模型字段，不打印 apiKey；日志落在 `~\.workbuddy\sync\normalize.log`。

脚本按**首字符**（`{` / `[`）区分对象与裸数组；JSON 解析统一用 `-ErrorAction Stop` + try/catch，非法 JSON 报「JSON 非法」，合法但缺 `models` 数组报「结构不合规」。实测 `ConvertFrom-Json -InputObject '[{"id":"a"}]'` 返回的是数组，`-is [Array]` 为真；真正会多包一层的是管道写法 **`@($text | ConvertFrom-Json)`**——它把整个数组当成一个元素，条目数变 1、内容被套成两层数组，所以不要用它取数组。另一个坑是 `$null` 被 `@()` 包起来会算成 1 个元素，解析后必须先显式判空。

### 3. 选定目标文件

默认沿用云盘里已有的 `wordbuddy-models.json`——位置由步骤 1 的 `$target` 决定，不再另选。**不要**为每个客户端建各自的目标文件，也不要在两个候选目录之外新建一份。

目标文件必须是对象结构（不是就先跑步骤 2 归一）：

```json
{ "models": [ { "id": "...", "name": "...", "apiKey": "...", "...": "..." } ] }
```

两个候选目录都没有该文件时，按既定规则中断；确需全新搭建，先问清用户要落在 `%USERPROFILE%\OneDrive` 还是 `D:\OneDrive`，写好后回到步骤 2 归一，再继续。

### 4. 提权安装

把下面命令交给用户在**管理员终端**执行。`-TargetPath` 不传即自动定位，命中的是哪个候选目录会在输出里打出来：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "& '<SKILL_DIR>\scripts\install_models_sync.ps1' -LinkPath @((Join-Path $env:USERPROFILE '.workbuddy\models.json'),(Join-Path $env:USERPROFILE '.codebuddy\models.json')) -Merge"
```

两处都找不到 `wordbuddy-models.json` 时，脚本先打「找不到 wordbuddy-models.json：已查 …」再退出，**不会**建链接、不会注册任务。确实要指向别处时才显式加 `-TargetPath '<完整路径>'`。

展开后等价于 `-LinkPath @('C:\Users\<用户名>\.workbuddy\models.json','C:\Users\<用户名>\.codebuddy\models.json')`。用 `Join-Path` 拼路径而不是直接写 `"$env:USERPROFILE\..."`，是为了整条命令里只出现单引号，不会与外层 `-Command "..."` 的双引号打架。

**必须用 `-Command` + `@(...)` + 单引号，不要用 `-File` 传多个路径。** `powershell -File script.ps1 -LinkPath "a","b"` 会把逗号分隔的两个路径当成**一个带字面引号的字符串**（实测 `[string[]]` 的 Count=1），随后 `[IO.Path]::GetFullPath` 遇到路径里的 `"` 抛出「路径中具有非法字符」。该异常发生在参数解析阶段，早于所有写操作，不会改动任何文件。另外 `-Command` 形态必须带 `-ExecutionPolicy Bypass`，否则直接 `& script.ps1` 会被执行策略拦截。

脚本执行顺序固定为「权限门槛（符号链接能力预检，支持开发者模式免提权）→ 链接预检 → 备份 → 内容归一 → 建链接 → 注册守护 → 验收」。权限门槛在任何目录创建/日志/备份之前完成，失败直接 `ABORT` 且不改动任何文件。后续步骤失败**不保证全量回滚**：只对被替换的单个本地链接做尽力回滚，云盘目标与配置可能已经写入，日志以 `PARTIAL failed=N` 明确标注部分成功状态并以非零码退出。

### 5. 验收

五条都要过，缺一条就当作失败。以下命令可直接整段执行（`$target` 沿用步骤 1 的定位结果；没设过就先跑步骤 1 的定位块）：

```powershell
# 1. 两端链接形态
Get-Item "$env:USERPROFILE\.workbuddy\models.json","$env:USERPROFILE\.codebuddy\models.json" -Force | Select-Object FullName,LinkType,Target
# 2. 两端与目标 SHA256（三条哈希必须完全相同）
Get-FileHash "$env:USERPROFILE\.workbuddy\models.json","$env:USERPROFILE\.codebuddy\models.json",$target -Algorithm SHA256 | Select-Object Path,Hash
# 3. 触发守护并检查心跳
Start-ScheduledTask -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard; Start-Sleep 6
Get-Content "$env:USERPROFILE\.workbuddy\sync\guard.log" -Tail 3 -Encoding UTF8
# 4. 任务状态与 LastTaskResult
(Get-ScheduledTaskInfo -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard).LastTaskResult
# 5. 任务指向的脚本是否仍然存在（技能目录改过名就这里露馅）
(Get-ScheduledTask -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard).Actions.Arguments
```

期望：两端 `LinkType=SymbolicLink` 且指向云盘目标、三处 `SHA256` 相同、日志出现 `HEARTBEAT 链接正常 N/N`、任务 `LastTaskResult=0`、第 5 条里的 `-File` 路径确实存在、任务 `LogonType=S4U`（不是 S4U 就会每次闪窗）。

**验收必须同时满足两条**：`guard.log` 本轮输出中**没有任何 `ERROR` / `STRUCT FAILED` / `STRUCT ERROR` / `GUARD FAILED`**，并且 `LastTaskResult=0`。守护脚本现在会在任一链接错误、结构失败或修复异常时以退出码 1 结束，因此只看 `LastTaskResult=0` 或只看日志都不够；两者缺一即按失败处理。

第 5 条别跳过：任务记的是**注册那一刻的绝对路径**。技能目录改过名、技能搬过位置，任务就会每次秒失败——`guard.log` 停更、`LastTaskResult` 非 0，但任务状态仍显示 `Ready`，看着像在跑。修法是用管理员重跑步骤 4 的命令（`Register-ScheduledTask -Force` 覆盖同名任务，不会多出第二个）。

注意：`Get-ScheduledTask ... | Select-Object TaskName,State,LastTaskResult` 在表格宽列下可能把 `LastTaskResult` 显示为空（实为列宽截断），必须用 `Get-ScheduledTaskInfo` 单独取值才能看到真实的 `0`。日志出现 `HEARTBEAT 链接正常 0/0` 表示**配置的 `links` 是空的或配置已损坏**，不是「注册瞬间的瞬态」；守护会同时置失败退出码，需要检查 `sync-config.json` 的 `links` 并重装。

### 6. 验证自愈（可选但强烈建议）

两件事一起验：链接断了接不接得回去，目标文件结构跑偏了改不改得回来。

**6.1 断链自愈**

```powershell
$p="$env:USERPROFILE\.workbuddy\models.json"; $t=$target
[IO.File]::Delete($p); Copy-Item $t $p -Force; (Get-Item $p -Force).LastWriteTime = Get-Date
Start-ScheduledTask -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard; Start-Sleep 6
Get-Content "$env:USERPROFILE\.workbuddy\sync\guard.log" -Tail 4 -Encoding UTF8
```

日志应依次出现 `BROKEN → PUSH/PULL → RELINKED`，且路径重新变回 `SymbolicLink`。

**6.2 结构合规自愈**

守护每轮都会复检 `wordbuddy-models.json` 的容器：首字符 `{` 且尾字符 `}` 且存在 `models` 数组才合规；是 `[`（裸数组）就当场包成 `{"models":[...]}`——改前把原文件存进快照目录，改后用与 `normalize_models_json.ps1` 相同的校验函数复核，不合规立刻还原。判定用文本级检查（首尾字符 + `models` 键正则），不解析 JSON，密钥读入内存但不打印、不写日志（这是 `STRUCT` 系列的日志来源）。`{"foo":...}` 这类对象因缺 `models` 数组会被记为 `STRUCT ERROR`。

先确认当前结构：

```powershell
$txt = ([IO.File]::ReadAllText($target)).TrimStart([char]0xFEFF).Trim()
"首字符=$($txt[0])  尾字符=$($txt[$txt.Length - 1])"
```

期望 `首字符={  尾字符=}`。若首字符变成 `[`，说明结构跑偏，**发现即改**，不用等下一轮守护：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<SKILL_DIR>\scripts\normalize_models_json.ps1"
```

改完复读一次首字符，并看 `guard.log` 最近几行：出现 `STRUCT 数组 -> 对象结构，已归一（快照 …）` 说明守护也修过；出现 `STRUCT SKIP 首尾不是 [ ]` 说明读到的是写入未完成的半截文件，等应用写完再复查，别抢写。结构自愈出的快照在 `~\.workbuddy\sync\backup\<时间戳>-structure\`，可直接回滚。

### 7. 运维与卸载

- 日常：看 `guard.log` 的心跳与 `PRUNE` 记录；快照目录自动只留最近 10 个。
- 换设备：在新机器上重复步骤 1–4，云盘里已有目标文件，脚本会直接复用。
- 卸载：管理员运行 `scripts\uninstall_models_sync.ps1 -ConfigPath "<config>"`，先停任务再删除（任务名从配置读取），把实体内容还原成两份独立文件（`%USERPROFILE%\.workbuddy\models.json` 与 `%USERPROFILE%\.codebuddy\models.json`），校验无链接残留，然后清理本地 `sync-config.json` / `guard.log` / `install-result.log` / `backup\`。云盘目标文件按既定规则保留。全过程写入 `uninstall-result.log` 作为审计记录。非管理员运行会明确报「TASK 未删除」且以非零码退出，不计为成功。需要保留快照时加 `-KeepBackup`。删除均为永久删除，不走回收站。

## 脚本说明

| 脚本 | 作用 | 关键参数 |
|---|---|---|
| `scripts/install_models_sync.ps1` | 建链接 + 注册守护任务（每 3 分钟、S4U 无窗口） | `-LinkPath`（必填，多个）、`-TargetPath`（可省略，省略则自动定位）、`-Merge`、`-SyncDir`、`-TaskName`、`-SkipTask`、`-InteractiveLaunch` |
| `scripts/normalize_models_json.ps1` | 把目标文件归一为对象结构 `{"models":[...]}`；已是对象结构则不动 | `-Path`（可省略，省略则自动定位）、`-DryRun`、`-SyncDir` |
| `scripts/models_link_guard.ps1` | 断链自愈、**整文件按时间戳 LWW 覆盖（不按条目合并）**、结构合规自愈、快照限量、心跳；有错误时退出码 1 | `-ConfigPath`（默认 `~\.workbuddy\sync\sync-config.json`） |
| `scripts/uninstall_models_sync.ps1` | 停任务并删除、链接还原为实体文件、残留校验、清理本地配置/日志/快照，落盘卸载日志 | `-ConfigPath`、`-TaskName`（覆盖配置值）、`-KeepBackup`（保留 `backup\`） |
| `scripts/sync_helpers.ps1` | 四个脚本共用的结构校验、重解析点（含悬空链接）判断/删除、keepSnapshots 与任务名解析 | 由脚本 dot-source，无需直接调用 |

安装脚本会把 `version / taskName / guardPath / syncDir / target / links / backupRoot / logPath / keepSnapshots` 写进 `sync-config.json`，守护与卸载都只读这个配置，因此换路径不用改脚本；`taskName` 由安装写入、卸载读取，旧配置缺该键时卸载会自动写回完成迁移。

## 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `使用"1"个参数调用"GetFullPath"时发生异常:"路径中具有非法字符"`（`install_models_sync.ps1` 的 `$target`/`$links` GetFullPath 赋值处，当前第 83–84 行） | 用了 `-File` + `-LinkPath "a","b"`，两个路径被合并成一个带字面引号的字符串 | 改用 `-Command` + `-LinkPath @(...)` + 单引号；此阶段尚未写文件，可直接重跑 |
| `ABORT 符号链接预检失败` | 卷不支持重解析点 / 策略限制 | 换 NTFS 本地盘；确认不是网络盘 |
| 提示「找不到 wordbuddy-models.json」 | `%USERPROFILE%\OneDrive` 与 `D:\OneDrive` 两处都没有该文件 | 确认 OneDrive 已登录并同步完成；仍没有就先问清用户要落在哪一处，**不要**换目录、不要自行新建、不要继续建链接 |
| `ABORT 符号链接预检失败：需要管理员权限或开启开发者模式` | 未提权且未开开发者模式，或卷不支持重解析点 | 在管理员终端重跑；或开启开发者模式后免提权。预检在任何写操作之前，失败时未改动文件 |
| 传了 `%USERPROFILE%` 却提示路径不存在 | `%VAR%` 在 PowerShell 里不展开，被当成字面目录名 | 改用 `$env:USERPROFILE` 或 `Join-Path $env:USERPROFILE '...'` |
| 链接反复变成实体文件 | 应用用临时文件+重命名写配置 | 守护任务每 3 分钟自愈，属预期；改周期要重新注册任务 |
| 每次触发都闪一下控制台 | 任务以 Interactive 会话运行（`-InteractiveLaunch` 注册的），powershell.exe 启动瞬间必建窗 | 用管理员按默认（S4U）重跑安装命令；S4U 在非交互会话执行，不建窗 |
| 重装后 `guard.log` 仍无心跳 | S4U 缺「作为批处理作业登录」权限，任务起不来 | 用管理员重跑安装并加 `-InteractiveLaunch`：会闪窗但必定能跑 |
| 应用读不到模型 | 目标文件是裸数组等非对象结构，与预期的 `{"models":[...]}` 不一致 | 跑步骤 2 的 `normalize_models_json.ps1 -Path <目标>` 归一；仍读不到再查 apiKey 与模型 id |
| `normalize_models_json.ps1` 报 `ABORT JSON 非法…` / `ABORT 结构不合规：根对象没有 models 数组` | 前者是 JSON 本身解析失败，后者是合法 JSON 但缺 `models` 数组 | JSON 非法先修文件内容；结构不合规则人工看一眼根键再决定，脚本不会猜着改 |
| `guard.log` 出现 `STRUCT SKIP 首尾不是 [ ]` | 读到半截文件（应用正在写） | 等下一轮（3 分钟）自动重试；不要抢写 |
| `guard.log` 出现 `STRUCT FAILED 写出后结构不合规，已还原` | 归一写入失败，守护已回滚 | 手动跑 `normalize_models_json.ps1` 并看它的备份与校验输出 |
| `guard.log` 长时间没有心跳 | 任务没在跑（被删/被禁用/权限变了） | `Get-ScheduledTask <TaskName>` 查状态并 `Start-ScheduledTask` |
| `guard.log` 停更但任务状态是 `Ready` | 任务里的 `-File` 指向旧路径（技能目录改过名/搬过位置），每次秒失败 | 用管理员重跑步骤 4 的安装命令覆盖同名任务；先看 `Actions.Arguments` 里的路径是否存在 |
| 两台设备同时改配置 | 云盘按修改时间覆盖，LWW 丢一边 | 改完等云盘同步完成再切设备；冲突时看云盘版本历史 |

## 交付口径

- 报告事实，不要美化：链接形态、哈希、任务状态、日志原文都要给出。
- 说清目标文件命中的是哪个候选目录（`%USERPROFILE%\OneDrive` 还是 `D:\OneDrive`），两处都没有时原样报「找不到 wordbuddy-models.json」。
- 做过结构归一就说明：原结构 → 对象结构、条目数、备份路径、归一后 SHA256 前 16 位；守护做过就贴 `STRUCT` 那行日志（含快照目录名）。
- 涉及删除或覆盖时，先列出受影响路径、说明影响并等用户确认；脚本执行的是**永久删除，不走回收站**，也没有内置 `-WhatIf` / `-Confirm`，需要回收站能力时请在脚本外用你自己的方式备份。
- 密钥出现在配置里是既有事实，交付时提示风险但不要打印密钥内容。
- PowerShell 5.1 读取无 BOM 的 UTF-8 脚本会把中文注释当 GBK 解析而报语法错，脚本必须带 BOM 落盘。
