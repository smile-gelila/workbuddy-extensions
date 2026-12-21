<#
.SYNOPSIS
  models.json 同步链接守护：断链自愈、整文件按时间戳 LWW 覆盖（不按条目合并）、快照限量、心跳日志。

.DESCRIPTION
  由计划任务每隔数分钟调用。对每个被链接的配置路径检查它是否仍是符号链接：
    - 仍是链接且目标存在：通过（不校验指向是否等于配置的 target）
    - 仍是链接但目标缺失：报 ERROR（无残留内容可恢复）
    - 被应用写成了实体文件（断链）：本地比目标晚 2 秒以上才用本地整文件覆盖目标，否则保留目标，然后重建链接
  只读文件首尾字符判断写入是否完整，不解析 JSON 内容；密钥会读入内存但不解析、不打印、不写日志。
  每轮还会检查目标文件的容器结构：必须是对象结构 {"models":[...]}，发现裸数组就地包一层，
  改前写入快照目录，改后按文本级容器校验复核，不合规则还原。归一用字符串拼接，同样不解析内容。
  每轮写一条 HEARTBEAT，日志长期无更新即说明任务未运行。

.PARAMETER ConfigPath
  守护配置 JSON 路径，由 install_models_sync.ps1 生成，包含 target / links / backupRoot / logPath / keepSnapshots。
#>
[CmdletBinding()]
param(
  [string]$ConfigPath = (Join-Path $env:USERPROFILE '.workbuddy\sync\sync-config.json')
)

