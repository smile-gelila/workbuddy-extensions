---
name: sync-model-config
version: 1.7.1
display_name: 同步模型配置
display_name_en: Sync Model Config
description: "把 WorkBuddy / CodeBuddy 的 models.json 统一为云盘里的实体文件 wordbuddy-models.json，并把 %USERPROFILE%\\.workbuddy\\models.json 与 %USERPROFILE%\\.codebuddy\\models.json 建成指向它的符号链接；每 3 分钟一轮的 S4U 无窗口守护任务自动修复断链与对象结构偏差。自动定位只按序查 %USERPROFILE%\\OneDrive 与 D:\\OneDrive，两处都没有且未显式指定路径时中断并提示找不到 wordbuddy-models.json；容器固定为对象结构 {\"models\":[...]}，裸数组先备份再归一；内容按修改时间最新胜出或按 id（缺省用 name）合并，支持卸载还原为独立文件。当用户要求同步 models.json、跨设备共用模型配置、把配置放进 OneDrive、修复断链、或在新机器复现同一套模型配置时使用。"
description_en: "Unify WorkBuddy / CodeBuddy models.json into one cloud file wordbuddy-models.json and symlink %USERPROFILE%\\.workbuddy\\models.json and %USERPROFILE%\\.codebuddy\\models.json to it, with a 3-minute windowless S4U guard task that repairs broken links and restores the {\"models\":[...]} container. Auto-discovery only checks %USERPROFILE%\\OneDrive then D:\\OneDrive; when neither has the file and no explicit path is given, stop with a not-found error. Bare arrays are backed up and normalized; divergence resolves by newest mtime or merge by id (falling back to name); uninstalling restores standalone files. Use when asked to sync models.json, share model config across devices, put model config into OneDrive, repair broken links, or reproduce the same model setup on a new machine."
examples_zh:
  - "把 WorkBuddy 和 CodeBuddy 的 models.json 同步到 OneDrive，先看看现在是什么状态"
  - "models.json 的链接又断了，帮我检查并恢复"
  - "在新电脑上复用同一套模型配置"
examples_en:
  - "Sync WorkBuddy and CodeBuddy models.json into OneDrive — inspect current state first"
  - "The models.json links broke again; check and repair them"
  - "Reuse the same model setup on a new machine"
agent_created: true
---

# 同步模型配置

把「WorkBuddy 与 CodeBuddy 各存一份 `models.json`」变成「云盘里一份实体文件 `wordbuddy-models.json` + 两端各一个符号链接」，让模型清单、上下文窗口与 `apiKey` 跨设备只有一份真相。方案依据、字段实测与设计取舍见 `references/design-notes.md`。

## 核心规则

1. **默认固定两端**：`%USERPROFILE%\.workbuddy\models.json` 与 `%USERPROFILE%\.codebuddy\models.json` 指向同一个云盘目标；脚本的 `-LinkPath` 接受任意一个或多个路径，本技能默认只安装这两个。
2. **自动定位只认两处**：按 `%USERPROFILE%\OneDrive` → `D:\OneDrive` 的顺序查找 `wordbuddy-models.json`，找到即用。两处都没有且没有显式传路径时，报「找不到 wordbuddy-models.json」并中断，不新建、不换目录、不搜索其它盘符；确需其它位置必须由用户显式给出完整路径（安装 `-TargetPath`、归一 `-Path`）。
3. **容器固定为对象结构**：两端字段相同，统一为 `{"models":[...]}`；发现裸数组 `[...]` 先备份再归一，安装与守护都会把内容收敛到这个容器。
4. **守护自动兜底**：默认注册每 3 分钟一轮的 S4U 无窗口计划任务，修复断链（整文件按修改时间 LWW，不按条目合并）并复检目标结构；任何失败都以 `exit 1` 反映到 `LastTaskResult`。

> **执行约定**：`$SKILL_DIR` 指本技能目录，通常为 `%USERPROFILE%\.workbuddy\skills\sync-model-config`；PowerShell 里统一用 `$env:USERPROFILE`（`%USERPROFILE%` 只在 cmd 展开，PowerShell 会当成字面路径）。
>
> ```powershell
> $SKILL_DIR = "$env:USERPROFILE\.workbuddy\skills\sync-model-config"
> ```
>
> 安装（建链接、注册任务）与卸载默认交给用户在**管理员终端**执行；具体例外见「前提与限制」。不要尝试用 `Start-Process -Verb RunAs` 代跑（会被安全策略拦截），把命令交给用户执行。

