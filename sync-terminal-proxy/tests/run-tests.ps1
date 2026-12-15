<#
.SYNOPSIS
  sync-terminal-proxy 的纯 PowerShell 断言测试（不依赖 Pester）。

.DESCRIPTION
  覆盖：版本一致性、模板结构、注册表值归一、受管代码块、JSONC 外科清理，
  以及临时沙箱里的安装 / 幂等 / 状态 / 漂移 / 卸载 / 预演 / 备份流程。
  不会读写真实用户配置，也不会修改真实注册表。运行方式：
    powershell -NoProfile -ExecutionPolicy Bypass -File tests\run-tests.ps1
#>
$ErrorActionPreference = 'Stop'

$skillRoot = Split-Path -Path $PSScriptRoot -Parent
$helperPath = Join-Path (Join-Path $skillRoot 'scripts') 'proxy_helpers.ps1'
$mainScript = Join-Path (Join-Path $skillRoot 'scripts') 'sync_terminal_proxy.ps1'
if (-not (Test-Path -LiteralPath $helperPath -PathType Leaf)) { Write-Host 'FATAL 缺少 scripts/proxy_helpers.ps1'; exit 1 }
if (-not (Test-Path -LiteralPath $mainScript -PathType Leaf)) { Write-Host 'FATAL 缺少 scripts/sync_terminal_proxy.ps1'; exit 1 }
. $helperPath

$script:Passed = 0
$script:Failed = 0

function Assert-True {
    param([bool]$Condition, [string]$Name)
    if ($Condition) {
        $script:Passed++
        Write-Host ("PASS  " + $Name)
    }
    else {
        $script:Failed++
        Write-Host ("FAIL  " + $Name)
    }
}

function Assert-Equal {
    param($Expected, $Actual, [string]$Name)
    Assert-True ($Expected -eq $Actual) ($Name + "  (expected=" + $Expected + " actual=" + $Actual + ")")
}

function Invoke-Main {
    param([hashtable]$Parameters)
    $raw = & $mainScript @Parameters 6>&1
    $code = $LASTEXITCODE
    $text = (@($raw | ForEach-Object { $_.ToString() }) -join "`n")
    return [pscustomobject]@{ Code = $code; Text = $text }
}

function Merge-Params {
    param([hashtable]$Base, [hashtable]$Extra)
    $merged = @{}
    foreach ($k in $Base.Keys) { $merged[$k] = $Base[$k] }
    foreach ($k in $Extra.Keys) { $merged[$k] = $Extra[$k] }
    return $merged
}

function New-Sandbox {
    $root = Join-Path ([System.IO.Path]::GetTempPath()) ('sync-terminal-proxy-tests-' + [Guid]::NewGuid().ToString('N'))
    $connectExe = Join-Path (Join-Path (Join-Path (Join-Path $root 'Program Files') 'Git') 'ucrt64\bin') 'connect.exe'
    $sandbox = [pscustomobject]@{
        Root        = $root
        Home        = Join-Path $root 'home'
        Msys2       = Join-Path $root 'msys64'
        PsProfile   = Join-Path (Join-Path (Join-Path $root 'Documents') 'PowerShell') 'profile.ps1'
        VsCode      = Join-Path (Join-Path $root 'Code') 'User'
        ConnectExe  = $connectExe
    }
    [void](New-Item -ItemType Directory -Path $sandbox.Home -Force)
    [void](New-Item -ItemType Directory -Path (Join-Path (Join-Path $sandbox.Msys2 'etc') 'profile.d') -Force)
    [void](New-Item -ItemType Directory -Path (Split-Path $sandbox.PsProfile -Parent) -Force)
    [void](New-Item -ItemType Directory -Path $sandbox.VsCode -Force)
    [void](New-Item -ItemType Directory -Path (Split-Path $connectExe -Parent) -Force)
    Write-TextFile $connectExe 'stub connect.exe'
    return $sandbox
}

function Get-CommonArgs {
    param($Sandbox)
    return @{
        UserHome          = $Sandbox.Home
        Msys2Root         = $Sandbox.Msys2
        PowerShellProfile = $Sandbox.PsProfile
        VsCodeUserDir     = $Sandbox.VsCode
        ConnectExe        = $Sandbox.ConnectExe
    }
}

# ---------------------------------------------------------------------------
Write-Host '--- 1. 版本与模板 ---'
$skillMd = Read-TextFile (Join-Path $skillRoot 'SKILL.md')
$skillVersion = ''
if ($skillMd -and $skillMd -match '(?m)^version:\s*([0-9]+\.[0-9]+\.[0-9]+)\s*$') { $skillVersion = $Matches[1] }
Assert-Equal $skillVersion $script:SyncTerminalProxyVersion 'SKILL.md frontmatter version 与脚本常量一致'

$shellTemplate = ConvertTo-LfNewlines (Read-TextFile (Join-Path (Join-Path $skillRoot 'assets') 'system-proxy.sh'))
$psTemplate = ConvertTo-LfNewlines (Read-TextFile (Join-Path (Join-Path $skillRoot 'assets') 'powershell-profile.ps1'))
Assert-True ($shellTemplate.Contains('/proc/registry')) 'Shell 模板通过 /proc/registry 读取注册表'
Assert-True ($shellTemplate.Contains('/usr/bin/od')) 'Shell 模板使用绝对路径工具，兼容最小 PATH'
Assert-True ($shellTemplate.Contains('SYSTEM_PROXY_SYNC=1')) 'Shell 模板导出 SYSTEM_PROXY_SYNC 标记'
Assert-True ($shellTemplate.Contains('AutoConfigURL')) 'Shell 模板读取 AutoConfigURL'
Assert-True (-not $shellTemplate.Contains("`r")) 'Shell 模板统一使用 LF'
Assert-True ($psTemplate.StartsWith('# >>> sync-terminal-proxy: powershell >>>')) 'PowerShell 模板以受管块起始标记开头'
Assert-True ($psTemplate.TrimEnd("`n").EndsWith('# <<< sync-terminal-proxy: powershell <<<')) 'PowerShell 模板以受管块结束标记收尾'
Assert-True ($psTemplate.Contains('SYSTEM_PROXY_SYNC')) 'PowerShell 模板包含同步标记逻辑'
Assert-True ($psTemplate.Contains('Invoke-WebRequest')) 'PowerShell 模板说明原生命令走 HttpClient 代理'

# ---------------------------------------------------------------------------
Write-Host '--- 2. 注册表值归一 ---'
Assert-Equal 'http://proxy.local:8080' (ConvertTo-ProxyUrl 'proxy.local:8080' 'http') 'ConvertTo-ProxyUrl 补全协议'
Assert-Equal 'socks5://127.0.0.1:1080' (ConvertTo-ProxyUrl 'socks5://127.0.0.1:1080' 'socks5') 'ConvertTo-ProxyUrl 保留已有协议'
Assert-Equal $null (ConvertTo-ProxyUrl '   ' 'http') 'ConvertTo-ProxyUrl 空白返回 null'

