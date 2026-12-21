<#
.SYNOPSIS
  纯 PowerShell 断言测试（不依赖 Pester），覆盖关键回归点与版本一致性。

.DESCRIPTION
  只做内存计算、源码静态断言与共享函数直测；不创建符号链接、不注册计划任务、
  不替换任何真实 models.json。运行方式：
    powershell -NoProfile -ExecutionPolicy Bypass -File tests\run-tests.ps1
#>
$ErrorActionPreference = 'Stop'

$helperPath = Join-Path $PSScriptRoot '..\scripts\sync_helpers.ps1'
if (-not (Test-Path -LiteralPath $helperPath)) { Write-Host 'FATAL 缺少 sync_helpers.ps1'; exit 1 }
. $helperPath

$script:passed = 0
$script:failed = 0

function Assert-True([bool]$condition, [string]$name) {
  if ($condition) {
    $script:passed++
    Write-Host ("PASS  " + $name)
  }
  else {
    $script:failed++
    Write-Host ("FAIL  " + $name)
  }
}
function Assert-Equal($expected, $actual, [string]$name) {
  Assert-True ($expected -eq $actual) ($name + "  (expected=" + $expected + " actual=" + $actual + ")")
}

Write-Host '--- 1. 单元素数组 ---'
# PS 5.1 与 PS 7 对单元素 JSON 数组的返回类型不同；这里只固定不随版本变化的契约：
# @() 后条目数为 1，且归一写出的对象容器仍含 1 个模型。
$one = ConvertFrom-Json -InputObject '[{"id":"a"}]' -ErrorAction Stop
$items = @($one)
Assert-Equal 1 $items.Count '单元素数组经 @() 后条目数为 1'
$oneJson = "{`r`n  `"models`": [`r`n" + ($items[0] | ConvertTo-Json -Depth 12) + "`r`n  ]`r`n}`r`n"
Assert-True (Test-ModelsContainerText $oneJson) '单元素数组归一写出后通过结构校验'
Assert-Equal 1 @((ConvertFrom-Json -InputObject $oneJson -ErrorAction Stop).models).Count '单元素数组归一后条目数仍为 1'

Write-Host '--- 2. 非法 JSON 与 $null 计数 ---'
$badJsonThrew = $false
try { $null = ConvertFrom-Json -InputObject '{ "models": [ }' -ErrorAction Stop } catch { $badJsonThrew = $true }
Assert-True $badJsonThrew '非法 JSON 在 -ErrorAction Stop 下抛异常'
$nullParsed = ConvertFrom-Json -InputObject 'null' -ErrorAction Stop
Assert-Equal 1 @($nullParsed).Count '$null 被 @() 包起来确实算 1 个元素（需显式判空）'
Assert-True ($null -eq $nullParsed) '解析结果 $null 可被显式识别'

Write-Host '--- 3. keepSnapshots 取值与范围 ---'
Assert-Equal 0 (Get-KeepSnapshots ([pscustomobject]@{ keepSnapshots = 0 })) 'keepSnapshots=0 合法且返回 0'
Assert-Equal 10 (Get-KeepSnapshots ([pscustomobject]@{})) '配置缺键时默认 10'
$negativeThrew = $false
try { Get-KeepSnapshots ([pscustomobject]@{ keepSnapshots = -1 }) | Out-Null } catch { $negativeThrew = $true }
Assert-True $negativeThrew 'keepSnapshots 负数报错'

Write-Host '--- 4. 悬空链接判断（用 mock item，不实际建链接）---'
$reparseItem = [pscustomobject]@{ Attributes = [IO.FileAttributes]::ReparsePoint }
$normalItem  = [pscustomobject]@{ Attributes = [IO.FileAttributes]::Normal }
$mixedItem   = [pscustomobject]@{ Attributes = ([IO.FileAttributes]::ReparsePoint -bor [IO.FileAttributes]::Archive) }
Assert-True (Test-IsReparsePoint -Item $reparseItem) '含 ReparsePoint 属性识别为重解析点（含悬空链接）'
Assert-True (-not (Test-IsReparsePoint -Item $normalItem)) '实体文件不误判为链接'
Assert-True (Test-IsReparsePoint -Item $mixedItem) '组合属性含 ReparsePoint 仍识别'
Assert-True (-not (Test-IsReparsePoint -Item $null)) '$null item 返回 false 而非异常'

Write-Host '--- 5. 自定义 TaskName ---'
$cfgCustom = [pscustomobject]@{ taskName = 'My-Custom-Guard' }
Assert-Equal 'My-Custom-Guard' (Get-EffectiveTaskName $cfgCustom '' $false) '从配置读取自定义任务名'
Assert-Equal 'CLI-Override' (Get-EffectiveTaskName $cfgCustom 'CLI-Override' $true) '显式 -TaskName 覆盖配置'
Assert-Equal 'WorkBuddy-CodeBuddy-Models-SyncGuard' (Get-EffectiveTaskName ([pscustomobject]@{}) '' $false) '旧配置缺键回退默认值'

Write-Host '--- 6. 结构合规统一校验 ---'
Assert-True (Test-ModelsContainerText '{"models":[{"id":"a"}]}') '合规对象容器通过'
Assert-True (-not (Test-ModelsContainerText '{"foo":1}')) '{"foo":...} 被拒绝'
Assert-True (-not (Test-ModelsContainerText '[{"id":"a"}]')) '裸数组不算合规容器'
Assert-True (-not (Test-ModelsContainerText '{')) '半截文件被拒绝'
Assert-True (Test-ModelsContainerText ([char]0xFEFF + '{"models": []}')) '带 BOM 的对象容器通过'

Write-Host '--- 7. 源码静态断言（不触碰系统状态）---'
$scriptsDir = Join-Path $PSScriptRoot '..\scripts'
$installSrc = Get-Content -LiteralPath (Join-Path $scriptsDir 'install_models_sync.ps1') -Raw -Encoding UTF8
$guardSrc   = Get-Content -LiteralPath (Join-Path $scriptsDir 'models_link_guard.ps1') -Raw -Encoding UTF8
$normSrc    = Get-Content -LiteralPath (Join-Path $scriptsDir 'normalize_models_json.ps1') -Raw -Encoding UTF8
$uninstSrc  = Get-Content -LiteralPath (Join-Path $scriptsDir 'uninstall_models_sync.ps1') -Raw -Encoding UTF8

$preIdx = $installSrc.IndexOf('New-Item -ItemType SymbolicLink -Path $probe')
$dirIdx = $installSrc.IndexOf('New-Item -ItemType Directory -Force -Path $SyncDir')
Assert-True ($preIdx -ge 0 -and $dirIdx -ge 0 -and $preIdx -lt $dirIdx) 'install 符号链接预检早于任何目录/日志/备份写入'
Assert-True ($installSrc -notmatch 'IsInRole') 'install 不再硬检查 Administrator 角色（支持开发者模式）'
Assert-True ($installSrc -match 'PARTIAL') 'install 部分成功状态写入日志'
Assert-True ($installSrc -match 'if \(-not \$ok\) \{ \$failed\+\+ \}') 'install 验收 LinkOk=False 计入 failed'
Assert-True ($installSrc -match 'version\s*=' -and $installSrc -match 'taskName\s*=' -and $installSrc -match 'guardPath\s*=' -and $installSrc -match 'syncDir\s*=') 'install 配置写入 version/taskName/guardPath/syncDir'

Assert-True ($guardSrc -match '\$script:failed') 'guard 维护 failed 计数'
Assert-True ($guardSrc -match 'if \(\$script:failed -gt 0\)[\s\S]*exit 1') 'guard 有失败时 exit 1'
Assert-True ($guardSrc -notmatch 'Test-Path -LiteralPath \$link') 'guard 链接判断不再使用 Test-Path'
Assert-True ($guardSrc -match 'Get-KeepSnapshots') 'guard 使用共享 keepSnapshots 解析'
Assert-True ($guardSrc -match 'Test-ModelsContainerText') 'guard 使用共享结构校验（拦住 {"foo":...}）'
Assert-True ($guardSrc -match '整文件按时间戳 LWW 覆盖') 'guard synopsis 改为整文件 LWW 措辞'

Assert-True ($normSrc -match 'JSON 非法' -and $normSrc -match '结构不合规') 'normalize 区分 JSON 非法与结构不合规'
Assert-True ($normSrc -match 'Test-ModelsContainerText') 'normalize 使用共享结构校验'
Assert-True ($normSrc -match 'ConvertFrom-Json -InputObject \$txt -ErrorAction Stop') 'normalize 解析带 -ErrorAction Stop'
Assert-True ($normSrc -notmatch 'PS 5\.1 会把单元素 JSON 数组反序列化成单个对象') 'normalize 已移除错误的 PS 5.1 技术说明'

$stopIdx = $uninstSrc.IndexOf('Stop-ScheduledTask')
$unregIdx = $uninstSrc.IndexOf('Unregister-ScheduledTask')
Assert-True ($stopIdx -ge 0 -and $unregIdx -gt $stopIdx) 'uninstall 先 Stop-ScheduledTask 再删除任务'
Assert-True ($uninstSrc -match 'Get-EffectiveTaskName') 'uninstall 从配置读取任务名'
Assert-True ($uninstSrc -match 'VERIFY .*仍有链接残留') 'uninstall 卸载后校验链接残留'
Assert-True ($uninstSrc -match 'KeepBackup') 'uninstall 实现 -KeepBackup'
Assert-True ($uninstSrc -match 'uninstall-result\.log') 'uninstall 落盘日志'
Assert-True ($uninstSrc -match 'Test-IsReparsePoint') 'uninstall 用重解析点判断（含悬空链接）'
Assert-True ($uninstSrc -match 'TASK 未删除') 'uninstall 非管理员时明确报告任务未删并中止'
Assert-True ($uninstSrc -match 'Remove-Item -LiteralPath \$ConfigPath|Remove-Item -LiteralPath \$f') 'uninstall 清理本地配置/日志'

Write-Host '--- 8. 版本一致与健壮性加固 ---'
$skillMd = Get-Content -LiteralPath (Join-Path $PSScriptRoot '..\SKILL.md') -Raw -Encoding UTF8
$mVer    = [regex]::Match($skillMd, '(?m)^version:\s*(\S+)\s*$')
$mCfgVer = [regex]::Match($installSrc, "version\s*=\s*'([^']+)'")
Assert-True ($mVer.Success -and $mCfgVer.Success -and ($mVer.Groups[1].Value -eq $mCfgVer.Groups[1].Value)) 'SKILL.md 版本与脚本写入的配置版本一致'
Assert-True ($skillMd -match '(?m)^description:\s*"') 'SKILL.md frontmatter 带 description'
Assert-True ($installSrc -match 'New-Item -ItemType Directory -Force -Path \$parentDir') 'install 在建链接前自动创建缺失的父目录'
Assert-True ($guardSrc -match 'function Ensure-ParentDir') 'guard 提供父目录自动创建函数'
Assert-True ($guardSrc -match '\$movedBackup = \$localBackup') 'guard 记录已移走的本地实体文件以便回滚'
Assert-True ($guardSrc -match 'ROLLBACK 重建链接失败，已把本地实体文件放回原位') 'guard 重建链接失败时回滚本地实体文件'
Assert-True ($guardSrc -match 'if \(\$targetOk -and \(Test-IsReparsePoint') 'guard 心跳只统计目标存在的有效链接'
$adminIdx = $uninstSrc.IndexOf('TASK 未删除')
$writeIdx = $uninstSrc.IndexOf("Add-Member -NotePropertyName 'taskName'")
Assert-True ($adminIdx -ge 0 -and $writeIdx -gt $adminIdx) 'uninstall 非管理员有任务时早于配置写回/停任务即中止'
Assert-True ($uninstSrc -match '本次未做任何改动') 'uninstall 非管理员中止时不做任何改动'
Assert-True ($uninstSrc -match 'normalize\.log') 'uninstall 清理 normalize.log'

Write-Host ("=== TESTS passed=" + $script:passed + " failed=" + $script:failed + " ===")
if ($script:failed -gt 0) { exit 1 }
exit 0