## 快速开始

```powershell
$SKILL_DIR = "$env:USERPROFILE\.workbuddy\skills\sync-model-config"

# 1. 定位云盘目标（自动查两处；都没有会直接抛错中断）
$target = @((Join-Path $env:USERPROFILE 'OneDrive'),'D:\OneDrive') |
  ForEach-Object { Join-Path $_ 'wordbuddy-models.json' } |
  Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $target) { throw '找不到 wordbuddy-models.json（已查 %USERPROFILE%\OneDrive 与 D:\OneDrive）' }

# 2. 结构归一（已是对象结构则不改目标；-DryRun 只探测）
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\scripts\normalize_models_json.ps1"

# 3. 管理员终端执行：安装并注册守护（省略 -TargetPath 自动定位；-Merge 按 id/name 求并集）
powershell -NoProfile -ExecutionPolicy Bypass -Command "& '$SKILL_DIR\scripts\install_models_sync.ps1' -LinkPath @((Join-Path $env:USERPROFILE '.workbuddy\models.json'),(Join-Path $env:USERPROFILE '.codebuddy\models.json')) -Merge"

# 4. 管理员终端执行：卸载并还原为独立文件（任务名默认从配置读取）
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\scripts\uninstall_models_sync.ps1"
```

`-Merge` 按模型标识求并集：优先 `id`，为空时用 `name`，两者都为空的条目忽略；来源按修改时间从新到旧遍历，同一标识取最先遇到（即最新）的一份，不同标识全保留。不加 `-Merge` 时只采用修改时间最新的那一份来源。两种方式都会先备份现存文件，再把统一内容规范化写回目标。

## 何时使用

- 用户要求「同步 models.json」「让模型配置跨设备一致」「把模型配置放进 OneDrive」「两个客户端共用一套模型」。
- 换新机器，复现同一套模型清单与密钥。
- 链接断了、配置两边不一致、目标结构跑偏，需要排查或修复。
- 需要卸载这套链接、把配置恢复成两份独立文件。

**不适用**：只想备份、不需要实时一致（直接复制即可）；链接所在卷不支持符号链接；想要不改动应用读取路径的纯云端方案（应用不支持改路径，做不到）。

## 前提与限制

- **环境**：Windows + PowerShell（5.1 及以上）；链接所在卷需支持符号链接（NTFS 可靠支持，网络盘 / exFAT / 部分虚拟盘不保证）。云盘目录已在本机同步；OneDrive Files On-Demand 占位符在线时可自动水合，离线读取可能失败。安装预检只在系统临时目录探测符号链接能力，不代表链接所在卷一定可用，实际建链失败会记入 `PARTIAL`。
- **权限**：
  - 安装脚本不硬判管理员角色，而是在任何目录创建 / 日志 / 备份写入之前做一次真实符号链接探针（临时目录建临时目标与链接后立即清理）；失败即 `ABORT`（退出码 2），不改动任何文件。
  - 未开启「开发者模式」时建符号链接需要管理员；开启后普通用户可通过预检，但注册 S4U + 最高权限计划任务通常仍需管理员。非管理员安装若链接已写入而任务注册失败，按 `PARTIAL`（退出码 5）处理；开启开发者模式后若只想建链、不注册任务，可加 `-SkipTask`。
  - 卸载时若任务仍存在则必须管理员，否则在写回配置、停任务、还原链接、清理之前中止（退出码 2，仅写 `uninstall-result.log`）；任务不存在时非管理员也可卸载。