Assert-Equal 'a.local:8080' (Get-ProxyEntryForScheme 'http' 'http=a.local:8080;https=b.local:8443') '按协议取代理 1'
Assert-Equal 'b.local:8443' (Get-ProxyEntryForScheme 'HTTPS' 'http=a.local:8080;https=b.local:8443') '按协议取代理（大小写不敏感）'
Assert-Equal '127.0.0.1:7890' (Get-ProxyEntryForScheme 'ftp' '127.0.0.1:7890') '旧式 host:port 适用于所有协议'
Assert-Equal $null (Get-ProxyEntryForScheme 'socks' 'http=a.local:8080') '缺少协议项返回 null'

$no = ConvertTo-NoProxyList '<local>;localhost;10.*;192.168.*;*.corp.example;10.*'
Assert-Equal 'localhost,127.0.0.1,::1,10.*,192.168.*,*.corp.example' $no 'ProxyOverride 归一：默认回环、去重、跳过 <local>'

$snap = ConvertFrom-ProxyRegistryValues 1 'http=proxy.local:8080;https=proxy.local:8443;ftp=ftp.local:2121' 'localhost;10.*' 'http://pac.local/proxy.pac'
Assert-True $snap.Enabled '快照 Enabled=true'
Assert-Equal 'http://proxy.local:8080' $snap.HttpProxy '快照 http 代理'
Assert-Equal 'http://proxy.local:8443' $snap.HttpsProxy '快照 https 代理'
Assert-Equal 'http://ftp.local:2121' $snap.FtpProxy '快照 ftp 代理'
Assert-Equal 'localhost,127.0.0.1,::1,10.*' $snap.NoProxy '快照 no_proxy'
Assert-Equal 'http://pac.local/proxy.pac' $snap.PacUrl '快照 PAC'
Assert-True ($null -eq $snap.AllProxy) '同时存在 http/https 时不设置 all_proxy'

$snapOff = ConvertFrom-ProxyRegistryValues 0 'http=proxy.local:8080' 'localhost' ''
Assert-True (-not $snapOff.Enabled) 'ProxyEnable=0 时快照未启用'
Assert-True ($null -eq $snapOff.HttpProxy) '禁用时忽略 ProxyServer'
Assert-True ($null -eq $snapOff.NoProxy) '禁用时不生成 no_proxy'

$snapSocks = ConvertFrom-ProxyRegistryValues 1 'socks=127.0.0.1:1080' '' ''
Assert-Equal 'socks5://127.0.0.1:1080' $snapSocks.AllProxy '仅 SOCKS 时回退为 all_proxy'
Assert-True ($null -eq $snapSocks.HttpProxy) '仅 SOCKS 时不设置 http_proxy'

$snapLegacy = ConvertFrom-ProxyRegistryValues '0x1' '127.0.0.1:7890' '' ''
Assert-Equal 'http://127.0.0.1:7890' $snapLegacy.HttpProxy '旧式 ProxyServer 同时用于 http'
Assert-Equal 'http://127.0.0.1:7890' $snapLegacy.HttpsProxy '旧式 ProxyServer 同时用于 https'
Assert-Equal 'http://127.0.0.1:7890' $snapLegacy.FtpProxy '旧式 ProxyServer 同时用于 ftp'

# ---------------------------------------------------------------------------
Write-Host '--- 3. 受管代码块与 Shell 加载行 ---'
$block = "# >>> sync-terminal-proxy: git-bash >>>`n# line`n. foo`n# <<< sync-terminal-proxy: git-bash <<<"
$t1 = Set-ManagedBlock '' 'git-bash' $block
Assert-True ((Test-ManagedBlock $t1 'git-bash') -and $t1.EndsWith("`n")) '空文本写入受管块'

$custom = "# my rc`nexport KEEP=1`n"
$t2 = Set-ManagedBlock $custom 'git-bash' $block
Assert-True ($t2.StartsWith($custom)) '追加受管块不破坏原有内容'
Assert-Equal 1 ([regex]::Matches($t2, '>>> sync-terminal-proxy: git-bash >>>').Count) '追加后只出现一个起始标记'

$block2 = "# >>> sync-terminal-proxy: git-bash >>>`n. bar`n# <<< sync-terminal-proxy: git-bash <<<"
$t3 = Set-ManagedBlock $t2 'git-bash' $block2
Assert-True ($t3.Contains('. bar') -and -not $t3.Contains('. foo')) '受管块内容变化时原位替换'
Assert-Equal $t3 (Set-ManagedBlock $t3 'git-bash' $block2) '受管块重复写入幂等'
Assert-Equal (ConvertTo-LfNewlines $custom).Trim() ((Remove-ManagedBlock $t3 'git-bash')).Trim() '移除受管块恢复原有内容'

$crlf = "line1`r`nline2`r`n"
$tCrlf = Set-ManagedBlock $crlf 'git-bash' $block
Assert-True ($tCrlf.Contains("line1`r`nline2`r`n") -and $tCrlf.Contains("# >>> sync-terminal-proxy: git-bash >>>`r`n")) 'CRLF 文件追加受管块保持 CRLF'
$tCrlf2 = Set-ManagedBlock $tCrlf 'git-bash' $block2
Assert-True (-not ($tCrlf2 -replace "`r`n", '').Contains("`n")) 'CRLF 文件替换受管块后不混入裸 LF'
Assert-Equal (ConvertTo-LfNewlines $crlf).Trim() ((ConvertTo-LfNewlines (Remove-ManagedBlock $tCrlf2 'git-bash')).Trim()) 'CRLF 文件移除受管块恢复原文风格'

Assert-True (Test-ScriptSourceLine '[ -r "$HOME/.system-proxy.sh" ] && . "$HOME/.system-proxy.sh"' '.system-proxy.sh') '识别旧式 Git Bash 加载行'
Assert-True (Test-ScriptSourceLine "if [ -r /etc/profile.d/zz-system-proxy.sh ]; then`n  . /etc/profile.d/zz-system-proxy.sh`nfi" 'zz-system-proxy.sh') '识别 MSYS2 加载行'
Assert-True (-not (Test-ScriptSourceLine '# . ~/.system-proxy.sh' '.system-proxy.sh')) '注释中的加载行不算'
Assert-True (Test-ProxyOnlyHookFile "# comment`n[ -r `"`$HOME/.system-proxy.sh`" ] && . `"`$HOME/.system-proxy.sh`"`n" '.system-proxy.sh') '识别纯代理旧式钩子文件'
Assert-True (-not (Test-ProxyOnlyHookFile "export KEEP=1`n. ~/.system-proxy.sh`n" '.system-proxy.sh')) '含其它内容的钩子文件不算纯代理文件'

