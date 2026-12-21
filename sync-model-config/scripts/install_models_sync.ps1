<#
.SYNOPSIS
  把多个应用的 models.json 统一链接到云同步目录中的同一份实体文件，并注册断链守护任务。

.DESCRIPTION
  执行顺序固定为：定位目标（省略 -TargetPath 时，只读）→ 权限门槛（真实符号链接能力预检，支持开发者模式免提权）→ 备份现存非链接本地文件与云盘目标 → 选源归一（对象结构）→ 写回目标 → 建链接（自动创建缺失的父目录）→ 写配置 → 注册守护 → 验收。
  权限门槛在任何目录创建/日志/备份之前完成，失败即中止且不改动任何文件。
  后续步骤失败不做全量回滚：仅对已移入备份且原路径为空的本地实体文件尽力放回；链接/任务/验收有失败时以 PARTIAL 状态落盘并非零退出，详见日志。

.PARAMETER LinkPath
  一个或多个需要变成符号链接的配置文件路径（如 WorkBuddy / CodeBuddy 的 models.json）。

.PARAMETER TargetPath
  云同步目录中的实体文件路径（如 D:\OneDrive\wordbuddy-models.json）。
  省略时按 %USERPROFILE%\OneDrive → D:\OneDrive 的顺序查找该目录下的 wordbuddy-models.json，
  两处都没有就直接中断并提示「找不到 wordbuddy-models.json」。

.PARAMETER SyncDir
  脚本、日志、备份与 sync-config.json 所在目录，默认 %USERPROFILE%\.workbuddy\sync。

.PARAMETER TaskName
  计划任务名称，默认 WorkBuddy-CodeBuddy-Models-SyncGuard；安装时写入 sync-config.json，卸载从配置读取，不用默认值覆盖自定义名。

.PARAMETER Merge
  按 id 求并集：先按修改时间从新到旧遍历各来源，同 id 取最新一份，不同 id 全部保留。
  不加此开关时，只采用修改时间最新的那一份内容。

.PARAMETER SkipTask
  只建链接、写配置，不注册计划任务。

.PARAMETER InteractiveLaunch
  改用 Interactive 会话注册任务。默认是 S4U（非交互会话，全程不弹控制台窗口）；
  只有 S4U 起不来（缺「作为批处理作业登录」权限）时才需要这个开关，代价是每次触发会闪一下窗口。

.PARAMETER KeepSnapshots
  守护任务保留的快照目录数量，默认 10；须为 0 或正整数，负数会被写入配置并让守护每轮 FATAL。

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -Command "& '.\install_models_sync.ps1' -LinkPath @('C:\Users\me\.workbuddy\models.json','C:\Users\me\.codebuddy\models.json') -TargetPath 'D:\OneDrive\wordbuddy-models.json' -Merge"
  （务必用 -Command + @() + 单引号：-File 传 "a","b" 会被当成一个带引号的字符串，
    导致 GetFullPath 在参数解析阶段抛「路径中具有非法字符」）
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)][string[]]$LinkPath,
  [string]$TargetPath = '',
  [string]$SyncDir = (Join-Path $env:USERPROFILE '.workbuddy\sync'),
  [string]$TaskName = 'WorkBuddy-CodeBuddy-Models-SyncGuard',
  [switch]$Merge,
  [switch]$SkipTask,
  [switch]$InteractiveLaunch,
  [int]$KeepSnapshots = 10
)

$helperPath = Join-Path $PSScriptRoot 'sync_helpers.ps1'
if (-not (Test-Path -LiteralPath $helperPath)) { Write-Host 'ABORT 缺少共享函数文件 sync_helpers.ps1'; exit 1 }
. $helperPath

