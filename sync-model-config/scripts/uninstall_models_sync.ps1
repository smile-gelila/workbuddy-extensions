<#
.SYNOPSIS
  卸载 models.json 同步链接：停止并删除守护任务，把符号链接还原为各自的实体文件，清理本地配置与日志。

.DESCRIPTION
  按 install_models_sync.ps1 写下的 sync-config.json 逆操作：
    1. 从配置读取 taskName，停掉计划任务再注销；非管理员无法删任务时明确记为失败，不计为成功
    2. 每个链接路径：把云盘目标的内容复制成独立实体文件，替换掉符号链接（含悬空链接的判断与清理）
    3. 卸载后校验每个路径都没有重解析点残留
    4. 清理本地 sync-config.json / guard.log / install-result.log / backup\（可用 -KeepBackup 保留快照）
  云盘里的目标文件保持不动，可继续被其他设备使用。删除是永久删除，不走回收站。
  执行过程落盘到同目录的 uninstall-result.log，作为本次卸载的审计记录。

.PARAMETER ConfigPath
  守护配置 JSON 路径，默认 %USERPROFILE%\.workbuddy\sync\sync-config.json。

.PARAMETER TaskName
  显式指定要注销的计划任务名；省略时以配置里的 taskName 为准，避免默认值覆盖自定义名。

.PARAMETER KeepBackup
  保留 backup\ 快照目录；不传则连同快照一起永久删除。配置与日志始终清理。

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File uninstall_models_sync.ps1
#>
[CmdletBinding()]
param(
  [string]$ConfigPath = (Join-Path $env:USERPROFILE '.workbuddy\sync\sync-config.json'),
  [string]$TaskName = '',
  [switch]$KeepBackup
)

$ErrorActionPreference = 'Continue'
$syncDir = Split-Path $ConfigPath -Parent
if ([string]::IsNullOrWhiteSpace($syncDir)) { $syncDir = Join-Path $env:USERPROFILE '.workbuddy\sync' }
$logPath = Join-Path $syncDir 'uninstall-result.log'

$helperPath = Join-Path $PSScriptRoot 'sync_helpers.ps1'
if (-not (Test-Path -LiteralPath $helperPath)) {
  New-Item -ItemType Directory -Force -Path $syncDir | Out-Null
  Add-Content -LiteralPath $logPath -Encoding UTF8 -Value ("[{0}] FATAL 缺少共享函数文件 sync_helpers.ps1" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
  exit 1
}
. $helperPath

function Write-Log([string]$msg) {
  New-Item -ItemType Directory -Force -Path $syncDir | Out-Null
  $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
  Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
  Write-Host $line
}

$failed = 0
Write-Log ("=== uninstall " + (Get-Date -Format 'yyyyMMdd-HHmmss') + " ===")

if (-not (Test-Path -LiteralPath $ConfigPath)) {
  Write-Log "FATAL 找不到配置 $ConfigPath，无法确定原始链接路径与任务名"
  exit 1
}

try {
  $cfgText = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8
  $cfg = ConvertFrom-Json -InputObject $cfgText -ErrorAction Stop
  if ($null -eq $cfg) { throw '配置解析结果为空' }
}
catch {
  Write-Log ('FATAL 配置文件 JSON 非法或结构不合规：' + $_.Exception.Message)
  exit 1
}

$target = [string]$cfg.target
$links  = @($cfg.links)
# 任务名：显式 -TaskName > 配置 taskName > 兼容旧配置的默认值；并把结果写回配置，供升级迁移
$taskName = Get-EffectiveTaskName $cfg $TaskName $PSBoundParameters.ContainsKey('TaskName')
if (($cfg.PSObject.Properties.Name -notcontains 'taskName') -or ([string]$cfg.taskName -ne $taskName)) {
  try {
    $cfg | Add-Member -NotePropertyName 'taskName' -NotePropertyValue $taskName -Force
    $cfg | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $ConfigPath -Encoding UTF8
    Write-Log ("CONFIG 已写回 taskName=$taskName（旧配置升级）")
  }
  catch { Write-Log ('CONFIG 写回 taskName 失败：' + $_.Exception.Message); $failed++ }
}
Write-Log ("目标文件: " + $target)
Write-Log ("任务名: " + $taskName)
Write-Log ("待还原: " + ($links -join ', '))

# --- 1. 停任务并注销（任务以最高权限注册，非管理员删不掉，必须如实记为失败）---
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
  Write-Log 'TASK 未删除：当前不是管理员会话，无法注销计划任务；本次不计为成功'
  $failed++
}
else {
  try {
    $t = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
    try {
      Stop-ScheduledTask -TaskName $taskName -ErrorAction Stop
      Write-Log ("TASK 已停止 " + $taskName)
    }
    catch {
      Write-Log ("TASK 停止失败（继续尝试注销）: " + $_.Exception.Message)
    }
    try {
      Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction Stop
      Write-Log ("TASK 已注销 " + $taskName)
    }
    catch {
      $failed++
      Write-Log ("TASK 注销失败: " + $_.Exception.Message)
    }
  }
  catch {
    Write-Log ("TASK 不存在，跳过注销：" + $taskName)
  }
}