# ---------------------------------------------------------------------------
Write-Host '--- 4. VS Code JSONC 清理 ---'
$jsoncPartial = @'
{
    // top comment stays
    "editor.fontSize": 14,
    "terminal.integrated.env.windows": {
        "HTTP_PROXY": "socks5://127.0.0.1:11000",
        "https_proxy": "socks5://127.0.0.1:11000", // inline comment
        "NO_PROXY": "localhost,127.0.0.1",
        "PATH_EXTRA": "/custom/bin"
    },
    "files.autoSave": "afterDelay",
    "custom": "value with } brace and \"quote\""
}
'@
$r1 = Repair-VsCodeSettingsText $jsoncPartial
Assert-True $r1.Changed '部分代理键触发清理'
Assert-Equal 3 $r1.RemovedKeys.Count '部分清理移除 3 个代理键'
Assert-True ($r1.Text.Contains('"PATH_EXTRA"')) '保留同一对象内的非代理环境变量'
Assert-True (-not $r1.Text.Contains('HTTP_PROXY') -and -not $r1.Text.Contains('https_proxy') -and -not $r1.Text.Contains('NO_PROXY')) '代理键全部移除'
Assert-True ($r1.Text.Contains('// top comment stays')) '保留文件顶部注释'
Assert-True ($r1.Text.Contains('"files.autoSave": "afterDelay"')) '保留后续配置项'
Assert-True ($r1.Text.Contains('value with } brace and \"quote\"')) '字符串中的花括号与转义引号不影响扫描'
Assert-True (-not (Repair-VsCodeSettingsText $r1.Text).Changed) '清理后再次清理幂等'
$envObjAfter = $null
$rootAfter = Get-JsoncRootObject $r1.Text
foreach ($m in $rootAfter.Members) { if ($m.Name -ieq 'terminal.integrated.env.windows') { $envObjAfter = Get-JsoncObjectMembers $r1.Text $m.ValueStart } }
Assert-Equal 1 $envObjAfter.Members.Count '清理后 env 对象仍可解析且只含 1 项'

$jsoncAllProxy = @'
{
    "a": 1,
    "terminal.integrated.env.windows": {
        "HTTP_PROXY": "http://127.0.0.1:11000",
        "HTTPS_PROXY": "http://127.0.0.1:11000",
        "NO_PROXY": "localhost"
    },
    "b": 2
}
'@
$r2 = Repair-VsCodeSettingsText $jsoncAllProxy
Assert-True $r2.Changed '全部为代理键时触发清理'
Assert-True (-not $r2.Text.Contains('terminal.integrated.env.windows')) '全部为代理键时整项移除'
Assert-True ($r2.Text.Contains('"a": 1') -and $r2.Text.Contains('"b": 2')) '整项移除后相邻配置项完好'
Assert-True (-not (Repair-VsCodeSettingsText $r2.Text).Changed) '整项移除后再次清理幂等'

$jsoncInline = '{"terminal.integrated.env.windows": {"HTTP_PROXY":"x","KEEP":"y"}, "x": 1}'
$r3 = Repair-VsCodeSettingsText $jsoncInline
Assert-True ($r3.Changed -and $r3.Text.Contains('"KEEP"') -and -not $r3.Text.Contains('HTTP_PROXY')) '单行 env 对象同样清理并保留其它键'
Assert-True ($r3.Text.Contains('"x": 1')) '单行清理不破坏后续配置'

$jsoncOnlyInline = '{"a": 1, "terminal.integrated.env.windows": {"HTTP_PROXY":"x"}, "b": 2}'
$rInlineAll = Repair-VsCodeSettingsText $jsoncOnlyInline
Assert-True ($rInlineAll.Changed -and -not $rInlineAll.Text.Contains('HTTP_PROXY') -and $rInlineAll.Text.Contains('"a": 1') -and $rInlineAll.Text.Contains('"b": 2')) '同行全代理键保留空对象且结构完整'

$jsoncDecoy = '{"foo": {"terminal.integrated.env.windows": {"HTTP_PROXY": "x"}}, "http.proxy": ""}'
$rDecoy = Repair-VsCodeSettingsText $jsoncDecoy
Assert-True (-not $rDecoy.Changed) '不误删嵌套在其他对象里的同名键'

$rBad = Repair-VsCodeSettingsText '{ "models": [ }'
Assert-True (-not $rBad.Changed -and $rBad.Notes.Count -gt 0) '非法 JSONC 不抛异常且给出提示'

$hpAbsent = Get-VsCodeHttpProxySetting '{"editor.fontSize": 14}'
Assert-True (-not $hpAbsent.Present) '未配置 http.proxy'
$hpSet = Get-VsCodeHttpProxySetting '{"http.proxy": "http://127.0.0.1:7890"}'
Assert-True ($hpSet.Present -and $hpSet.Value -eq 'http://127.0.0.1:7890') '识别显式 http.proxy'
$hpEmpty = Get-VsCodeHttpProxySetting '{"http.proxy": ""}'
Assert-True (-not $hpEmpty.Present) '空 http.proxy 视为未显式配置'

# ---------------------------------------------------------------------------
Write-Host '--- 5. Git / GitHub 辅助逻辑 ---'
$snapEnabled = ConvertFrom-ProxyRegistryValues 1 'http=127.0.0.1:11000;https=127.0.0.1:11001' '' ''
$gitBlock = Get-GitConfigBlock $snapEnabled
Assert-True ($gitBlock -like "*# >>> sync-terminal-proxy: git >>>*") 'Git 受管块含起始标记'
Assert-True ($gitBlock.Contains("[http]`n`tproxy = http://127.0.0.1:11001")) 'Git 受管块优先使用 HTTPS 代理项'
Assert-True (-not $gitBlock.Contains('https.proxy')) 'Git 受管块不写 Git 不识别的 https.proxy'
Assert-True ($null -eq (Get-GitConfigBlock (ConvertFrom-ProxyRegistryValues 0 'http=127.0.0.1:11000' '' ''))) '系统代理禁用时无 Git 受管块'
Assert-True ((Get-GitConfigBlock (ConvertFrom-ProxyRegistryValues 1 'http=127.0.0.1:11000' '' '')).Contains('proxy = http://127.0.0.1:11000')) '无 HTTPS 项时 Git 回退 HTTP 代理'
Assert-True ((Get-GitConfigBlock (ConvertFrom-ProxyRegistryValues 1 'socks=127.0.0.1:1080' '' '')).Contains('proxy = socks5://127.0.0.1:1080')) '仅 SOCKS 时 Git 使用 socks5 URL'

$manualGitText = "[core]`n`teditor = vim`n[http]`n`tproxy = http://manual:8080`n[http `"https://github.com`"]`n`tproxy = http://url-only:1`n[core]`n`tproxy = not-http`n"
$gitOverrides = @(Get-GitManualProxyOverrides $manualGitText)
Assert-Equal 2 $gitOverrides.Count '识别手动全局与 URL 级 http.proxy'
Assert-Equal 'global' $gitOverrides[0].Kind '全局手动 http.proxy 类型'
Assert-Equal 'http://manual:8080' $gitOverrides[0].Value '全局手动 http.proxy 值'
Assert-Equal 'url' $gitOverrides[1].Kind 'URL 级手动代理类型'
Assert-Equal 'http.https://github.com.proxy' $gitOverrides[1].Key 'URL 级手动代理键名'
Assert-Equal 2 @(Get-GitManualProxyOverrides (Set-ManagedBlock $manualGitText 'git' $gitBlock)).Count '受管块自身不计入手动代理配置'
$noManualGitText = "# [http]`n#`tproxy = x`n[https]`n`tproxy = ignored`n[core]`n`tproxy = x`n"
Assert-Equal 0 @(Get-GitManualProxyOverrides $noManualGitText).Count '注释、https 节与非 http 节不算手动 http.proxy'