$helperPath = Join-Path $PSScriptRoot 'sync_helpers.ps1'
if (-not (Test-Path -LiteralPath $helperPath)) {
  $fbDir = Join-Path $env:USERPROFILE '.workbuddy\sync'
  New-Item -ItemType Directory -Force -Path $fbDir | Out-Null
  Add-Content -LiteralPath (Join-Path $fbDir 'guard.log') -Encoding UTF8 -Value ("[{0}] FATAL 缺少共享函数文件 sync_helpers.ps1" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
  exit 1
}
. $helperPath

$ErrorActionPreference = 'Stop'
# 任一链接 ERROR、STRUCT FAILED/ERROR、修复异常都置位；末尾据此决定退出码。
$script:failed = 0
$fallbackLog = Join-Path $env:USERPROFILE '.workbuddy\sync\guard.log'

if (-not (Test-Path -LiteralPath $ConfigPath)) {
  New-Item -ItemType Directory -Force -Path (Split-Path $fallbackLog -Parent) | Out-Null
  Add-Content -LiteralPath $fallbackLog -Encoding UTF8 -Value ("[{0}] FATAL 找不到配置 {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $ConfigPath)
  exit 1
}

try {
  $cfgText = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8
  $cfg = ConvertFrom-Json -InputObject $cfgText -ErrorAction Stop
}
catch {
  $fbDir = Split-Path $fallbackLog -Parent
  New-Item -ItemType Directory -Force -Path $fbDir | Out-Null
  Add-Content -LiteralPath $fallbackLog -Encoding UTF8 -Value ("[{0}] FATAL 配置文件 JSON 非法：{1} -> {2}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $ConfigPath, $_.Exception.Message)
  exit 1
}
if ($null -eq $cfg) {
  Add-Content -LiteralPath $fallbackLog -Encoding UTF8 -Value ("[{0}] FATAL 配置文件为空：{1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $ConfigPath)
  exit 1
}
$target     = [string]$cfg.target
$linkList   = @($cfg.links)
$backupRoot = [string]$cfg.backupRoot
$logPath    = [string]$cfg.logPath
$keepInvalid = $null
try { $keep = Get-KeepSnapshots $cfg } catch { $keep = 10; $keepInvalid = $_.Exception.Message }

New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
New-Item -ItemType Directory -Force -Path (Split-Path $logPath -Parent) | Out-Null

function Write-Log([string]$msg) {
  $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
  Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
}

if ($keepInvalid) {
  Write-Log ('FATAL keepSnapshots 配置非法：' + $keepInvalid + '（允许 0..N，负数无效）')
  exit 1
}

function Limit-Log {
  $fi = Get-Item -LiteralPath $logPath -ErrorAction SilentlyContinue
  if ($fi -and $fi.Length -gt 256KB) {
    $tail = Get-Content -LiteralPath $logPath -Tail 300
    Set-Content -LiteralPath $logPath -Value $tail -Encoding UTF8
  }
}

# 只看首尾字符，判断写入是否完整；不解析内容
function Test-Shape([string]$p) {
  try {
    $t = [IO.File]::ReadAllText($p).Trim()
    if ($t.Length -lt 2) { return $false }
    $a = $t[0]; $b = $t[$t.Length - 1]
    return ((($a -eq '[') -and ($b -eq ']')) -or (($a -eq '{') -and ($b -eq '}')))
  } catch { return $false }
}

function New-BackupDir([string]$tag) {
  $safe = ($tag -replace '[^\w\-]', '_')
  $d = Join-Path $backupRoot ((Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $safe)
  New-Item -ItemType Directory -Force -Path $d | Out-Null
  return $d
}

function Ensure-ParentDir([string]$p) {
  $parent = Split-Path $p -Parent
  if ($parent -and -not (Test-Path -LiteralPath $parent)) {
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
  }
}

# 结构合规：容器必须是对象结构 {"models":[...]}（与 normalize 共用 sync_helpers.ps1 的校验）。
# 裸数组就地包一层，用字符串拼接而不是 ConvertFrom-Json，既不解析内容也不打印密钥。
function Repair-Structure([string]$p) {
  if (-not (Get-ItemForce $p)) { Write-Log 'STRUCT ERROR 目标不存在'; $script:failed++; return }
  $t = ([IO.File]::ReadAllText($p)).TrimStart([char]0xFEFF).Trim()
  if ($t.Length -lt 2) { Write-Log 'STRUCT SKIP 目标为空，本轮不改动'; return }

  $a = $t[0]; $b = $t[$t.Length - 1]
  if (($a -eq '{') -and ($b -eq '}')) {
    # 首字符是 { 不再直接放行：{"foo":...} 属于结构不合规，必须计入失败
    if (-not (Test-ModelsContainerText $t)) {
      Write-Log 'STRUCT ERROR 对象容器缺少 models 数组，结构不合规'
      $script:failed++
    }
    return
  }
  if (-not (($a -eq '[') -and ($b -eq ']'))) {
    Write-Log 'STRUCT SKIP 首尾不是 [ ]，疑似写入未完成，本轮不改动'
    return
  }

  $bk = New-BackupDir 'structure'
  $snap = Join-Path $bk 'target-before-normalize.json'
  Copy-Item -LiteralPath $p -Destination $snap -Force

  $wrapped = "{`r`n  `"models`": " + $t + "`r`n}`r`n"
  [IO.File]::WriteAllText($p, $wrapped, (New-Object System.Text.UTF8Encoding($false)))

  if (-not (Test-ModelsContainer $p)) {
    Copy-Item -LiteralPath $snap -Destination $p -Force
    Write-Log 'STRUCT FAILED 写出后结构不合规，已还原原文件'
    $script:failed++
    return
  }
  Write-Log ('STRUCT 数组 -> 对象结构，已归一（快照 ' + (Split-Path $bk -Leaf) + '）')
}

function Limit-Backups {
  $dirs = @(Get-ChildItem -LiteralPath $backupRoot -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '^\d{8}-\d{6}-' } |
            Sort-Object Name -Descending)
  if ($dirs.Count -le $keep) { return }
  $dirs | Select-Object -Skip $keep | ForEach-Object {
    try {
      [IO.Directory]::Delete($_.FullName, $true)
      Write-Log ('PRUNE 已清理旧快照 ' + $_.Name)
    }
    catch {
      Write-Log ('PRUNE 失败 ' + $_.Name + ' ' + $_.Exception.Message)
      $script:failed++
    }
  }
}

foreach ($link in $linkList) {
  $name = Split-Path (Split-Path $link -Parent) -Leaf
  $movedBackup = $null
  try {
    # 不用 Test-Path：悬空链接必须按重解析点识别
    $li           = Get-ItemForce $link
    $linkExists   = $null -ne $li
    $linkIsRe     = Test-IsReparsePoint -Item $li
    $targetExists = $null -ne (Get-ItemForce $target)

    if ($linkIsRe) {
      if (-not $targetExists) {
        Write-Log "$name : ERROR 悬空链接且目标缺失，无残留内容可恢复"
        $script:failed++
      }
      # 仍是链接（含目标存在的正常链接）：本轮不做改动
      continue
    }

    if (-not $linkExists -and -not $targetExists) {
      Write-Log "$name : ERROR 链接与目标同时缺失，跳过"
      $script:failed++
      continue
    }

    if (-not $linkExists -and $targetExists) {
      Ensure-ParentDir $link
      Remove-ReparsePoint $link | Out-Null
      New-Item -ItemType SymbolicLink -Path $link -Target $target -Force | Out-Null
      Write-Log "$name : FIXED 链接缺失，已重建"
      continue
    }

    Write-Log "$name : BROKEN 检测到断链，按较新一侧整文件覆盖（不按条目合并）"

    if (-not $targetExists) {
      $bk = New-BackupDir $name
      Copy-Item -LiteralPath $link -Destination $target -Force
      $localBackup = Join-Path $bk 'local-real-file.json'
      Move-Item -LiteralPath $link -Destination $localBackup -Force
      $movedBackup = $localBackup
      Remove-ReparsePoint $link | Out-Null
      Ensure-ParentDir $link
      New-Item -ItemType SymbolicLink -Path $link -Target $target -Force | Out-Null
      Write-Log "$name : REBUILT 已用本地内容建立目标并重建链接"
      continue
    }

    if (-not (Test-Shape $link)) {
      Write-Log "$name : SKIP 本地文件疑似写入未完成，本轮不改动"
      continue
    }

    $lt = (Get-Item -LiteralPath $link -Force).LastWriteTime
    $tt = (Get-Item -LiteralPath $target -Force).LastWriteTime
    if ($lt -gt $tt.AddSeconds(2)) {
      $bk = New-BackupDir $name
      Copy-Item -LiteralPath $target -Destination (Join-Path $bk 'target-older.json') -Force
      Copy-Item -LiteralPath $link -Destination $target -Force
      Write-Log "$name : PUSH 本地较新，已覆盖目标"
    } else {
      $bk = New-BackupDir $name
      Copy-Item -LiteralPath $link -Destination (Join-Path $bk 'local-older.json') -Force
      Write-Log "$name : PULL 目标较新或同刻，保留目标内容"
    }

    $localBackup = Join-Path $bk 'local-real-file.json'
    Move-Item -LiteralPath $link -Destination $localBackup -Force
    $movedBackup = $localBackup
    Remove-ReparsePoint $link | Out-Null
    Ensure-ParentDir $link
    New-Item -ItemType SymbolicLink -Path $link -Target $target -Force | Out-Null
    Write-Log "$name : RELINKED 已重建符号链接"
  }
  catch {
    Write-Log ("$name : ERROR " + $_.Exception.Message)
    if ($movedBackup -and (Test-Path -LiteralPath $movedBackup) -and -not (Get-ItemForce $link)) {
      try {
        Move-Item -LiteralPath $movedBackup -Destination $link -Force
        Write-Log "$name : ROLLBACK 重建链接失败，已把本地实体文件放回原位"
      }
      catch { Write-Log ("$name : ROLLBACK 失败 " + $_.Exception.Message) }
    }
    $script:failed++
  }
}

# 结构合规自愈：目标文件必须是对象结构 {"models":[...]}，是裸数组就当场归一
try { Repair-Structure $target } catch { Write-Log ('STRUCT ERROR ' + $_.Exception.Message); $script:failed++ }

# 心跳：日志长期缺失或停更，说明任务未在运行；目标缺失时悬空链接不算正常
$targetOk = $null -ne (Get-ItemForce $target)
$okCount = 0
foreach ($hp in $linkList) {
  if ($targetOk -and (Test-IsReparsePoint -Item (Get-ItemForce $hp))) { $okCount++ }
}
Write-Log ("HEARTBEAT 链接正常 " + $okCount + "/" + $linkList.Count)
if ($linkList.Count -eq 0) {
  Write-Log 'HEARTBEAT 配置的 links 为空，请检查配置是否损坏'
  $script:failed++
}

Limit-Backups
Limit-Log

# 任一失败都必须反映到计划任务的 LastTaskResult，避免日志有 ERROR 却 exit 0
if ($script:failed -gt 0) {
  Write-Log ("GUARD FAILED failed=" + $script:failed)
  exit 1
}
exit 0