# --- 2. 链接还原为实体文件 ---
foreach ($link in $links) {
  try {
    $i = Get-ItemForce $link
    if (-not $i) {
      Write-Log "$link : 不存在，跳过"
      continue
    }
    # 用 Get-Item -Force 判断重解析点，Test-Path 对悬空链接会误判成不存在
    if (-not (Test-IsReparsePoint -Item $i)) {
      Write-Log "$link : 已是实体文件，跳过"
      continue
    }
    if (-not (Get-ItemForce $target)) {
      $i.Delete()
      Write-Log "$link : 悬空链接（目标缺失），已删除链接但无法还原内容"
      $failed++
      continue
    }
    $tmp = $link + '.restore.tmp'
    Copy-Item -LiteralPath $target -Destination $tmp -Force
    $i.Delete()
    Move-Item -LiteralPath $tmp -Destination $link -Force
    $ok = ((Get-FileHash -LiteralPath $link -Algorithm SHA256).Hash -eq (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash)
    Write-Log ("{0} : 已还原为实体文件  hash-match={1}" -f $link, $ok)
    if (-not $ok) { $failed++ }
  }
  catch {
    $failed++
    Write-Log ("$link : FAILED " + $_.Exception.Message)
  }
}

# --- 3. 卸载后校验：每个路径都不应再有重解析点残留 ---
foreach ($link in $links) {
  if (Test-IsReparsePoint -Item (Get-ItemForce $link)) {
    $failed++
    Write-Log ("VERIFY {0}: 仍有链接残留" -f $link)
  }
  else {
    Write-Log ("VERIFY {0}: 无链接残留" -f $link)
  }
}

# --- 4. 清理本地配置与日志；云盘目标文件按文档保留 ---
foreach ($f in @($ConfigPath, (Join-Path $syncDir 'guard.log'), (Join-Path $syncDir 'install-result.log'))) {
  if (Test-Path -LiteralPath $f) {
    try {
      Remove-Item -LiteralPath $f -Force -ErrorAction Stop
      Write-Log ("CLEAN 已永久删除 " + $f)
    }
    catch { $failed++; Write-Log ("CLEAN 失败 " + $f + " " + $_.Exception.Message) }
  }
}
$bakDir = Join-Path $syncDir 'backup'
if ($KeepBackup) {
  Write-Log ("BACKUP 已按 -KeepBackup 保留 " + $bakDir)
}
elseif (Test-Path -LiteralPath $bakDir) {
  try {
    Remove-Item -LiteralPath $bakDir -Recurse -Force -ErrorAction Stop
    Write-Log ("CLEAN 已永久删除快照目录 " + $bakDir)
  }
  catch { $failed++; Write-Log ("CLEAN 备份目录失败 " + $bakDir + " " + $_.Exception.Message) }
}

Write-Log ("=== DONE  failed=$failed ===")
if ($failed -gt 0) { exit 2 }
exit 0