Assert-Equal '127.0.0.1:11000' (ConvertTo-ProxyHostPort 'http://127.0.0.1:11000/') 'ConvertTo-ProxyHostPort 去除协议与路径'
Assert-Equal '127.0.0.1:1080' (ConvertTo-ProxyHostPort 'socks5://user:pass@127.0.0.1:1080') 'ConvertTo-ProxyHostPort 去除凭据'
Assert-Equal 'http' (Get-GitHubSshProxySpec $snapEnabled).Mode 'HTTP 代理存在时 GitHub SSH 用 HTTP 模式'
Assert-Equal '127.0.0.1:11000' (Get-GitHubSshProxySpec $snapEnabled).HostPort 'GitHub SSH 使用 HTTP 代理地址'
$socksInfo = ConvertFrom-ProxyRegistryValues 1 'socks=127.0.0.1:1080' '' ''
Assert-Equal 'socks' (Get-GitHubSshProxySpec $socksInfo).Mode '仅 SOCKS 时 GitHub SSH 用 SOCKS 模式'
Assert-True ($null -eq (Get-GitHubSshProxySpec (ConvertFrom-ProxyRegistryValues 0 'http=127.0.0.1:11000' '' ''))) '系统代理禁用时无 GitHub SSH 代理'
$ghBlock = Get-GitHubSshBlock $snapEnabled 'C:\Program Files\Git\ucrt64\bin\connect.exe'
Assert-True ($ghBlock.Contains('Host github.com')) 'GitHub 块含 Host github.com'
Assert-True ($ghBlock.Contains('ProxyCommand "C:/Program Files/Git/ucrt64/bin/connect.exe" -H 127.0.0.1:11000 %h %p')) 'GitHub 块路径转正斜杠并加引号，使用 -H'
Assert-True ((Get-GitHubSshBlock $socksInfo 'C:\connect.exe').Contains('-S 127.0.0.1:1080 %h %p')) '仅 SOCKS 时 GitHub ProxyCommand 使用 -S'
Assert-True ($null -eq (Get-GitHubSshBlock $snapEnabled '')) '缺少 connect.exe 时不生成 GitHub 块'

Assert-True (Test-SshHostPatternMatch @('github.com')) 'Host 模式精确匹配 github.com'
Assert-True (Test-SshHostPatternMatch @('*')) 'Host * 匹配 github.com'
Assert-True (Test-SshHostPatternMatch @('github.*')) 'Host 通配符 github.* 匹配 github.com'
Assert-True (Test-SshHostPatternMatch @('*.github.com') 'api.github.com') 'Host 通配符 *.github.com 匹配子域'
Assert-True (-not (Test-SshHostPatternMatch @('*', '!github.com'))) 'Host 否定模式排除 github.com'
Assert-True (-not (Test-SshHostPatternMatch @('gitlab.com'))) 'Host gitlab.com 不匹配'
$sshManualText = "ServerAliveInterval 6`nHost github.com`n    User git`n    # ProxyCommand `"C:/old/connect.exe`" -S 127.0.0.1:1 %h %p`nHost gitlab.com`n    ProxyCommand connect -H 127.0.0.1:7890 %h %p`n"
Assert-Equal 0 @(Get-SshGithubManualProxies $sshManualText).Count '注释 ProxyCommand 与其他 Host 块不算手动接管'
Assert-Equal 1 @(Get-SshGithubManualProxies "Host *`n`tProxyCommand connect -H 127.0.0.1:7890 %h %p`n").Count 'Host * 下的 ProxyCommand 视为作用于 github.com'
$jumpProxies = @(Get-SshGithubManualProxies "Host github.com`n`tProxyJump bastion`n")
Assert-Equal 'proxyjump' $jumpProxies[0].Key '检测 Host github.com 的 ProxyJump'
Assert-Equal 0 @(Get-SshGithubManualProxies (Set-ManagedBlock $sshManualText 'github' $ghBlock)).Count '受管 github 块自身不计入手动 ProxyCommand'

# ---------------------------------------------------------------------------
Write-Host '--- 6. 沙箱安装 / 幂等 / 状态 / 漂移 / 卸载 / 备份 ---'
$sb = New-Sandbox
$argsBase = Get-CommonArgs $sb
$sandboxCleanup = @($sb.Root)

$origBashrc = "# user bashrc`nexport KEEP_ME=1`n"
$legacyProfile = "# Login shells`n[ -r `"`$HOME/.system-proxy.sh`" ] && . `"`$HOME/.system-proxy.sh`"`n"
$origMsysBashrc = "# stock msys bashrc`nexport STOCK=1`n"
$origPsProfile = "# my profile`n`$env:MY_FLAG = '1'`n"
$origGitConfig = "[core]`n`teditor = vim`n[user]`n`tname = Test User`n"
$origSshConfig = "ServerAliveInterval 6`n`nHost github.com`n    User git`n    # ProxyCommand `"C:/Program Files/Git/ucrt64/bin/connect.exe`" -S 127.0.0.1:11000 %h %p`nHost example.com`n    User test`n"
$origVsSettings = @'
{
    // keep this comment
    "editor.fontSize": 14,
    "http.proxy": "http://127.0.0.1:7890",
    "terminal.integrated.env.windows": {
        "HTTP_PROXY": "socks5://127.0.0.1:11000",
        "HTTPS_PROXY": "socks5://127.0.0.1:11000",
        "NO_PROXY": "localhost,127.0.0.1,192.168.0.0/16,.cn",
        "PATH_EXTRA": "/custom/bin"
    },
    "files.autoSave": "afterDelay"
}
'@
$profileDir = Join-Path (Join-Path $sb.VsCode 'profiles') '-abc123'
[void](New-Item -ItemType Directory -Path $profileDir -Force)
$origProfileSettings = @'
{
    "custom.setting": true,
    "terminal.integrated.env.windows": {
        "HTTP_PROXY": "socks5://127.0.0.1:11000",
        "HTTPS_PROXY": "socks5://127.0.0.1:11000",
        "NO_PROXY": "localhost"
    }
}
'@

Write-TextFile (Join-Path $sb.Home '.bashrc') $origBashrc
Write-TextFile (Join-Path $sb.Home '.bash_profile') $legacyProfile
Write-TextFile (Join-Path (Join-Path $sb.Msys2 'etc') 'bash.bashrc') $origMsysBashrc
Write-TextFile $sb.PsProfile $origPsProfile
Write-TextFile (Join-Path $sb.VsCode 'settings.json') $origVsSettings
Write-TextFile (Join-Path $profileDir 'settings.json') $origProfileSettings
Write-TextFile (Join-Path $sb.Home '.gitconfig') $origGitConfig
[void](New-Item -ItemType Directory -Path (Join-Path $sb.Home '.ssh') -Force)
Write-TextFile (Join-Path (Join-Path $sb.Home '.ssh') 'config') $origSshConfig

