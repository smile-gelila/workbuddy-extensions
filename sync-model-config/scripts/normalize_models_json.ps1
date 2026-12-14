<#
.SYNOPSIS
  把 models.json 归一为对象结构 {"models":[...]}。

.DESCRIPTION
  WorkBuddy 与 CodeBuddy 的 models.json 字段完全相同，容器固定统一为对象结构 {"models":[...]}。
  本脚本只做结构归一：裸数组 [...] 会被包成 {"models":[...]}；已经是对象结构则原样不动，连字节都不改。
  写前备份、写后回读校验，失败自动还原；不改动任何模型字段，不打印 apiKey。
  不需要管理员权限，可在勘察阶段直接运行。

.PARAMETER Path
  要归一的文件，通常是云盘里的实体文件 wordbuddy-models.json。
  省略时按 %USERPROFILE%\OneDrive → D:\OneDrive 的顺序查找；两处都没有就中断并提示「找不到 wordbuddy-models.json」。

.PARAMETER SyncDir
  备份与日志目录，默认 %USERPROFILE%\.workbuddy\sync。

.PARAMETER DryRun
  只报告结构，不写文件。

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File ".\normalize_models_json.ps1"
  （省略 -Path，自动在两个候选云盘目录里定位 wordbuddy-models.json）
#>
[CmdletBinding()]
param(
  [string]$Path = '',
  [string]$SyncDir = (Join-Path $env:USERPROFILE '.workbuddy\sync'),
  [switch]$DryRun
)

$helperPath = Join-Path $PSScriptRoot 'sync_helpers.ps1'
if (-not (Test-Path -LiteralPath $helperPath)) { Write-Host 'ABORT 缺少共享函数文件 sync_helpers.ps1'; exit 1 }
. $helperPath

