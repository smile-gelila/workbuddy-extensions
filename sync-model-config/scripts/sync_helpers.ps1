<#
.SYNOPSIS
  共享帮助函数：由 install / guard / normalize / uninstall 共同 dot-source。

.DESCRIPTION
  集中以下逻辑，保证四个脚本对「悬空链接」「结构合规」「快照数量」「任务名」的判断一致：
    - Test-ModelsContainerText / Test-ModelsContainer：对象容器结构校验（文本级，不解析 JSON、不打印密钥）
    - Get-ItemForce / Test-IsReparsePoint / Remove-ReparsePoint：重解析点（含悬空链接）判断与删除
    - Get-KeepSnapshots：keepSnapshots 取值与范围校验（0 合法，负数非法）
    - Get-EffectiveTaskName：从配置读取任务名，避免硬编码默认值覆盖自定义名

  注意：UTF-8 BOM + LF 落盘；修改后必须复查 BOM。
#>

# wordbuddy-models.json 是历史兼容名（非笔误），两端与云盘一直沿用此文件名。
$script:ModelsFileName = 'wordbuddy-models.json'

# 文本级校验：首字符 {、尾字符 }，且存在值为数组的 models 键。
# 只做正则匹配，不 ConvertFrom-Json、不打印 apiKey。
function Test-ModelsContainerText([string]$text) {
  if ($null -eq $text) { return $false }
  $t = $text.TrimStart([char]0xFEFF).Trim()
  if ($t.Length -lt 2) { return $false }
  if ($t[0] -ne '{' -or $t[$t.Length - 1] -ne '}') { return $false }
  return [bool]($t -match '"models"\s*:\s*\[')
}

function Test-ModelsContainer([string]$path) {
  try {
    $i = Get-Item -LiteralPath $path -Force -ErrorAction Stop
    if (-not $i) { return $false }
    $raw = [IO.File]::ReadAllText($path)
    return Test-ModelsContainerText $raw
  } catch { return $false }
}

# Test-Path 对悬空符号链接返回 False；Get-Item -Force 能取到，必须统一用它。
function Get-ItemForce([string]$path) {
  if ([string]::IsNullOrWhiteSpace($path)) { return $null }
  return Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
}

function Test-IsReparsePoint {
  param([string]$Path, $Item = $null)
  if ([string]::IsNullOrWhiteSpace($Path) -and $null -eq $Item) { return $false }
  if ($null -eq $Item) { $Item = Get-ItemForce $Path }
  return [bool]($null -ne $Item -and ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint))
}

# 删除重解析点（含悬空链接），返回是否确实删除了一个重解析点。
function Remove-ReparsePoint([string]$path) {
  $i = Get-ItemForce $path
  if (Test-IsReparsePoint -Item $i) { $i.Delete(); return $true }
  return $false
}

# keepSnapshots=0 合法；负数非法。配置缺失该键时默认 10。
function Get-KeepSnapshots($cfg) {
  if ($null -ne $cfg -and $null -ne $cfg.keepSnapshots) {
    $k = [int]$cfg.keepSnapshots
    if ($k -lt 0) { throw 'keepSnapshots 不能为负数' }
    return $k
  }
  return 10
}

# 任务名以配置为准；仅显式传入 -TaskName 时才覆盖，不用硬编码默认值抹掉自定义名。
function Get-EffectiveTaskName($cfg, [string]$explicitName, [bool]$explicitProvided) {
  if ($explicitProvided) { return $explicitName }
  if ($null -ne $cfg -and ($cfg.PSObject.Properties.Name -contains 'taskName')) {
    $n = [string]$cfg.taskName
    if (-not [string]::IsNullOrWhiteSpace($n)) { return $n }
  }
  return 'WorkBuddy-CodeBuddy-Models-SyncGuard'
}