$res = Invoke-Main $argsBase
Assert-Equal 0 $res.Code '安装退出码 0'
Assert-True ($res.Text.Contains('[UPDATE]')) '安装输出包含 [UPDATE]'
Assert-True ($res.Text.Contains('[WARN] VS Code settings.json 显式设置了 http.proxy')) '显式 http.proxy 给出告警'
Assert-True ($res.Text.Contains('备份目录:')) '安装输出备份目录'

$installedShell = Read-TextFile (Join-Path $sb.Home '.system-proxy.sh')
Assert-True ((ConvertTo-LfNewlines $installedShell) -ceq $shellTemplate) 'Git Bash ~/.system-proxy.sh 与模板一致'
$bashrcAfter = Read-TextFile (Join-Path $sb.Home '.bashrc')
Assert-True ($bashrcAfter.Contains('export KEEP_ME=1') -and $bashrcAfter.Contains('>>> sync-terminal-proxy: git-bash >>>')) 'Git Bash 自定义 .bashrc 保留并追加受管块'
$bashProfileAfter = Read-TextFile (Join-Path $sb.Home '.bash_profile')
Assert-True ((Test-ManagedBlock $bashProfileAfter 'git-bash') -and -not $bashProfileAfter.Contains('Login shells')) '旧式纯代理 .bash_profile 迁移为受管块'

$zzAfter = Read-TextFile (Join-Path (Join-Path (Join-Path $sb.Msys2 'etc') 'profile.d') 'zz-system-proxy.sh')
Assert-True ((ConvertTo-LfNewlines $zzAfter) -ceq $shellTemplate) 'MSYS2 zz-system-proxy.sh 与模板一致'
$msysBashrcAfter = Read-TextFile (Join-Path (Join-Path $sb.Msys2 'etc') 'bash.bashrc')
Assert-True ($msysBashrcAfter.Contains('export STOCK=1') -and $msysBashrcAfter.Contains('>>> sync-terminal-proxy: msys2 >>>')) 'MSYS2 bash.bashrc 保留原文并追加受管块'

$psAfter = Read-TextFile $sb.PsProfile
Assert-True ($psAfter.Contains("# my profile") -and $psAfter.Contains("`$env:MY_FLAG = '1'") -and $psAfter.Contains('>>> sync-terminal-proxy: powershell >>>')) 'PowerShell profile 保留用户内容并追加受管块'
Assert-True ((Get-ManagedBlock $psAfter 'powershell') -ceq (Get-ManagedBlock $psTemplate 'powershell')) 'PowerShell 受管块内容与模板一致'

$liveInfo = Get-SystemProxyInfo
$liveGitBlock = Get-GitConfigBlock $liveInfo
$liveGhBlock = Get-GitHubSshBlock $liveInfo $sb.ConnectExe
$gitAfter = Read-TextFile (Join-Path $sb.Home '.gitconfig')
Assert-True ($gitAfter.StartsWith($origGitConfig)) 'Git 配置保留原有内容'
if ($null -ne $liveGitBlock) {
    Assert-True ((Get-ManagedBlock $gitAfter 'git') -ceq $liveGitBlock) 'Git 受管块与当前系统代理一致'
}
else {
    Assert-True (-not (Test-ManagedBlock $gitAfter 'git')) '系统代理未启用时不写 Git 受管块'
}
$sshAfter = Read-TextFile (Join-Path (Join-Path $sb.Home '.ssh') 'config')
Assert-True ($sshAfter.Contains('Host example.com') -and $sshAfter.Contains('# ProxyCommand')) 'SSH 配置保留原有 Host 块与注释'
if ($null -ne $liveGhBlock) {
    Assert-True ((Get-ManagedBlock $sshAfter 'github') -ceq $liveGhBlock) 'GitHub SSH 受管块与当前系统代理一致'
    Assert-True ($sshAfter.Contains(($sb.ConnectExe -replace '\\', '/'))) 'GitHub ProxyCommand 使用指定 connect.exe 路径'
}
else {
    Assert-True (-not (Test-ManagedBlock $sshAfter 'github')) '系统代理未启用时不写 GitHub 受管块'
}

$vsAfter = Read-TextFile (Join-Path $sb.VsCode 'settings.json')
Assert-True (-not $vsAfter.Contains('HTTP_PROXY') -and -not $vsAfter.Contains('HTTPS_PROXY') -and -not $vsAfter.Contains('NO_PROXY')) 'VS Code 主配置代理键已清理'
Assert-True ($vsAfter.Contains('// keep this comment') -and $vsAfter.Contains('"PATH_EXTRA": "/custom/bin"') -and $vsAfter.Contains('"files.autoSave": "afterDelay"')) 'VS Code 注释、非代理 env 与其他设置保留'
Assert-True ($vsAfter.Contains('"http.proxy": "http://127.0.0.1:7890"')) '不修改用户显式 http.proxy'
$vsProfileAfter = Read-TextFile (Join-Path $profileDir 'settings.json')
Assert-True (-not $vsProfileAfter.Contains('terminal.integrated.env.windows') -and $vsProfileAfter.Contains('"custom.setting": true')) 'VS Code 子配置整项移除并保留其他设置'

$backupRoot = Join-Path (Join-Path $sb.Home '.sync-terminal-proxy') 'backup'
Assert-True (Test-Path -LiteralPath $backupRoot -PathType Container) '创建备份目录'
$backupFiles = @(Get-ChildItem -LiteralPath $backupRoot -Recurse -File)
$hasOrigVsBackup = $false
$hasOrigPsBackup = $false
$hasOrigGitBackup = $false
$hasOrigSshBackup = $false
foreach ($bf in $backupFiles) {
    $content = [System.IO.File]::ReadAllText($bf.FullName)
    if ($content -ceq $origVsSettings) { $hasOrigVsBackup = $true }
    if ($content -ceq $origPsProfile) { $hasOrigPsBackup = $true }
    if ($content -ceq $origGitConfig) { $hasOrigGitBackup = $true }
    if ($content -ceq $origSshConfig) { $hasOrigSshBackup = $true }
}
Assert-True $hasOrigVsBackup '备份包含修改前的 VS Code settings.json'
Assert-True $hasOrigPsBackup '备份包含修改前的 PowerShell profile'
Assert-True $hasOrigGitBackup '备份包含修改前的 ~/.gitconfig'
Assert-True $hasOrigSshBackup '备份包含修改前的 ~/.ssh/config'

$res2 = Invoke-Main $argsBase
Assert-Equal 0 $res2.Code '二次安装退出码 0'
Assert-True ($res2.Text.Contains('更新 0 项') -and -not $res2.Text.Contains('[UPDATE]')) '二次安装幂等（更新 0 项）'

$statusArgs = Merge-Params $argsBase @{ Status = $true }
$st = Invoke-Main $statusArgs
Assert-Equal 0 $st.Code '同步后状态检查退出码 0'
Assert-True ($st.Text.Contains('[OK] Git Bash') -and $st.Text.Contains('[OK] MSYS2') -and $st.Text.Contains('[OK] PowerShell 7') -and $st.Text.Contains('[OK] VS Code settings.json')) '状态检查四个目标均为 OK'
Assert-True ($st.Text.Contains('[OK] Git:') -and $st.Text.Contains('[OK] GitHub:')) '状态检查 Git 与 GitHub 均为 OK'
Assert-True ($st.Text.Contains('[WARN]') -and $st.Text.Contains('http.proxy')) '状态检查保留显式 http.proxy 告警'