$ErrorActionPreference = 'Continue'
$stamp      = Get-Date -Format 'yyyyMMdd-HHmmss'
$backupRoot = Join-Path $SyncDir ('backup\' + $stamp)
$logPath    = Join-Path $SyncDir 'install-result.log'
$configPath = Join-Path $SyncDir 'sync-config.json'
$guardPath  = Join-Path $PSScriptRoot 'models_link_guard.ps1'
# 云盘目录只有两个候选，按 %USERPROFILE%\OneDrive → D:\OneDrive 顺序找；都没有就中断，不新建、不换目录
# 文件名 wordbuddy-models.json 是历史兼容名（非笔误），全项目统一沿用。
$cloudDirs = @((Join-Path $env:USERPROFILE 'OneDrive'), 'D:\OneDrive')
function Resolve-ModelsTarget {
  foreach ($d in $cloudDirs) {
    $p = Join-Path $d $script:ModelsFileName
    if (Test-Path -LiteralPath $p) { return $p }
  }
  return $null
}
if ([string]::IsNullOrWhiteSpace($TargetPath)) {
  $TargetPath = Resolve-ModelsTarget
  if (-not $TargetPath) {
    Write-Host ('找不到 wordbuddy-models.json：已查 ' + ($cloudDirs -join ' ; '))
    exit 1
  }
  Write-Host ('TARGET 自动定位 ' + $TargetPath)
}
$target     = [IO.Path]::GetFullPath($TargetPath)
$links      = @($LinkPath | ForEach-Object { [IO.Path]::GetFullPath($_) })

# --- 0. 权限门槛：真实符号链接能力预检，早于任何目录创建 / 日志 / 备份写入 ---
# 不硬检查 Administrator 角色：开启开发者模式时非管理员也能创建符号链接，应以能力为准。
# 探针放在系统临时目录，成功/失败都清理，不触碰 SyncDir、云盘目标与客户端配置。
$probeDir    = [IO.Path]::GetTempPath()
$probeTarget = Join-Path $probeDir ('smc-probe-target-' + [guid]::NewGuid().ToString('N') + '.tmp')
$probe       = Join-Path $probeDir ('smc-linkprobe-' + [guid]::NewGuid().ToString('N') + '.tmp')
$preflightErr = $null
try {
  # PowerShell 7 的 New-Item -ItemType SymbolicLink 会先校验 Target 是否存在；
  # 先建一个真实的临时目标，避免把“目标不存在”误判为权限不足。
  [IO.File]::WriteAllText($probeTarget, 'probe')
  New-Item -ItemType SymbolicLink -Path $probe -Target $probeTarget -ErrorAction Stop | Out-Null
}
catch { $preflightErr = $_.Exception.Message }
finally {
  $pi = Get-ItemForce $probe
  if ($pi) {
    Remove-ReparsePoint $probe | Out-Null
    if (Get-ItemForce $probe) { [IO.File]::Delete($probe) }
  }
  if (Test-Path -LiteralPath $probeTarget) { [IO.File]::Delete($probeTarget) }
}
if ($preflightErr) {
  Write-Host ('ABORT 符号链接预检失败：需要管理员权限或开启开发者模式，本次未做任何改动: ' + $preflightErr)
  exit 2
}

New-Item -ItemType Directory -Force -Path $SyncDir    | Out-Null
New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
"=== install $stamp ===" | Out-File -LiteralPath $logPath -Encoding utf8

function Write-Log([string]$msg) {
  $line = "[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg
  Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
  Write-Host $line
}

function Test-IsLink([string]$p) {
  # 不用 Test-Path：悬空链接会被判成不存在。Get-ItemForce 用 -Force 能取到。
  return Test-IsReparsePoint -Item (Get-ItemForce $p)
}

function Read-ModelItems([string]$p) {
  $text = Get-Content -LiteralPath $p -Raw -Encoding UTF8
  try { $obj = ConvertFrom-Json -InputObject $text -ErrorAction Stop }
  catch { throw ('JSON 非法，无法解析：' + $p + ' -> ' + $_.Exception.Message) }
  if ($null -eq $obj) { throw ('JSON 非法或内容为空：' + $p) }
  if ($obj -is [System.Array]) { return ,@($obj) }
  if (@($obj.PSObject.Properties.Name) -contains 'models') {
    if ($null -eq $obj.models -or -not (Test-ModelsContainerText $text)) {
      throw ('结构不合规：models 不是数组或根对象不合规：' + $p)
    }
    return ,@($obj.models)
  }
  throw ('结构不合规：根对象没有 models 数组：' + $p)
}

function Merge-ItemLists($lists) {
  $seen = @{}
  $out = New-Object System.Collections.ArrayList
  foreach ($list in $lists) {
    foreach ($it in @($list)) {
      $id = [string]$it.id
      if ([string]::IsNullOrWhiteSpace($id)) { $id = [string]$it.name }
      if ([string]::IsNullOrWhiteSpace($id) -or $seen.ContainsKey($id)) { continue }
      $seen[$id] = $true
      [void]$out.Add($it)
    }
  }
  return ,$out.ToArray()
}

function Write-ModelPayload([string]$p, $items) {
  $arr = @($items)
  if ($arr.Count -eq 0) { throw '内容为空，拒绝写入' }
  if ($arr.Count -eq 1) {
    $one  = ($arr[0] | ConvertTo-Json -Depth 12)
    $json = "{`r`n  `"models`": [`r`n" + $one + "`r`n  ]`r`n}`r`n"
  } else {
    $json = ([pscustomobject]@{ models = $arr } | ConvertTo-Json -Depth 12)
  }
  [IO.File]::WriteAllText($p, $json, (New-Object System.Text.UTF8Encoding($false)))
  $backText = Get-Content -LiteralPath $p -Raw -Encoding UTF8
  try { $back = ConvertFrom-Json -InputObject $backText -ErrorAction Stop }
  catch { throw ('JSON 非法：写出后的目标无法解析 -> ' + $_.Exception.Message) }
  if (-not (Test-ModelsContainerText $backText)) { throw '结构不合规：写出后不是含 models 数组的对象容器' }
  if (@($back.models).Count -ne $arr.Count) { throw '结构不合规：写出后条目数不一致' }
}

function Install-Link([string]$p, [string]$t, [string]$tag) {
  for ($i = 0; $i -lt 6; $i++) {
    try {
      # 先显式清掉旧的重解析点（Test-Path 对悬空链接为 False，必须用 Get-ItemForce）
      $existing = Get-ItemForce $p
      if ($existing) {
        if ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint) {
          $existing.Delete()
        } else {
          Copy-Item -LiteralPath $p -Destination (Join-Path $backupRoot ("{0}.race-{1}.json" -f $tag, $i)) -Force
          [IO.File]::Delete($p)
          Write-Log "$tag : RACE 应用抢先重建了文件，已留证并重试"
        }
      }
      New-Item -ItemType SymbolicLink -Path $p -Target $t -Force -ErrorAction Stop | Out-Null
      return $true
    }
    catch {
      Start-Sleep -Milliseconds 200
    }
  }
  return $false
}

# --- 0/1. 权限门槛与符号链接预检已在任何写操作之前完成（见文件开头） ---
Write-Log "PREFLIGHT 符号链接可用  SyncDir=$SyncDir  BackupRoot=$backupRoot"

# --- 2. 备份 ---
foreach ($p in $links) {
  if ((Test-Path -LiteralPath $p) -and -not (Test-IsLink $p)) {
    $tag = Split-Path (Split-Path $p -Parent) -Leaf
    Copy-Item -LiteralPath $p -Destination (Join-Path $backupRoot ("{0}-models.json.bak" -f $tag)) -Force
    Write-Log ("BACKUP 本地 " + $p)
  }
}
if (Test-Path -LiteralPath $target) {
  Copy-Item -LiteralPath $target -Destination (Join-Path $backupRoot 'cloud-target.bak') -Force
  Write-Log ("BACKUP 云盘 " + $target)
}

# --- 3. 内容归一（对象结构）---
$sources = New-Object System.Collections.ArrayList
foreach ($p in $links) {
  if ((Test-Path -LiteralPath $p) -and -not (Test-IsLink $p)) {
    try {
      $items = Read-ModelItems $p
      [void]$sources.Add([pscustomobject]@{ Path = $p; Items = $items; Time = (Get-Item -LiteralPath $p -Force).LastWriteTime })
    }
    catch { Write-Log ("SKIP 无法解析，忽略该来源: " + $p + " -> " + $_.Exception.Message) }
  }
}
if (Test-Path -LiteralPath $target) {
  try {
    $items = Read-ModelItems $target
    [void]$sources.Add([pscustomobject]@{ Path = $target; Items = $items; Time = (Get-Item -LiteralPath $target -Force).LastWriteTime })
  }
  catch { Write-Log ('SKIP 云盘目标无法解析，忽略') }
}
if ($sources.Count -eq 0) {
  Write-Log 'ABORT 找不到任何可用的内容来源，本次未做改动'
  exit 4
}

$ordered = @($sources | Sort-Object Time -Descending)
if ($Merge) {
  $mergedItems = Merge-ItemLists @($ordered | ForEach-Object { $_.Items })
  Write-Log ('CONTENT 合并模式：' + $ordered.Count + ' 个来源 -> ' + @($mergedItems).Count + ' 个模型')
} else {
  $mergedItems = $ordered[0].Items
  Write-Log ('CONTENT 取最新来源：' + $ordered[0].Path + ' -> ' + @($mergedItems).Count + ' 个模型')
}
try {
  Write-ModelPayload $target $mergedItems
  $hTarget = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
  Write-Log ("TARGET  Size=" + (Get-Item -LiteralPath $target -Force).Length + "  SHA256=" + $hTarget.Substring(0, 16))
}
catch {
  Write-Log ('ABORT 写入云盘目标失败，本次未建链接: ' + $_.Exception.Message)
  exit 4
}

# --- 4. 建链接 ---
$failed = 0
foreach ($p in $links) {
  $n  = Split-Path (Split-Path $p -Parent) -Leaf
  $bk = Join-Path $backupRoot ("{0}-models.json.bak" -f $n)
  try {
    $existing = Get-ItemForce $p
    if ($existing) {
      if (Test-IsReparsePoint -Item $existing) {
        $existing.Delete()
        Write-Log "$n : 移除旧链接（含悬空链接）"
      } else {
        Move-Item -LiteralPath $p -Destination $bk -Force
        Write-Log "$n : 本地文件已移入备份"
      }
    }
    $parentDir = Split-Path $p -Parent
    if ($parentDir -and -not (Test-Path -LiteralPath $parentDir)) {
      New-Item -ItemType Directory -Force -Path $parentDir | Out-Null
      Write-Log "$n : 已创建父目录 $parentDir"
    }
    if (-not (Install-Link $p $target $n)) { throw '符号链接创建失败（多次重试）' }
    $chk = Get-Item -LiteralPath $p -Force
    if ((Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash -ne $hTarget) { throw '链接读取内容与目标不一致' }
    Write-Log ("$n : OK  LinkType=" + $chk.LinkType + "  ->  " + $target)
  }
  catch {
    $failed++
    Write-Log ("$n : FAILED " + $_.Exception.Message)
    if ((-not (Get-ItemForce $p)) -and (Test-Path -LiteralPath $bk)) {
      Move-Item -LiteralPath $bk -Destination $p -Force
      Write-Log "$n : 已回滚，本地文件复原"
    }
  }
}

# --- 5. 写守护配置 ---
$cfg = [pscustomobject]@{
  version       = '1.7.1'
  taskName      = $TaskName
  guardPath     = $guardPath
  syncDir       = $SyncDir
  target        = $target
  links         = @($links)
  backupRoot    = (Join-Path $SyncDir 'backup')
  logPath       = (Join-Path $SyncDir 'guard.log')
  keepSnapshots = $KeepSnapshots
}
$cfg | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $configPath -Encoding UTF8
Write-Log "CONFIG 已写入 $configPath"

# --- 6. 注册守护任务 ---
if (-not $SkipTask) {
  try {
    if (-not (Test-Path -LiteralPath $guardPath)) { throw "找不到守护脚本 $guardPath" }
    $arg = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}" -ConfigPath "{1}"' -f $guardPath, $configPath
    $action    = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg
    $t1        = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $t2        = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 3)
    # 闪窗：powershell.exe 是控制台程序，Interactive 会话下 -WindowStyle Hidden 也会先建窗再隐藏。
    # S4U（run whether user is logged on or not）在非交互会话执行，全程不创建窗口。
    $logon = if ($InteractiveLaunch) { 'Interactive' } else { 'S4U' }
    $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType $logon -RunLevel Highest
    $settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($t1, $t2) -Principal $principal -Settings $settings -Force | Out-Null
    $ti = Get-ScheduledTask -TaskName $TaskName
    Write-Log ('TASK OK  State=' + $ti.State + '  LogonType=' + $logon + '  RunLevel=' + $ti.Principal.RunLevel + '  Triggers=' + $ti.Triggers.Count + '  Interval=3min')
    Write-Log 'TASK 首次运行在注册后 1 分钟；如需立即验证，按 SKILL.md 步骤 5 手动触发一次'
  }
  catch {
    $failed++
    Write-Log ('TASK FAILED ' + $_.Exception.Message)
  }
} else {
  Write-Log 'TASK 已按 -SkipTask 跳过'
}

# --- 7. 验收：任一 LinkOk=False 也计入 failed ---
foreach ($p in $links) {
  $ok = $false
  $i = Get-ItemForce $p
  if ($i) {
    try {
      $ok = (Test-IsReparsePoint -Item $i) -and ($i.LinkType -eq 'SymbolicLink') -and
            ((Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash -eq $hTarget)
    } catch { $ok = $false }
  }
  if (-not $ok) { $failed++ }
  Write-Log ("VERIFY {0}: LinkOk={1}" -f (Split-Path (Split-Path $p -Parent) -Leaf), $ok)
}
if ($failed -gt 0) {
  Write-Log ("=== PARTIAL 安装未完全成功 failed=$failed：云盘目标与配置可能已写入，仅对失败链接做了尽力回滚，未建成的链接不自动撤销 ===")
  exit 5
}
Write-Log '=== DONE 全部成功 failed=0 ==='
exit 0