$ErrorActionPreference = 'Continue'
$stamp     = Get-Date -Format 'yyyyMMdd-HHmmss'
$logPath   = Join-Path $SyncDir 'normalize.log'
$backupDir = Join-Path $SyncDir ('backup\' + $stamp)

function Write-Log([string]$msg) {
  New-Item -ItemType Directory -Force -Path $SyncDir | Out-Null
  $line = "[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg
  Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
  Write-Host $line
}

# 云盘目录只有两个候选，按 %USERPROFILE%\OneDrive → D:\OneDrive 顺序找；都没有就中断，不新建、不换目录
# 文件名 wordbuddy-models.json 是历史兼容名（非笔误），全项目统一沿用。
if ([string]::IsNullOrWhiteSpace($Path)) {
  $cloudDirs = @((Join-Path $env:USERPROFILE 'OneDrive'), 'D:\OneDrive')
  foreach ($d in $cloudDirs) {
    $p = Join-Path $d $script:ModelsFileName
    if (Test-Path -LiteralPath $p) { $Path = $p; break }
  }
  if (-not $Path) {
    Write-Log ('ABORT 找不到 wordbuddy-models.json：已查 ' + ($cloudDirs -join ' ; '))
    exit 1
  }
  Write-Log ('TARGET 自动定位 ' + $Path)
}
$full = [IO.Path]::GetFullPath($Path)

if (-not (Test-Path -LiteralPath $full)) {
  Write-Log "ABORT 文件不存在：$full"
  exit 2
}

$raw = [IO.File]::ReadAllText($full, [Text.Encoding]::UTF8)
$txt = ($raw.TrimStart([char]0xFEFF)).Trim()
if ($txt.Length -eq 0) {
  Write-Log "ABORT 文件为空，不处理：$full"
  exit 3
}

# 结构判定看首字符：ConvertFrom-Json -InputObject '[{"id":"a"}]' 返回数组（-is [Array] 为真）；
# 真正会多包一层的是管道写法 @($text | ConvertFrom-Json)：条目数变 1、内容被套成两层数组。
$first = $txt.Substring(0, 1)

if ($first -eq '{') {
  try { $obj = ConvertFrom-Json -InputObject $txt -ErrorAction Stop }
  catch { Write-Log ('ABORT JSON 非法，无法解析对象结构，未改动：' + $_.Exception.Message); exit 4 }
  if ($null -eq $obj) { Write-Log 'ABORT JSON 非法（解析结果为空），未改动'; exit 4 }
  $keys = @($obj.PSObject.Properties.Name)
  if (($keys -notcontains 'models') -or -not (Test-ModelsContainerText $txt)) {
    Write-Log ("ABORT 结构不合规：根对象没有 models 数组，未改动：根键=" + ($keys -join ','))
    exit 4
  }
  if ($null -eq $obj.models) {
    Write-Log 'ABORT 结构不合规：models 为 null，未改动'
    exit 4
  }
  Write-Log ("OK 已是对象结构，未改动  models=" + @($obj.models).Count + "  " + $full)
  exit 0
}

if ($first -ne '[') {
  Write-Log "ABORT 既不是数组也不是对象（首字符 '$first'），未改动：$full"
  exit 4
}

try { $parsed = ConvertFrom-Json -InputObject $txt -ErrorAction Stop }
catch { Write-Log ('ABORT JSON 非法，无法解析裸数组，未改动：' + $_.Exception.Message); exit 4 }
# $null 被 @() 包起来会算成 1 个元素，必须先显式判空
if ($null -eq $parsed) { Write-Log 'ABORT JSON 非法（解析结果为空），未改动'; exit 4 }
$items  = @($parsed)
$count  = $items.Count
if ($count -eq 0 -or ($count -eq 1 -and $null -eq $items[0])) {
  Write-Log 'ABORT 数组为空，拒绝写出空的 models'
  exit 5
}

$hBefore = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash
$lenBefore = (Get-Item -LiteralPath $full -Force).Length

if ($DryRun) {
  Write-Log ("DRYRUN 结构=裸数组，需要归一  models=$count  SHA256=" + $hBefore.Substring(0, 16))
  exit 0
}

New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
$bak = Join-Path $backupDir ((Split-Path $full -Leaf) + '.bak')
Copy-Item -LiteralPath $full -Destination $bak -Force
Write-Log ("BACKUP " + $bak)

try {
  # 与 install 脚本同一写法：单条时手工拼数组，避免 ConvertTo-Json 把 1 元素数组压成对象
  if ($count -eq 1) {
    $one  = $items[0] | ConvertTo-Json -Depth 12
    $json = "{`r`n  `"models`": [`r`n" + $one + "`r`n  ]`r`n}`r`n"
  } else {
    $json = ([pscustomobject]@{ models = $items } | ConvertTo-Json -Depth 12)
  }
  [IO.File]::WriteAllText($full, $json, (New-Object System.Text.UTF8Encoding($false)))

  $back = ([IO.File]::ReadAllText($full, [Text.Encoding]::UTF8).TrimStart([char]0xFEFF)).Trim()
  if (-not (Test-ModelsContainerText $back)) { throw '结构不合规：写出后不是含 models 数组的对象容器' }
  try { $chk = ConvertFrom-Json -InputObject $back -ErrorAction Stop }
  catch { throw ('JSON 非法：写出后的内容无法解析 -> ' + $_.Exception.Message) }
  if (@($chk.models).Count -ne $count) { throw ('结构不合规：写出后条目数不一致：' + @($chk.models).Count + ' != ' + $count) }
}
catch {
  Copy-Item -LiteralPath $bak -Destination $full -Force
  $kind = if ($_.Exception.Message -like 'JSON 非法*') { 'JSON 非法' } else { '结构不合规' }
  Write-Log ('FAILED 已还原原文件（' + $kind + '）：' + $_.Exception.Message)
  exit 6
}

$hAfter = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash
Write-Log ("DONE 数组 -> 对象结构  models=$count  Size=$lenBefore->$((Get-Item -LiteralPath $full -Force).Length)  SHA256=" + $hAfter.Substring(0, 16))
exit 0