# 制造漂移：VS Code 写回代理键 + Shell 脚本被改动 + Git/GitHub 受管块被改动
$driftedSettings = $vsAfter -replace '"PATH_EXTRA": "/custom/bin"', "`"PATH_EXTRA`": `"/custom/bin`",`n        `"HTTP_PROXY`": `"http://127.0.0.1:9999`""
Write-TextFile (Join-Path $sb.VsCode 'settings.json') $driftedSettings
Write-TextFile (Join-Path $sb.Home '.system-proxy.sh') ($installedShell + "# drift`n")
$gitDrift = $gitAfter
if (Test-ManagedBlock $gitDrift 'git') {
    $gitDrift = $gitDrift -replace '(?m)^# <<< sync-terminal-proxy: git <<<$', "# drift`n# <<< sync-terminal-proxy: git <<<"
}
else {
    $gitDrift = $gitDrift + "`n# >>> sync-terminal-proxy: git >>>`n[http]`n`tproxy = http://127.0.0.1:9`n# <<< sync-terminal-proxy: git <<<`n"
}
Write-TextFile (Join-Path $sb.Home '.gitconfig') $gitDrift
$sshDrift = $sshAfter
if (Test-ManagedBlock $sshDrift 'github') {
    $sshDrift = $sshDrift -replace '(?m)^# <<< sync-terminal-proxy: github <<<$', "# drift`n# <<< sync-terminal-proxy: github <<<"
}
else {
    $sshDrift = $sshDrift + "`n# >>> sync-terminal-proxy: github >>>`nHost github.com`n`tProxyCommand connect -H 127.0.0.1:9 %h %p`n# <<< sync-terminal-proxy: github <<<`n"
}
Write-TextFile (Join-Path (Join-Path $sb.Home '.ssh') 'config') $sshDrift
$stDrift = Invoke-Main $statusArgs
Assert-Equal 1 $stDrift.Code '存在漂移时状态检查退出码 1'
Assert-True ($stDrift.Text.Contains('[DRIFT] Git Bash') -and $stDrift.Text.Contains('[DRIFT] VS Code settings.json')) '状态检查报告漂移项'
Assert-True ($stDrift.Text.Contains('[DRIFT] Git:') -and $stDrift.Text.Contains('[DRIFT] GitHub:')) '状态检查报告 Git / GitHub 漂移'

$resFix = Invoke-Main $argsBase
Assert-Equal 0 $resFix.Code '再次安装修复漂移退出码 0'
$stFixed = Invoke-Main $statusArgs
Assert-Equal 0 $stFixed.Code '修复后状态检查退出码 0'
Assert-True ($stFixed.Text.Contains('[OK] Git:') -and $stFixed.Text.Contains('[OK] GitHub:')) '修复后 Git / GitHub 恢复 OK'

$vsBeforeUninstall = Read-TextFile (Join-Path $sb.VsCode 'settings.json')
$un = Invoke-Main (Merge-Params $argsBase @{ Uninstall = $true })
Assert-Equal 0 $un.Code '卸载退出码 0'
Assert-True (-not (Test-Path -LiteralPath (Join-Path $sb.Home '.system-proxy.sh'))) '卸载删除 ~/.system-proxy.sh'
$bashrcFinal = Read-TextFile (Join-Path $sb.Home '.bashrc')
Assert-True ($bashrcFinal -and $bashrcFinal.Contains('export KEEP_ME=1') -and -not $bashrcFinal.Contains('sync-terminal-proxy')) '卸载移除 .bashrc 受管块并保留用户内容'
Assert-True (-not (Test-Path -LiteralPath (Join-Path $sb.Home '.bash_profile'))) '卸载删除仅含受管块的 .bash_profile'
$msysBashrcFinal = Read-TextFile (Join-Path (Join-Path $sb.Msys2 'etc') 'bash.bashrc')
Assert-True ($msysBashrcFinal.Contains('export STOCK=1') -and -not $msysBashrcFinal.Contains('sync-terminal-proxy')) '卸载移除 MSYS2 受管块并保留原文件'
Assert-True (-not (Test-Path -LiteralPath (Join-Path (Join-Path (Join-Path $sb.Msys2 'etc') 'profile.d') 'zz-system-proxy.sh'))) '卸载删除 MSYS2 zz-system-proxy.sh'
$psFinal = Read-TextFile $sb.PsProfile
Assert-True ($psFinal.Contains('# my profile') -and $psFinal.Contains("`$env:MY_FLAG = '1'") -and -not $psFinal.Contains('sync-terminal-proxy')) '卸载移除 PowerShell 受管块并保留用户内容'
Assert-True ((Read-TextFile (Join-Path $sb.VsCode 'settings.json')) -ceq $vsBeforeUninstall) '卸载不回滚 VS Code 设置'
Assert-True ((Read-TextFile (Join-Path $sb.Home '.gitconfig')) -ceq $origGitConfig) '卸载移除 Git 受管块并恢复原配置'
Assert-True ((Read-TextFile (Join-Path (Join-Path $sb.Home '.ssh') 'config')) -ceq $origSshConfig) '卸载移除 GitHub 受管块并恢复 SSH 配置'

$stAfterUninstall = Invoke-Main $statusArgs
Assert-Equal 1 $stAfterUninstall.Code '卸载后状态检查退出码 1'
Assert-True ($stAfterUninstall.Text.Contains('[DRIFT] Git Bash') -and $stAfterUninstall.Text.Contains('[DRIFT] MSYS2') -and $stAfterUninstall.Text.Contains('[DRIFT] PowerShell 7')) '卸载后各受管目标报告漂移'

# ---------------------------------------------------------------------------
Write-Host '--- 7. 预演 / 非托管钩子 / 手动覆写 / 参数冲突 ---'
$sb2 = New-Sandbox
$sandboxCleanup += $sb2.Root
$args2 = Get-CommonArgs $sb2
$drySettings = "{`n    `"terminal.integrated.env.windows`": { `"HTTP_PROXY`": `"x`" }`n}`n"
Write-TextFile (Join-Path $sb2.VsCode 'settings.json') $drySettings
$resDry = Invoke-Main (Merge-Params $args2 @{ DryRun = $true })
Assert-Equal 0 $resDry.Code '预演安装退出码 0'
Assert-True ($resDry.Text.Contains('[DRY-RUN]') -and $resDry.Text.Contains('预演模式')) '预演输出 [DRY-RUN]'
Assert-True (-not (Test-Path -LiteralPath (Join-Path $sb2.Home '.system-proxy.sh'))) '预演不创建 ~/.system-proxy.sh'
Assert-True (-not (Test-Path -LiteralPath (Join-Path $sb2.Home '.gitconfig'))) '预演不创建 ~/.gitconfig'
Assert-True (-not (Test-Path -LiteralPath (Join-Path (Join-Path $sb2.Home '.ssh') 'config'))) '预演不创建 ~/.ssh/config'
Assert-Equal $drySettings (Read-TextFile (Join-Path $sb2.VsCode 'settings.json')) '预演不修改 VS Code 设置'
Assert-True (-not (Test-Path -LiteralPath (Join-Path $sb2.Home '.sync-terminal-proxy'))) '预演不创建备份目录'
$stDry = Invoke-Main (Merge-Params $args2 @{ Status = $true })
Assert-Equal 1 $stDry.Code '预演后状态检查仍为漂移'