- **守护任务**：默认每 3 分钟一轮，以 **S4U**（非交互会话）注册。触发器为「用户登录时」加「首次约 1 分钟后、此后每 3 分钟重复」；设置含允许电池供电、错过尽快启动、单实例不并行、单次限时 3 分钟。`powershell.exe` 是控制台程序，Interactive 会话下即使 `-WindowStyle Hidden` 也会先建窗再隐藏（即「闪屏」）；若 S4U 因缺「作为批处理作业登录」权限起不来，才用 `-InteractiveLaunch` 退回交互模式，代价是每次触发闪一下。
- **安全**：`models.json` 含明文 `apiKey`，放进云盘等于同步到所有绑定设备，云盘版本历史也会保留旧副本；`~\.workbuddy\sync\backup\` 下的备份与快照同样是明文，需一并保护。执行前提醒用户开启两步验证、必要时轮换密钥、不要把该目录设为共享，并确保该文件不被提交。关于配置内容，日志只记录文件大小与 SHA256 前缀，不打印密钥。
- **写入与结构**：安装会先备份再规范化重写目标；归一仅在裸数组时备份并重写，已是合规对象结构则不改目标字节（仅写自身日志）。`-KeepSnapshots` 只接受 0 或正整数；负数会被安装写入配置，随后守护每轮 `FATAL` 并以 1 退出（安装脚本不校验该参数）。

## 工作流

### 1. 勘察现状

先定位 `$target`（快速开始第 1 段）。两处都没有就立即把「找不到 wordbuddy-models.json」报给用户，**不要继续后面的步骤**，除非用户明确给出 `-TargetPath`。再查看两端实际形态与目标首字符，不要凭假设动手：

```powershell
Get-Item "$env:USERPROFILE\.workbuddy\models.json","$env:USERPROFILE\.codebuddy\models.json" -Force -ErrorAction SilentlyContinue |
  Select-Object FullName,LinkType,Target,Length,LastWriteTime