$sb3 = New-Sandbox
$sandboxCleanup += $sb3.Root
$args3 = Get-CommonArgs $sb3
$unmanagedHook = "export KEEP=1`n[ -r `"`$HOME/.system-proxy.sh`" ] && . `"`$HOME/.system-proxy.sh`"`n"
Write-TextFile (Join-Path $sb3.Home '.bashrc') $unmanagedHook
Write-TextFile (Join-Path $sb3.Home '.bash_profile') "# user profile`nexport OTHER=1`n"
$resUnmanaged = Invoke-Main $args3
Assert-Equal 0 $resUnmanaged.Code '存在非托管加载行时安装成功'
Assert-Equal $unmanagedHook (Read-TextFile (Join-Path $sb3.Home '.bashrc')) '含用户内容的非托管 .bashrc 保持不变'
$stUnmanaged = Invoke-Main (Merge-Params $args3 @{ Status = $true })
Assert-Equal 0 $stUnmanaged.Code '非托管加载行被视为已同步'
Assert-True ($stUnmanaged.Text.Contains('非托管')) '状态/安装提示非托管加载行'
$unGenerated = Invoke-Main (Merge-Params $args3 @{ Uninstall = $true })
Assert-Equal 0 $unGenerated.Code '非托管钩子沙箱卸载退出码 0'
if ($null -ne $liveGitBlock) {
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $sb3.Home '.gitconfig'))) '卸载删除仅含受管块的 ~/.gitconfig'
}
if ($null -ne $liveGhBlock) {
    Assert-True (-not (Test-Path -LiteralPath (Join-Path (Join-Path $sb3.Home '.ssh') 'config'))) '卸载删除仅含受管块的 ~/.ssh/config'
    Assert-True (Test-Path -LiteralPath (Join-Path $sb3.Home '.ssh') -PathType Container) '卸载保留 ~/.ssh 目录'
}

# 手动代理配置优先：全局 http.proxy 与作用于 github.com 的 ProxyCommand 不接管
$sb5 = New-Sandbox
$sandboxCleanup += $sb5.Root
$args5 = Get-CommonArgs $sb5
$manualGitConfig = "[core]`n`teditor = vim`n[http]`n`tproxy = http://manual.proxy:8888`n"
$manualSshConfig = "Host github.com`n`tUser git`n`tProxyCommand connect -H 127.0.0.1:7777 %h %p`n"
Write-TextFile (Join-Path $sb5.Home '.gitconfig') $manualGitConfig
[void](New-Item -ItemType Directory -Path (Join-Path $sb5.Home '.ssh') -Force)
Write-TextFile (Join-Path (Join-Path $sb5.Home '.ssh') 'config') $manualSshConfig
$resManual = Invoke-Main $args5
Assert-Equal 0 $resManual.Code '存在手动代理配置时安装退出码 0'
Assert-True ($resManual.Text.Contains('[WARN] Git: 检测到手动 http.proxy=http://manual.proxy:8888')) 'Git 手动 http.proxy 告警'
Assert-True ($resManual.Text.Contains('[WARN] GitHub: 检测到手动 proxycommand')) 'GitHub 手动 ProxyCommand 告警'
Assert-True ((Read-TextFile (Join-Path $sb5.Home '.gitconfig')) -ceq $manualGitConfig) 'Git 手动配置不被改写'
Assert-True ((Read-TextFile (Join-Path (Join-Path $sb5.Home '.ssh') 'config')) -ceq $manualSshConfig) 'GitHub 手动配置不被改写'
$stManual = Invoke-Main (Merge-Params $args5 @{ Status = $true })
Assert-Equal 0 $stManual.Code '手动代理配置下状态检查退出码 0'
Assert-True ($stManual.Text.Contains('[WARN] Git: 检测到手动 http.proxy') -and $stManual.Text.Contains('[WARN] GitHub: 检测到手动 proxycommand')) '状态检查提示手动代理配置'
$unManual = Invoke-Main (Merge-Params $args5 @{ Uninstall = $true })
Assert-Equal 0 $unManual.Code '手动代理配置下卸载退出码 0'
Assert-True (((Read-TextFile (Join-Path $sb5.Home '.gitconfig')) -ceq $manualGitConfig) -and ((Read-TextFile (Join-Path (Join-Path $sb5.Home '.ssh') 'config')) -ceq $manualSshConfig)) '卸载不修改手动代理配置'

# URL 级手动代理只告警，不阻止全局 Git 受管块
$sb6 = New-Sandbox
$sandboxCleanup += $sb6.Root
$args6 = Get-CommonArgs $sb6
$urlGitConfig = "[http `"https://internal.example`"]`n`tproxy = http://corp.proxy:3128`n"
Write-TextFile (Join-Path $sb6.Home '.gitconfig') $urlGitConfig
$resUrl = Invoke-Main $args6
Assert-Equal 0 $resUrl.Code '存在 URL 级代理配置时安装退出码 0'
Assert-True ($resUrl.Text.Contains('[WARN] Git: 检测到 URL 级代理配置 http.https://internal.example.proxy')) 'URL 级代理配置告警'
$urlGitAfter = Read-TextFile (Join-Path $sb6.Home '.gitconfig')
Assert-True ($urlGitAfter.StartsWith($urlGitConfig)) 'URL 级代理配置原样保留'
if ($null -ne $liveGitBlock) {
    Assert-True ((Get-ManagedBlock $urlGitAfter 'git') -ceq $liveGitBlock) 'URL 级配置存在时仍写入全局 Git 受管块'
}

$conflict = Invoke-Main (Merge-Params $args2 @{ Status = $true; Uninstall = $true })
Assert-Equal 2 $conflict.Code '-Status 与 -Uninstall 同时使用退出码 2'

# 跳过目标目录不存在时不应报漂移
$sb4 = New-Sandbox
$sandboxCleanup += $sb4.Root
$args4 = Get-CommonArgs $sb4
[System.IO.Directory]::Delete($sb4.Msys2, $true)
[System.IO.Directory]::Delete($sb4.VsCode, $true)
$resSkip = Invoke-Main $args4
Assert-Equal 0 $resSkip.Code '缺少 MSYS2 / VS Code 目录时安装成功'
Assert-True ($resSkip.Text.Contains('[SKIP] MSYS2') -and $resSkip.Text.Contains('[SKIP] VS Code')) '缺少目录时目标被跳过'
$stSkip = Invoke-Main (Merge-Params $args4 @{ Status = $true })
Assert-Equal 0 $stSkip.Code '缺少可选目标时状态检查退出码 0'

# MSYS2 默认探测规则：C:\msys64 -> D:\msys64，都找不到时报错
Assert-True ($script:Msys2DefaultSearchRoots.Count -eq 2 -and $script:Msys2DefaultSearchRoots[0] -eq 'C:\msys64' -and $script:Msys2DefaultSearchRoots[1] -eq 'D:\msys64') 'MSYS2 默认探测顺序为 C:\msys64、D:\msys64'
$probeRoot = Join-Path ([System.IO.Path]::GetTempPath()) ('sync-terminal-proxy-tests-probe-' + [Guid]::NewGuid().ToString('N'))
$sandboxCleanup += $probeRoot
$probeC = Join-Path (Join-Path $probeRoot 'C') 'msys64'
$probeD = Join-Path (Join-Path $probeRoot 'D') 'msys64'
Assert-True ($null -eq (Find-Msys2Root -Candidates @($probeC, $probeD))) 'Find-Msys2Root：候选都不存在返回 null'
[void](New-Item -ItemType Directory -Path $probeD -Force)
Assert-Equal $probeD (Find-Msys2Root -Candidates @($probeC, $probeD)) 'Find-Msys2Root：第一个候选不存在时落到第二个'
[void](New-Item -ItemType Directory -Path $probeC -Force)
Assert-Equal $probeC (Find-Msys2Root -Candidates @($probeC, $probeD)) 'Find-Msys2Root：多个候选存在时取第一个'

# 未传 -Msys2Root：第一个候选不存在时自动落到第二个候选（D:\msys64 规则）
$sbDetect = New-Sandbox
$sandboxCleanup += $sbDetect.Root
$argsDetect = Get-CommonArgs $sbDetect
[void]$argsDetect.Remove('Msys2Root')
$argsDetect['Msys2SearchRoots'] = @((Join-Path $sbDetect.Root 'absent-c\msys64'), $sbDetect.Msys2)
$resDetect = Invoke-Main $argsDetect
Assert-Equal 0 $resDetect.Code '默认探测到第二个候选时安装退出码 0'
Assert-True (Test-Path -LiteralPath (Join-Path (Join-Path (Join-Path $sbDetect.Msys2 'etc') 'profile.d') 'zz-system-proxy.sh')) '默认探测命中第二个候选时写入其 MSYS2 目标'
Assert-True ($resDetect.Text.Contains('错误 0 项')) '默认探测命中时错误计数为 0'
$stDetect = Invoke-Main (Merge-Params $argsDetect @{ Status = $true })
Assert-Equal 0 $stDetect.Code '默认探测命中时状态检查退出码 0'
Assert-True ($stDetect.Text.Contains('[OK] MSYS2')) '默认探测命中时 MSYS2 状态为 OK'

# 多个候选都存在时优先第一个（C:\msys64 优先于 D:\msys64）
$sbPick = New-Sandbox
$sandboxCleanup += $sbPick.Root
$pickFirst = Join-Path $sbPick.Root 'first\msys64'
$pickSecond = Join-Path $sbPick.Root 'second\msys64'
foreach ($d in @($pickFirst, $pickSecond)) {
    [void](New-Item -ItemType Directory -Path (Join-Path (Join-Path $d 'etc') 'profile.d') -Force)
}
$argsPick = Get-CommonArgs $sbPick
[void]$argsPick.Remove('Msys2Root')
$argsPick['Msys2SearchRoots'] = @($pickFirst, $pickSecond)
$resPick = Invoke-Main $argsPick
Assert-Equal 0 $resPick.Code '默认探测多个候选时安装退出码 0'
Assert-True ((Test-Path -LiteralPath (Join-Path (Join-Path (Join-Path $pickFirst 'etc') 'profile.d') 'zz-system-proxy.sh')) -and -not (Test-Path -LiteralPath (Join-Path (Join-Path (Join-Path $pickSecond 'etc') 'profile.d') 'zz-system-proxy.sh'))) '多个候选存在时优先使用第一个'

# 默认探测都找不到：报错提示、其它目标继续处理、退出码 1
$sbMiss = New-Sandbox
$sandboxCleanup += $sbMiss.Root
$argsMiss = Get-CommonArgs $sbMiss
[void]$argsMiss.Remove('Msys2Root')
$miss1 = Join-Path $sbMiss.Root 'nope-c\msys64'
$miss2 = Join-Path $sbMiss.Root 'nope-d\msys64'
$argsMiss['Msys2SearchRoots'] = @($miss1, $miss2)
$resMiss = Invoke-Main $argsMiss
Assert-Equal 1 $resMiss.Code '默认探测都找不到时安装退出码 1'
Assert-True ($resMiss.Text.Contains('[ERROR] MSYS2') -and $resMiss.Text.Contains($miss1) -and $resMiss.Text.Contains($miss2)) '默认探测失败输出 [ERROR] 并列出已检查的候选路径'
Assert-True ($resMiss.Text.Contains('错误 1 项')) '默认探测失败计入错误计数'
Assert-True ($resMiss.Text.Contains('[UPDATE] Git Bash')) '默认探测失败时仍继续同步其它目标'
Assert-True (-not $resMiss.Text.Contains('[SKIP] MSYS2')) '默认探测失败不按跳过处理'
$stMiss = Invoke-Main (Merge-Params $argsMiss @{ Status = $true })
Assert-Equal 1 $stMiss.Code '默认探测都找不到时状态检查退出码 1'
Assert-True ($stMiss.Text.Contains('[ERROR] MSYS2')) '状态检查同样给出 MSYS2 未找到报错'
$unMiss = Invoke-Main (Merge-Params $argsMiss @{ Uninstall = $true })
Assert-Equal 1 $unMiss.Code '默认探测都找不到时卸载退出码 1'
Assert-True ($unMiss.Text.Contains('[ERROR] MSYS2')) '卸载同样给出 MSYS2 未找到报错'
$resMissSkip = Invoke-Main (Merge-Params $argsMiss @{ SkipMsys2 = $true })
Assert-Equal 0 $resMissSkip.Code '-SkipMsys2 时不再因未找到 MSYS2 报错'
Assert-True ($resMissSkip.Text.Contains('[SKIP] MSYS2 (已指定 -SkipMsys2)')) '显式 -SkipMsys2 输出跳过原因'

# -SkipGit / -SkipGitHub
$resSkipGit = Invoke-Main (Merge-Params $args6 @{ SkipGit = $true; SkipGitHub = $true; Status = $true })
Assert-Equal 0 $resSkipGit.Code '跳过 Git / GitHub 时状态检查退出码 0'
Assert-True ($resSkipGit.Text.Contains('[SKIP] Git (已指定 -SkipGit)') -and $resSkipGit.Text.Contains('[SKIP] GitHub (已指定 -SkipGitHub)')) '状态检查提示跳过 Git / GitHub'

# 清理临时沙箱
foreach ($dir in $sandboxCleanup) {
    try {
        if (Test-Path -LiteralPath $dir) { [System.IO.Directory]::Delete($dir, $true) }
    } catch { }
}

# ---------------------------------------------------------------------------
Write-Host ''
Write-Host ("RESULT passed=$($script:Passed) failed=$($script:Failed)")
if ($script:Failed -gt 0) {
    Write-Host 'TESTS FAILED'
    exit 1
}
Write-Host 'ALL TESTS PASSED'
exit 0