$txt = ([IO.File]::ReadAllText($target)).TrimStart([char]0xFEFF).Trim()
if ($txt.Length -gt 0) { "首字符=$($txt[0])  尾字符=$($txt[$txt.Length - 1])" } else { '目标为空' }
```

- `LinkType=SymbolicLink` 说明已同步；路径没有输出表示尚不存在，其父目录不用手建，安装脚本会自动创建（`.workbuddy` / `.codebuddy`）。
- 两端若是实体文件，`Length` 不同通常表示内容有差异，但长度相同不能证明一致；需要确认时比较 `Get-FileHash ... -Algorithm SHA256`。
- 首字符 `[`：裸数组，直接转步骤 2。首字符 `{` 只表示对象开头，是否含合法 `models` 数组以步骤 2 的脚本判定为准；空文件或非法首字符同样转步骤 2。

### 2. 结构归一：发现即改

**容器固定统一为对象结构 `{"models":[...]}`。** 勘察发现目标不是这个结构（典型是裸数组 `[...]`）时不要只写进报告等确认，直接归一——这是本技能的既定动作，也是文末「覆盖前需确认」的唯一例外；脚本会先备份，交付时仍须写明改动与备份位置。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\scripts\normalize_models_json.ps1"
```

- 省略 `-Path` 时按 `%USERPROFILE%\OneDrive` → `D:\OneDrive` 自动定位；两处都没有时输出「找不到 wordbuddy-models.json」（退出码 1），不改动任何文件。要钉死某个文件时加 `-Path`。
- 已是合规对象结构：目标原样不动，连字节都不改，日志输出 `OK 已是对象结构，未改动`；拿不准先加 `-DryRun` 只探测。
- 裸数组：包成 `{"models":[...]}`（UTF-8 无 BOM），写前备份到 `<SyncDir>\backup\<yyyyMMdd-HHmmss>\wordbuddy-models.json.bak`，写后回读校验 JSON、`models` 容器与条目数，失败自动还原（退出码 6）。不改动任何模型字段，不打印 `apiKey`；日志在 `<SyncDir>\normalize.log`。
- 失败即不改动：JSON 非法、首字符既非 `{` 也非 `[`、根对象缺 `models` 或 `models` 为 `null` → `ABORT`（退出码 4）；文件为空 → 退出码 3；**空裸数组 `[]`** → 退出码 5。注意 `{"models":[]}` 在语法上被视为合规对象（`models=0`），归一脚本不改；但安装脚本会拒绝可用内容为 0 条的情况（退出码 4）。

### 3. 选定目标文件

默认沿用云盘已有的 `wordbuddy-models.json`（`$target`），**不要**为每个客户端各建目标文件，也不要在候选目录之外擅自新建。确需全新搭建时先问清用户落在 `%USERPROFILE%\OneDrive` 还是 `D:\OneDrive`，写好后回到步骤 2 归一。云盘挂载在其它路径时，必须由用户明确给出完整路径：安装用 `-TargetPath`，归一用 `-Path`，自动定位规则保持不变。

```json
{ "models": [ { "id": "...", "name": "...", "apiKey": "...", "...": "..." } ] }
```

### 4. 安装与注册守护

把快速开始第 3 条命令交给用户在**管理员终端**执行。省略 `-TargetPath` 时自动定位并打印 `TARGET 自动定位 ...`；两处都找不到会先打印「找不到 wordbuddy-models.json：已查 …」再以退出码 1 结束，**不会**建链接、不会注册任务。确实指向别处才显式加 `-TargetPath '<完整路径>'`。

- **必须用 `-Command` + `@(...)` + 单引号，不要用 `-File` 传多个路径**：`powershell -File script.ps1 -LinkPath "a","b"` 会把两条路径当成**一个带字面引号的字符串**（`[string[]]` 的 `Count=1`），随后 `GetFullPath` 抛「路径中具有非法字符」。该异常发生在参数解析阶段，早于所有写操作；`-Command` 形态还必须带 `-ExecutionPolicy Bypass`。
- **脚本顺序**：定位目标（只读）→ 符号链接能力预检（任何写操作前）→ 备份现存非链接本地文件与云盘目标 → 读取来源并按最新或 `-Merge` 归一 → 写回目标 → 逐端建链接（自动创建缺失父目录）→ 写 `sync-config.json` → 注册守护 → 验收。
- **内容来源**：现存且不是符号链接的各本地 `models.json`，以及已有的云盘目标。无法解析的来源记录 `SKIP` 并忽略；一个可用来源都没有则 `ABORT`（退出码 4）。写出后会回读校验 JSON、对象容器与条目数。
- **失败处理**：不做全量回滚。已移入备份的本地实体文件只在「该端建链接失败且原路径为空」时放回；云盘目标与 `sync-config.json` 可能已写入、计划任务也可能已注册，日志以 `PARTIAL failed=N` 收尾并以退出码 5 结束。退出码汇总见「脚本说明」。
- **其他开关**：`-SkipTask` 只建链接与配置、不注册任务；`-SyncDir` 改默认 `~\.workbuddy\sync`；`-TaskName` 自定义任务名（写入配置）；`-KeepSnapshots` 守护保留的快照数（默认 10，须为 0 或正整数）；`-InteractiveLaunch` 用交互会话注册任务。

### 5. 验收（五条都要过，缺一即失败）

```powershell
# 1. 两端链接形态
Get-Item "$env:USERPROFILE\.workbuddy\models.json","$env:USERPROFILE\.codebuddy\models.json" -Force |
  Select-Object FullName,LinkType,Target
# 2. 两端与目标 SHA256（三条哈希必须完全相同）
Get-FileHash "$env:USERPROFILE\.workbuddy\models.json","$env:USERPROFILE\.codebuddy\models.json",$target -Algorithm SHA256 |
  Select-Object Path,Hash
# 3. 触发守护并检查心跳
Start-ScheduledTask -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard; Start-Sleep 6
Get-Content "$env:USERPROFILE\.workbuddy\sync\guard.log" -Tail 5 -Encoding UTF8
# 4. 任务 LastTaskResult
(Get-ScheduledTaskInfo -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard).LastTaskResult
# 5. 任务动作路径与登录类型（技能目录改过名、是否 S4U 都在这里露馅）
$task = Get-ScheduledTask -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard
$task.Actions.Arguments
$task.Principal.LogonType
```

期望：

- 两端 `LinkType=SymbolicLink` 且指向 `$target`；三处 SHA256 相同。
- 本轮 `guard.log` 出现 `HEARTBEAT 链接正常 2/2`（格式为 `N/N`），且没有 `ERROR` / `FATAL` / `STRUCT FAILED` / `STRUCT ERROR` / `GUARD FAILED`。
- `LastTaskResult=0`；`Actions.Arguments` 里的 `-File` 路径确实存在；`Principal.LogonType=S4U`（不是 S4U 就会每次闪窗）。

补充规则：

- **日志与退出码必须同时满足**：只要守护 `failed > 0` 就会追加 `GUARD FAILED failed=N` 并 `exit 1`；`FATAL` 类错误也会直接 `exit 1`。任何链接错误、结构失败、修复或清理异常都会让 `LastTaskResult` 非 0，只看日志或只看退出码都不够。
- `LastTaskResult` 必须用 `Get-ScheduledTaskInfo` 单独取：`Get-ScheduledTask | Select ...` 在表格宽列下可能截断显示为空。
- 使用 `-SkipTask` 时第 3–5 条不适用（没有任务）；链接形态、哈希与 `normalize`/安装日志仍需核对。
- 任务记的是**注册那一刻的绝对脚本路径**：技能目录改名或搬家后任务每次秒失败（`guard.log` 停更、`LastTaskResult` 非 0，但状态仍显示 `Ready`）。用管理员重跑步骤 4 安装命令覆盖同名任务（`Register-ScheduledTask -Force`，不会多出第二个），并把新路径写进任务。
- `HEARTBEAT 链接正常 0/0` 表示配置的 `links` 为空（守护会另写一行提示并 `exit 1`）；`0/N`（N>0）表示目标缺失或所有链接都不是重解析点，应结合上方 `ERROR` 行排查，均不是瞬态。

### 6. 守护行为与自愈验证

守护每轮按 `links` 顺序逐端处理，再复检目标容器，最后写心跳、裁快照与日志。它只做**文本级**检查：不解析 JSON、不打印密钥；更严格的 JSON 级解析与修复由 `normalize_models_json.ps1` 完成。

| 现场 | 动作 | 日志标记 |
|---|---|---|
| 链接是重解析点且目标存在 | 不改动，计入心跳 | — |
| 链接是重解析点但目标缺失 | 报错，不重建 | `ERROR` |
| 链接与目标都缺失 | 跳过并计失败 | `ERROR` |
| 链接缺失、目标存在 | 补父目录并建链接 | `FIXED` |
| 链接变成实体文件、目标缺失 | 备份本地 → 用本地内容建目标 → 重建链接；失败回滚本地 | `REBUILT` |
| 链接变成实体文件、目标存在、本地首尾不配对 | 本轮跳过（**不计失败**），等下一轮 | `SKIP` |
| 链接变成实体文件、目标存在、本地比目标晚 2 秒以上 | 备份旧目标 → 本地整文件覆盖目标 → 重建链接 | `BROKEN` / `PUSH` / `RELINKED` |
| 链接变成实体文件、目标存在、其余情况 | 备份本地 → 保留目标 → 重建链接 | `BROKEN` / `PULL` / `RELINKED` |

- 重建链接失败时，若本地实体文件已移入备份且原路径为空，会放回原位并记 `ROLLBACK`，同时计入失败。链接是重解析点且目标存在时，守护**不校验链接指向是否等于配置的 `target`**；怀疑指错位置时重跑安装。
- **结构复检**（在链接处理之后）：目标不存在 → `STRUCT ERROR 目标不存在` 并计失败；目标是空文件 → `STRUCT SKIP 目标为空`；对象形式 `{...}` 但文本不匹配 `"models"\s*:\s*\[` → `STRUCT ERROR 对象容器缺少 models 数组` 并计失败；裸数组 `[...]` → 先把原文件快照到 `backup\<时间戳>-structure\target-before-normalize.json`，再包成对象，复核不通过则还原并记 `STRUCT FAILED`（计失败），通过记 `STRUCT 数组 -> 对象结构，已归一（快照 …）`；首尾不是配对的 `{}` / `[]` → `STRUCT SKIP`（疑似写到一半，不计失败）。
- 文本级校验存在边界：例如对象括号配对且出现 `"models": [` 但内部 JSON 语法损坏时，守护可能放行；需要严格校验时跑 `normalize_models_json.ps1`（它会 `ConvertFrom-Json` 并核对条目数）。
- 心跳只统计「目标存在且链接是重解析点」的数量；`links` 为空会额外记失败。

**6.1 断链自愈**：把一端变回实体文件并刷新时间，触发任务后日志应出现 `BROKEN → PUSH/PULL → RELINKED`，路径恢复为 `SymbolicLink`：

```powershell
$p="$env:USERPROFILE\.workbuddy\models.json"; $t=$target
[IO.File]::Delete($p); Copy-Item $t $p -Force; (Get-Item $p -Force).LastWriteTime = Get-Date
Start-ScheduledTask -TaskName WorkBuddy-CodeBuddy-Models-SyncGuard; Start-Sleep 6
Get-Content "$env:USERPROFILE\.workbuddy\sync\guard.log" -Tail 5 -Encoding UTF8
```

**6.2 结构自愈**：发现目标首字符是 `[` 时不等下一轮，直接跑步骤 2 的归一脚本，改完复读首字符并看 `guard.log` 最近几行：

- 出现 `STRUCT 数组 -> 对象结构，已归一（快照 …）`：守护也修过，快照目录在 `~\.workbuddy\sync\backup\<时间戳>-structure\`，可直接回滚。
- 出现 `STRUCT FAILED ... 已还原原文件`：守护写出后复核失败并回滚，手动跑归一脚本查看备份与校验输出。
- 出现 `STRUCT SKIP 首尾不是 [ ]`：读到写入未完成的半截文件，等应用写完再复查，不要抢写。

### 7. 运维与卸载

- **日常**：关注 `guard.log` 的心跳与错误；守护生成的断链 / 结构快照目录（`yyyyMMdd-HHmmss-<应用名>`、`-structure`）只保留最近 `keepSnapshots` 个（默认 10；设为 0 会清空匹配的快照），更早的递归永久删除；`PRUNE 失败` 也计失败。安装与归一生成的纯时间戳快照（`<SyncDir>\backup\<yyyyMMdd-HHmmss>\`）不匹配守护清理规则，不会被自动删除。
- **日志**：`guard.log` 超过 256KB 自动裁剪为最近 300 行（覆盖原文件，需要留证先另存）。`install-result.log`、`normalize.log` 与 `uninstall-result.log` 不参与裁剪。
- **换设备**：在新机器重复步骤 1–4，云盘已有目标文件时直接复用。云盘挂载点不在两个候选目录时，安装需显式 `-TargetPath`、归一需显式 `-Path`（快速开始的自动定位片段也要按实际路径改写）。
- **卸载**（管理员终端运行 `scripts\uninstall_models_sync.ps1`，可带 `-ConfigPath` / `-TaskName` / `-KeepBackup`）：
  1. 读取配置并确定任务名：显式 `-TaskName` > 配置 `taskName` > 默认 `WorkBuddy-CodeBuddy-Models-SyncGuard`。若任务仍存在且当前非管理员，在写回配置、停任务、还原链接、清理之前中止（退出码 2，仅写审计日志）；否则配置缺键或显式覆盖时先写回配置。
  2. 先 `Stop-ScheduledTask` 再 `Unregister-ScheduledTask`；停止失败只记日志并继续尝试注销，注销失败计入失败；任务本来不存在则跳过。
  3. 逐个还原链接：路径不存在或已是实体文件 → 跳过；重解析点且目标缺失（悬空链接）→ 删除链接但无法还原内容并计失败；其余 → 复制目标到临时文件、删除链接、改名为实体文件，并与目标比对 SHA256。
  4. 逐路径校验已无重解析点残留；清理本地 `sync-config.json` / `guard.log` / `install-result.log` / `normalize.log` / `backup\`（`-KeepBackup` 保留 `backup\`）；云盘目标文件与 `uninstall-result.log` 保留。
  5. 所有删除均为**永久删除，不走回收站**，脚本也没有 `-WhatIf` / `-Confirm`；任一失败则退出码 2，全成功退出码 0。

**本地产物一览**（默认 `~\.workbuddy\sync`）：

| 路径 | 内容 | 清理方式 |
|---|---|---|
| `sync-config.json` | 守护与卸载配置 | 卸载删除 |
| `guard.log` | 守护日志，>256KB 裁为最近 300 行 | 卸载删除 |
| `install-result.log` / `normalize.log` | 安装与归一结果 | 卸载删除 |
| `backup\<时间戳>\` | 安装 / 归一快照（含明文密钥） | 不自动清理；卸载默认删除，`-KeepBackup` 保留 |
| `backup\<时间戳>-<应用名>\` / `-structure\` | 断链与结构自愈快照（含明文密钥） | 守护保留最近 `keepSnapshots` 个 |
| `uninstall-result.log` | 卸载审计记录 | 保留 |

## 脚本说明

| 脚本 | 作用 | 关键参数 |
|---|---|---|
| `scripts/install_models_sync.ps1` | 定位 → 权限预检 → 备份 → 选源归一 → 写目标 → 建链接（自动建父目录）→ 写配置 → 注册守护 → 验收 | `-LinkPath`（必填，多个）、`-TargetPath`（省略自动定位）、`-Merge`、`-SyncDir`、`-TaskName`、`-SkipTask`、`-InteractiveLaunch`、`-KeepSnapshots` |
| `scripts/normalize_models_json.ps1` | 把目标归一为 `{"models":[...]}`；合规对象不改目标；写前备份、写后校验、失败还原 | `-Path`（省略自动定位）、`-DryRun`、`-SyncDir` |
| `scripts/models_link_guard.ps1` | 断链自愈（整文件 LWW，不按条目合并；重建失败回滚本地）、结构文本校验与裸数组归一、快照限量、日志裁剪、心跳 | `-ConfigPath`（默认 `~\.workbuddy\sync\sync-config.json`） |
| `scripts/uninstall_models_sync.ps1` | 停任务注销、链接还原为实体文件并校验哈希、残留校验、清理本地配置/日志/快照、落盘审计日志 | `-ConfigPath`、`-TaskName`（覆盖配置值）、`-KeepBackup`（保留 `backup\`） |
| `scripts/sync_helpers.ps1` | 入口脚本共用的结构文本校验、重解析点（含悬空链接）判断/删除、`keepSnapshots` 校验（0 合法、负数非法）、任务名解析 | 由入口脚本 dot-source，无需单独调用 |

**退出码**：

- `install_models_sync.ps1`：`0` 全部成功；`1` 缺 `sync_helpers.ps1` 或未找到目标；`2` 符号链接预检失败；`4` 无可用内容来源或写目标失败（未建链接）；`5` `PARTIAL`（链接 / 任务 / 验收有失败，目标与配置可能已写入）。
- `normalize_models_json.ps1`：`0` 成功 / 已合规 / `-DryRun`；`1` 缺共享脚本或自动定位失败；`2` 显式 `-Path` 不存在；`3` 文件为空；`4` JSON 非法、首字符非法或对象容器不合规；`5` 空裸数组；`6` 写出 / 校验失败并已还原。
- `uninstall_models_sync.ps1`：`0` 成功；`1` 缺共享脚本、配置缺失或非法；`2` 非管理员且任务存在（未做改动）或还原 / 清理 / 注销有失败。
- `models_link_guard.ps1`：`0` 本轮无失败；`1` 缺共享脚本、配置缺失 / 非法、`keepSnapshots` 非法，或任一链接 / 结构 / 清理失败。

**配置与编码**：

- `sync-config.json` 字段：`version / taskName / guardPath / syncDir / target / links / backupRoot / logPath / keepSnapshots`。守护只读这份配置，换路径不用改脚本；`taskName` 由安装写入、卸载读取，旧配置缺键时卸载会自动写回默认名完成迁移。
- 全部 `.ps1`（5 个技能脚本 + 1 个测试，共 6 个）必须 **UTF-8 带 BOM** 落盘：PowerShell 5.1 会把无 BOM 的 UTF-8 中文注释按 ANSI/GBK 解析，出现「字符串缺少终止符」等诡异语法错。改完 .ps1 后要复查 BOM。

## 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `GetFullPath` 报「路径中具有非法字符」 | 用了 `-File` + `-LinkPath "a","b"`，两条路径被并成一个带字面引号的字符串 | 改用 `-Command` + `-LinkPath @(...)` + 单引号；此阶段未写文件，直接重跑 |
| `ABORT 符号链接预检失败：需要管理员权限或开启开发者模式` | 未提权且未开开发者模式（或探针目录不支持重解析点） | 在管理员终端重跑，或开启开发者模式；预检早于任何写操作，失败时未改动文件（退出码 2） |
| 提示「找不到 wordbuddy-models.json」 | 两处候选目录都没有该文件 | 确认 OneDrive 已登录并同步完成；仍没有就问清用户落点（或显式 `-TargetPath`/`-Path`），**不要**擅自换目录、新建或继续建链接 |
| 传了 `%USERPROFILE%` 却提示路径不存在 | `%VAR%` 在 PowerShell 不展开，被当成字面目录名 | 改用 `$env:USERPROFILE` 或 `Join-Path` |
| 链接反复变成实体文件 | 应用用「临时文件 + 重命名」写配置 | 守护每 3 分钟自愈，属预期；安装脚本没有周期参数，需调整时自行修改计划任务触发器 |
| 每次触发都闪一下控制台 | 任务以 Interactive 运行（`-InteractiveLaunch` 注册），`powershell.exe` 启动瞬间必建窗 | 管理员按默认（S4U）重跑安装命令 |
| 重装后 `guard.log` 仍无心跳 | S4U 缺「作为批处理作业登录」权限，任务起不来 | 管理员重跑安装并加 `-InteractiveLaunch`：会闪窗但能跑 |
| `guard.log` 长时间没有心跳 | 任务被删、被禁用或权限变化 | 用 `Get-ScheduledTask <TaskName>` 查状态并 `Start-ScheduledTask` |
| `guard.log` 停更但任务状态是 `Ready`，或出现 `FATAL 找不到配置` / `FATAL 配置文件…` | 任务 `-File` 指向旧路径（技能目录改名/搬家），或 `sync-config.json` 丢失/损坏 | 检查 `Actions.Arguments` 路径是否存在；用管理员重跑步骤 4 安装命令重建配置并覆盖同名任务。配置缺失或非法时的 `FATAL` 会写到默认 `~\.workbuddy\sync\guard.log`（即使配置了自定义 `-SyncDir`） |
| `guard.log` 出现 `HEARTBEAT 链接正常 0/0` 或 `0/N` | `links` 为空（`0/0`，同时另起一行提示并 exit 1）；或目标缺失 / 链接不是重解析点（`0/N`） | 检查 `sync-config.json` 的 `links`、目标文件与链接形态，必要时重装 |
| `guard.log` 出现 `STRUCT ERROR 对象容器缺少 models 数组` 或 `STRUCT ERROR 目标不存在` | 目标是 `{...}` 但不匹配 `"models": [`，或目标被删除 | 前者人工确认根结构后用归一/安装修复；后者查明删除原因并从备份恢复或重装 |
| 应用读不到模型 | 目标文件是裸数组、缺 `models`、JSON 非法或 `apiKey`/模型 `id` 有误 | 跑步骤 2 的归一脚本（`-DryRun` 先探测）；仍读不到再核对密钥与模型 id |
| `normalize` 报 `ABORT JSON 非法…` / `ABORT 结构不合规…` / 退出码 6 | JSON 非法或根对象缺 `models`（退出码 4）；写出后校验失败已还原（退出码 6） | JSON 非法先修内容；结构不合规则人工确认根键，脚本不会猜着改；退出码 6 看备份与日志 |
| `guard.log` 出现 `STRUCT SKIP 首尾不是 [ ]` 或 `目标是空文件` | 读到半截 / 空文件（应用正在写或写入异常） | 等下一轮（3 分钟）重试，不要抢写；空文件一直不恢复则检查应用写入 |
| `guard.log` 出现 `STRUCT FAILED … 已还原原文件` | 归一写入后复核失败，守护已回滚 | 手动跑 `normalize_models_json.ps1` 看备份与校验输出 |
| 卸载报 `TASK 未删除` 并退出 2，或清理/还原失败退出 2 | 任务仍存在但当前不是管理员；或还原 / 注销 / 清理有失败 | 前者改用管理员终端重跑；后者看 `uninstall-result.log` 的 `FAILED` / `CLEAN 失败` 条目处理 |
| 链接存在、目标也在，但内容不是想要的模型 | 链接可能指向其它文件；守护不校验指向是否等于配置的 `target` | 重跑安装命令覆盖链接与配置（先把要保留的本地内容备份/合并） |
| 两台设备同时改配置 | 云盘按修改时间覆盖，LWW 丢掉一边；守护也不按条目合并 | 改完等云盘同步完成再切设备；冲突时看云盘版本历史 |

## 交付口径

- 报告事实，不要美化：链接形态、三条 SHA256、任务状态与 `LastTaskResult`、相关日志原文（含 `HEARTBEAT` / `STRUCT` 行）都要给出。
- 说清目标命中的是 `%USERPROFILE%\OneDrive`、`D:\OneDrive` 还是用户显式指定的路径；两处都没有时原样报「找不到 wordbuddy-models.json」。
- 做过结构归一就说明：原结构 → 对象结构、条目数、备份路径、归一后 SHA256 前 16 位；守护做过就贴对应 `STRUCT` / `BROKEN → … → RELINKED` 日志（含快照目录名）。
- 涉及删除或覆盖时先列出受影响路径、说明影响并等用户确认；**唯一例外是步骤 2 的结构归一**（已获既定授权，脚本自动备份，事后汇报）。脚本执行的删除是**永久删除，不走回收站**，也没有 `-WhatIf` / `-Confirm`。
- 配置里的 `apiKey` 与 `backup\` 快照都是敏感信息：交付时提示风险，但绝不打印密钥或粘贴 `models.json` 全文。
- 边界诚实：守护只做文本级校验、不校验链接指向是否等于 `target`；需要严格 JSON 校验时以 `normalize_models_json.ps1` 的结果为准。
