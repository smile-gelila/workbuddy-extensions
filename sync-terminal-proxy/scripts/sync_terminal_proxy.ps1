<#
.SYNOPSIS
  把 Windows 系统代理同步到 Git Bash、MSYS2、PowerShell 7 与 VS Code。

.DESCRIPTION
  默认执行安装/同步：写入 Shell 同步脚本与 PowerShell 7 profile 受管代码块、
  在 Shell 启动文件里挂接加载行，并清理 VS Code settings.json 中会覆盖系统
  代理的 terminal.integrated.env.windows 代理键。可配合 -DryRun 预演、
  -Status 只读检查、-Uninstall 卸载受管内容。兼容 Windows PowerShell 5.1
  与 PowerShell 7+。

.PARAMETER Status
  只读检查各目标是否已同步；全部同步退出 0，存在漂移退出 1。

.PARAMETER Uninstall
  移除受管代码块、同步脚本与 PowerShell profile 受管块；不会自动回滚
  VS Code 已清理的代理键（可从备份目录恢复）。

.PARAMETER DryRun
  只打印将执行的动作，不写入、不备份、不删除任何文件。

.PARAMETER UserHome
  用户主目录，默认 $env:USERPROFILE。主要用于测试沙箱。

.PARAMETER Msys2Root
  MSYS2 根目录，默认 C:\msys64；目录不存在时自动跳过 MSYS2。

.PARAMETER PowerShellProfile
  PowerShell 7 的 CurrentUserAllHosts profile 路径，默认
  <Documents>\PowerShell\profile.ps1。

.PARAMETER VsCodeUserDir
  VS Code 用户配置目录，默认 %APPDATA%\Code\User；会同时处理其中
  settings.json 与 profiles\*\settings.json。

.PARAMETER SkipMsys2
  跳过 MSYS2。

.PARAMETER SkipVsCode
  跳过 VS Code。
#>
[CmdletBinding()]
param(
    [switch]$Status,
    [switch]$Uninstall,
    [switch]$DryRun,
    [string]$UserHome = '',
    [string]$Msys2Root = '',
    [string]$PowerShellProfile = '',
    [string]$VsCodeUserDir = '',
    [switch]$SkipMsys2,
    [switch]$SkipVsCode
)

$ErrorActionPreference = 'Stop'

$helperPath = Join-Path $PSScriptRoot 'proxy_helpers.ps1'
if (-not (Test-Path -LiteralPath $helperPath -PathType Leaf)) {
    Write-Host '[FATAL] 缺少 scripts/proxy_helpers.ps1'
    exit 1
}
. $helperPath

$script:ChangeCount = 0
$script:UnchangedCount = 0
$script:RemovedCount = 0
$script:OkCount = 0
$script:DriftCount = 0
$script:SkipCount = 0
$script:WarnCount = 0
$script:BackupDir = $null
$script:BackupStamp = Get-Date -Format 'yyyyMMdd-HHmmss'

function Initialize-Paths {
    $assetsDir = Join-Path (Split-Path -Path $PSScriptRoot -Parent) 'assets'
    $script:ShellTemplatePath = Join-Path $assetsDir 'system-proxy.sh'
    $script:PsTemplatePath = Join-Path $assetsDir 'powershell-profile.ps1'
    if (-not (Test-Path -LiteralPath $script:ShellTemplatePath -PathType Leaf)) {
        throw "缺少模板文件: $($script:ShellTemplatePath)"
    }
    if (-not (Test-Path -LiteralPath $script:PsTemplatePath -PathType Leaf)) {
        throw "缺少模板文件: $($script:PsTemplatePath)"
    }
    $script:ShellTemplate = ConvertTo-LfNewlines ([System.IO.File]::ReadAllText($script:ShellTemplatePath))
    if (-not $script:ShellTemplate.EndsWith("`n")) { $script:ShellTemplate += "`n" }
    $script:PsTemplate = (ConvertTo-LfNewlines ([System.IO.File]::ReadAllText($script:PsTemplatePath))).TrimEnd("`n") + "`n"
    $script:PsTemplateBody = ((ConvertTo-LfNewlines $script:PsTemplate) -replace '(?m)^# >>> sync-terminal-proxy: powershell >>>\n', '' -replace '(?m)^# <<< sync-terminal-proxy: powershell <<<\n?$', '').Trim()

    if (-not $UserHome) { $UserHome = $env:USERPROFILE }
    if (-not $Msys2Root) { $Msys2Root = 'C:\msys64' }
    if (-not $PowerShellProfile) {
        $docs = [Environment]::GetFolderPath('MyDocuments')
        $PowerShellProfile = Join-Path (Join-Path $docs 'PowerShell') 'profile.ps1'
    }
    if (-not $VsCodeUserDir) { $VsCodeUserDir = Join-Path (Join-Path $env:APPDATA 'Code') 'User' }
    $script:UserHome = $UserHome
    $script:Msys2Root = $Msys2Root
    $script:PowerShellProfile = $PowerShellProfile
    $script:VsCodeUserDir = $VsCodeUserDir
}

function Get-BackupLeaf {
    param([string]$Path)
    $leaf = $Path -replace '^[A-Za-z]:', ''
    $leaf = $leaf -replace '[\\/:*?"<>| ]+', '_'
    return $leaf.TrimStart('_')
}

function Backup-ExistingFile {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
    if (-not $script:BackupDir) {
        $script:BackupDir = Join-Path (Join-Path (Join-Path $script:UserHome '.sync-terminal-proxy') 'backup') $script:BackupStamp
        [void](New-Item -ItemType Directory -Path $script:BackupDir -Force)
    }
    $dest = Join-Path $script:BackupDir (Get-BackupLeaf $Path)
    [System.IO.File]::Copy($Path, $dest, $true)
}

function Set-TargetText {
    param([string]$Path, [string]$Display, [string]$NewText, [string]$OldText, [bool]$Exists, [string]$Detail = '')
    if ($Exists -and $null -ne $OldText -and $OldText -ceq $NewText) {
        $script:UnchangedCount++
        Write-Host "[OK] $Display"
        return
    }
    $suffix = ''
    if ($Detail) { $suffix = " ($Detail)" }
    if ($DryRun) {
        $script:ChangeCount++
        Write-Host "[DRY-RUN] 将写入 $Display$suffix"
        return
    }
    if ($Exists) { Backup-ExistingFile $Path }
    Write-TextFile $Path $NewText
    $script:ChangeCount++
    Write-Host "[UPDATE] $Display$suffix"
}

function Remove-TargetFile {
    param([string]$Path, [string]$Display)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        $script:UnchangedCount++
        return
    }
    if ($DryRun) {
        $script:RemovedCount++
        Write-Host "[DRY-RUN] 将删除 $Display"
        return
    }
    [System.IO.File]::Delete($Path)
    $script:RemovedCount++
    Write-Host "[REMOVE] $Display"
}

function Restore-TargetText {
    param([string]$Path, [string]$Display, [string]$NewText, [string]$OldText)
    if ($OldText -ceq $NewText) {
        $script:UnchangedCount++
        Write-Host "[OK] $Display"
        return
    }
    if ($DryRun) {
        $script:RemovedCount++
        Write-Host "[DRY-RUN] 将还原 $Display"
        return
    }
    Write-TextFile $Path $NewText
    $script:RemovedCount++
    Write-Host "[RESTORE] $Display"
}

# ---------------------------------------------------------------------------
# Target definitions
# ---------------------------------------------------------------------------

$GitBashBlock = (@(
    '# >>> sync-terminal-proxy: git-bash >>>',
    '# Mirror the Windows system proxy into this shell.',
    '[ -r "$HOME/.system-proxy.sh" ] && . "$HOME/.system-proxy.sh"',
    '# <<< sync-terminal-proxy: git-bash <<<'
) -join "`n")

$Msys2Block = (@(
    '# >>> sync-terminal-proxy: msys2 >>>',
    '# Mirror the Windows system proxy into login and interactive shells.',
    'if [ -r /etc/profile.d/zz-system-proxy.sh ]; then',
    '  . /etc/profile.d/zz-system-proxy.sh',
    'fi',
    '# <<< sync-terminal-proxy: msys2 <<<'
) -join "`n")

function Test-Msys2Applicable {
    if ($SkipMsys2) { return $false }
    return (Test-Path -LiteralPath $script:Msys2Root -PathType Container)
}

function Get-VsCodeSettingsFiles {
    $files = @()
    $main = Join-Path $script:VsCodeUserDir 'settings.json'
    if (Test-Path -LiteralPath $main -PathType Leaf) {
        $files += [pscustomobject]@{ Path = $main; Display = 'VS Code settings.json' }
    }
    $profilesDir = Join-Path $script:VsCodeUserDir 'profiles'
    if (Test-Path -LiteralPath $profilesDir -PathType Container) {
        $dirs = @(Get-ChildItem -LiteralPath $profilesDir -Directory | Sort-Object Name)
        foreach ($dir in $dirs) {
            $p = Join-Path $dir.FullName 'settings.json'
            if (Test-Path -LiteralPath $p -PathType Leaf) {
                $files += [pscustomobject]@{ Path = $p; Display = "VS Code profiles/$($dir.Name)/settings.json" }
            }
        }
    }
    return $files
}

# ---------------------------------------------------------------------------
# Git Bash
# ---------------------------------------------------------------------------

function Install-GitBash {
    $shellPath = Join-Path $script:UserHome '.system-proxy.sh'
    $old = Read-TextFile $shellPath
    Set-TargetText $shellPath 'Git Bash ~/.system-proxy.sh' $script:ShellTemplate $old ($null -ne $old)

    foreach ($hook in @('.bash_profile', '.bashrc')) {
        $hookPath = Join-Path $script:UserHome $hook
        $display = "Git Bash ~/$hook"
        $oldHook = Read-TextFile $hookPath
        if ($null -ne $oldHook -and (Test-ManagedBlock $oldHook 'git-bash')) {
            $newHook = Set-ManagedBlock $oldHook 'git-bash' $GitBashBlock
        }
        elseif ($null -ne $oldHook -and $oldHook.Trim().Length -gt 0 -and
                (Test-ScriptSourceLine $oldHook '.system-proxy.sh') -and
                -not (Test-ProxyOnlyHookFile $oldHook '.system-proxy.sh')) {
            $script:UnchangedCount++
            Write-Host "[OK] $display (已有非托管加载行，保持不变)"
            continue
        }
        elseif ($null -eq $oldHook -or $oldHook.Trim().Length -eq 0 -or
                (Test-ProxyOnlyHookFile $oldHook '.system-proxy.sh')) {
            $newHook = Set-ManagedBlock '' 'git-bash' $GitBashBlock
        }
        else {
            $newHook = Set-ManagedBlock $oldHook 'git-bash' $GitBashBlock
        }
        Set-TargetText $hookPath $display $newHook $oldHook ($null -ne $oldHook)
    }
}

function Get-GitBashStatus {
    $issues = @()
    $shellPath = Join-Path $script:UserHome '.system-proxy.sh'
    $old = Read-TextFile $shellPath
    if ($null -eq $old) {
        $issues += '缺少 ~/.system-proxy.sh'
    }
    elseif ((ConvertTo-LfNewlines $old) -cne $script:ShellTemplate) {
        $issues += '~/.system-proxy.sh 与模板不一致'
    }
    $unmanaged = @()
    foreach ($hook in @('.bash_profile', '.bashrc')) {
        $hookPath = Join-Path $script:UserHome $hook
        $oldHook = Read-TextFile $hookPath
        if ($null -eq $oldHook) {
            $issues += "缺少 ~/$hook"
        }
        elseif (-not ((Test-ManagedBlock $oldHook 'git-bash') -or (Test-ScriptSourceLine $oldHook '.system-proxy.sh'))) {
            $issues += "~/$hook 未加载 .system-proxy.sh"
        }
        elseif (-not (Test-ManagedBlock $oldHook 'git-bash')) {
            $unmanaged += "~/$hook"
        }
    }
    if ($issues.Count -eq 0) {
        $script:OkCount++
        $note = ''
        if ($unmanaged.Count -gt 0) { $note = "；含非托管加载行: $($unmanaged -join '、')" }
        Write-Host "[OK] Git Bash: 同步脚本与 ~/.bash_profile、~/.bashrc 加载行就绪$note"
    }
    else {
        $script:DriftCount++
        Write-Host ("[DRIFT] Git Bash: " + ($issues -join '；'))
    }
}

function Uninstall-GitBash {
    foreach ($hook in @('.bash_profile', '.bashrc')) {
        $hookPath = Join-Path $script:UserHome $hook
        $display = "Git Bash ~/$hook"
        $oldHook = Read-TextFile $hookPath
        if ($null -eq $oldHook) { $script:UnchangedCount++; continue }
        if (Test-ManagedBlock $oldHook 'git-bash') {
            $newHook = Remove-ManagedBlock $oldHook 'git-bash'
            if ([string]::IsNullOrWhiteSpace($newHook)) {
                Remove-TargetFile $hookPath $display
            }
            else {
                Restore-TargetText $hookPath $display $newHook $oldHook
            }
        }
        elseif (Test-ProxyOnlyHookFile $oldHook '.system-proxy.sh') {
            Remove-TargetFile $hookPath $display
        }
        elseif (Test-ScriptSourceLine $oldHook '.system-proxy.sh') {
            $script:WarnCount++
            Write-Host "[WARN] $display 含非托管代理加载行，未自动修改"
        }
        else {
            $script:UnchangedCount++
        }
    }
    $shellPath = Join-Path $script:UserHome '.system-proxy.sh'
    $oldShell = Read-TextFile $shellPath
    if ($null -ne $oldShell) {
        if ($oldShell.Contains('SYSTEM_PROXY_SYNC') -or $oldShell.Contains('system-proxy.sh')) {
            Remove-TargetFile $shellPath 'Git Bash ~/.system-proxy.sh'
        }
        else {
            $script:WarnCount++
            Write-Host '[WARN] ~/.system-proxy.sh 不像是本技能生成的文件，已保留'
        }
    }
}

# ---------------------------------------------------------------------------
# MSYS2
# ---------------------------------------------------------------------------

function Install-Msys2 {
    if (-not (Test-Msys2Applicable)) {
        $script:SkipCount++
        $reason = '已指定 -SkipMsys2'
        if (-not $SkipMsys2) { $reason = "未找到 $($script:Msys2Root)" }
        Write-Host "[SKIP] MSYS2 ($reason)"
        return
    }
    $etc = Join-Path $script:Msys2Root 'etc'
    $profileD = Join-Path $etc 'profile.d'
    $zzPath = Join-Path $profileD 'zz-system-proxy.sh'
    $oldZz = Read-TextFile $zzPath
    Set-TargetText $zzPath 'MSYS2 /etc/profile.d/zz-system-proxy.sh' $script:ShellTemplate $oldZz ($null -ne $oldZz)

    $bashrcPath = Join-Path $etc 'bash.bashrc'
    $display = 'MSYS2 /etc/bash.bashrc'
    $oldBashrc = Read-TextFile $bashrcPath
    if ($null -ne $oldBashrc -and (Test-ManagedBlock $oldBashrc 'msys2')) {
        $newBashrc = Set-ManagedBlock $oldBashrc 'msys2' $Msys2Block
    }
    elseif ($null -ne $oldBashrc -and (Test-ScriptSourceLine $oldBashrc 'zz-system-proxy.sh')) {
        $script:UnchangedCount++
        Write-Host "[OK] $display (已有非托管加载行，保持不变)"
        return
    }
    elseif ($null -eq $oldBashrc -or $oldBashrc.Trim().Length -eq 0) {
        $newBashrc = Set-ManagedBlock '' 'msys2' $Msys2Block
    }
    else {
        $newBashrc = Set-ManagedBlock $oldBashrc 'msys2' $Msys2Block
    }
    Set-TargetText $bashrcPath $display $newBashrc $oldBashrc ($null -ne $oldBashrc)
}

function Get-Msys2Status {
    if (-not (Test-Msys2Applicable)) {
        $script:SkipCount++
        $reason = '已指定 -SkipMsys2'
        if (-not $SkipMsys2) { $reason = "未找到 $($script:Msys2Root)" }
        Write-Host "[SKIP] MSYS2 ($reason)"
        return
    }
    $issues = @()
    $etc = Join-Path $script:Msys2Root 'etc'
    $zzPath = Join-Path (Join-Path $etc 'profile.d') 'zz-system-proxy.sh'
    $oldZz = Read-TextFile $zzPath
    if ($null -eq $oldZz) {
        $issues += '缺少 /etc/profile.d/zz-system-proxy.sh'
    }
    elseif ((ConvertTo-LfNewlines $oldZz) -cne $script:ShellTemplate) {
        $issues += '/etc/profile.d/zz-system-proxy.sh 与模板不一致'
    }
    $bashrcPath = Join-Path $etc 'bash.bashrc'
    $oldBashrc = Read-TextFile $bashrcPath
    if ($null -eq $oldBashrc) {
        $issues += '缺少 /etc/bash.bashrc'
    }
    elseif (-not ((Test-ManagedBlock $oldBashrc 'msys2') -or (Test-ScriptSourceLine $oldBashrc 'zz-system-proxy.sh'))) {
        $issues += '/etc/bash.bashrc 未加载 zz-system-proxy.sh'
    }
    if ($issues.Count -eq 0) {
        $script:OkCount++
        Write-Host '[OK] MSYS2: 同步脚本与 /etc/bash.bashrc 加载行就绪'
    }
    else {
        $script:DriftCount++
        Write-Host ("[DRIFT] MSYS2: " + ($issues -join '；'))
    }
}

function Uninstall-Msys2 {
    if (-not (Test-Msys2Applicable)) {
        $script:SkipCount++
        Write-Host '[SKIP] MSYS2'
        return
    }
    $etc = Join-Path $script:Msys2Root 'etc'
    $bashrcPath = Join-Path $etc 'bash.bashrc'
    $oldBashrc = Read-TextFile $bashrcPath
    if ($null -ne $oldBashrc) {
        if (Test-ManagedBlock $oldBashrc 'msys2') {
            $newBashrc = Remove-ManagedBlock $oldBashrc 'msys2'
            if ([string]::IsNullOrWhiteSpace($newBashrc)) {
                Remove-TargetFile $bashrcPath 'MSYS2 /etc/bash.bashrc'
            }
            else {
                Restore-TargetText $bashrcPath 'MSYS2 /etc/bash.bashrc' $newBashrc $oldBashrc
            }
        }
        elseif (-not (Test-ScriptSourceLine $oldBashrc 'zz-system-proxy.sh')) {
            $script:UnchangedCount++
        }
        else {
            $script:WarnCount++
            Write-Host '[WARN] MSYS2 /etc/bash.bashrc 含非托管代理加载行，未自动修改'
        }
    }
    $zzPath = Join-Path (Join-Path $etc 'profile.d') 'zz-system-proxy.sh'
    $oldZz = Read-TextFile $zzPath
    if ($null -ne $oldZz) {
        if ($oldZz.Contains('SYSTEM_PROXY_SYNC') -or $oldZz.Contains('_SYSPROXY_PROC')) {
            Remove-TargetFile $zzPath 'MSYS2 /etc/profile.d/zz-system-proxy.sh'
        }
        else {
            $script:WarnCount++
            Write-Host '[WARN] MSYS2 zz-system-proxy.sh 不像是本技能生成的文件，已保留'
        }
    }
}

# ---------------------------------------------------------------------------
# PowerShell 7 profile
# ---------------------------------------------------------------------------

function Get-PowerShellProfileTextState {
    param([string]$OldText)
    if ($null -eq $OldText) { return 'missing' }
    if (Test-ManagedBlock $OldText 'powershell') {
        $current = Get-ManagedBlock $OldText 'powershell'
        $expected = Get-ManagedBlock $script:PsTemplate 'powershell'
        if ($current -ceq $expected) { return 'managed-ok' }
        return 'managed-stale'
    }
    if ((ConvertTo-LfNewlines $OldText).Trim() -ceq $script:PsTemplateBody) { return 'legacy-ok' }
    return 'custom-no-block'
}

function Install-PowerShell7 {
    $path = $script:PowerShellProfile
    $display = 'PowerShell 7 profile.ps1'
    $old = Read-TextFile $path
    $state = Get-PowerShellProfileTextState $old
    switch ($state) {
        'missing' { $new = Set-ManagedBlock '' 'powershell' $script:PsTemplate }
        'managed-ok' { $new = Set-ManagedBlock $old 'powershell' $script:PsTemplate }
        'managed-stale' { $new = Set-ManagedBlock $old 'powershell' $script:PsTemplate }
        'legacy-ok' { $new = Set-ManagedBlock '' 'powershell' $script:PsTemplate }
        default { $new = Set-ManagedBlock $old 'powershell' $script:PsTemplate }
    }
    if ($state -eq 'custom-no-block') {
        Set-TargetText $path $display $new $old $true '已保留原有 profile 内容并追加受管代码块'
    }
    else {
        Set-TargetText $path $display $new $old ($null -ne $old)
    }
}

function Get-PowerShell7Status {
    $old = Read-TextFile $script:PowerShellProfile
    $state = Get-PowerShellProfileTextState $old
    if ($state -eq 'managed-ok' -or $state -eq 'legacy-ok') {
        $script:OkCount++
        Write-Host '[OK] PowerShell 7: profile.ps1 代理同步代码块就绪'
    }
    elseif ($state -eq 'managed-stale') {
        $script:DriftCount++
        Write-Host '[DRIFT] PowerShell 7: profile.ps1 受管代码块与模板不一致'
    }
    elseif ($state -eq 'missing') {
        $script:DriftCount++
        Write-Host "[DRIFT] PowerShell 7: 缺少 $($script:PowerShellProfile)"
    }
    else {
        $script:DriftCount++
        Write-Host '[DRIFT] PowerShell 7: profile.ps1 尚未包含代理同步受管代码块'
    }
}

function Uninstall-PowerShell7 {
    $path = $script:PowerShellProfile
    $display = 'PowerShell 7 profile.ps1'
    $old = Read-TextFile $path
    if ($null -eq $old) { $script:UnchangedCount++; return }
    if (Test-ManagedBlock $old 'powershell') {
        $new = Remove-ManagedBlock $old 'powershell'
        if ([string]::IsNullOrWhiteSpace($new)) {
            Remove-TargetFile $path $display
        }
        else {
            Restore-TargetText $path $display $new $old
        }
    }
    elseif ((ConvertTo-LfNewlines $old).Trim() -ceq $script:PsTemplateBody) {
        Remove-TargetFile $path $display
    }
    else {
        $script:UnchangedCount++
    }
}

# ---------------------------------------------------------------------------
# VS Code settings
# ---------------------------------------------------------------------------

function Install-VsCode {
    if ($SkipVsCode -or -not (Test-Path -LiteralPath $script:VsCodeUserDir -PathType Container)) {
        $script:SkipCount++
        if ($SkipVsCode) { Write-Host '[SKIP] VS Code (已指定 -SkipVsCode)' }
        else { Write-Host "[SKIP] VS Code (未找到 $($script:VsCodeUserDir))" }
        return
    }
    $files = @(Get-VsCodeSettingsFiles)
    if ($files.Count -eq 0) {
        $script:UnchangedCount++
        Write-Host '[OK] VS Code: 未发现 settings.json，无需清理'
        return
    }
    foreach ($f in $files) {
        $old = Read-TextFile $f.Path
        $result = Repair-VsCodeSettingsText $old
        if ($result.Changed) {
            $detail = '移除 terminal.integrated.env.windows 中的代理键: ' + ($result.RemovedKeys -join ', ')
            Set-TargetText $f.Path $f.Display $result.Text $old $true $detail
        }
        else {
            $script:UnchangedCount++
            Write-Host "[OK] $($f.Display)"
        }
        foreach ($note in @($result.Notes)) {
            if ($note) {
                $script:WarnCount++
                Write-Host "[WARN] $($f.Display): $note"
            }
        }
        $httpProxy = Get-VsCodeHttpProxySetting $result.Text
        if ($httpProxy.Present) {
            $script:WarnCount++
            Write-Host "[WARN] $($f.Display) 显式设置了 http.proxy=$($httpProxy.Value)，不会跟随系统代理；本技能不修改该手动设置"
        }
    }
}

function Get-VsCodeStatus {
    if ($SkipVsCode -or -not (Test-Path -LiteralPath $script:VsCodeUserDir -PathType Container)) {
        $script:SkipCount++
        if ($SkipVsCode) { Write-Host '[SKIP] VS Code (已指定 -SkipVsCode)' }
        else { Write-Host "[SKIP] VS Code (未找到 $($script:VsCodeUserDir))" }
        return
    }
    $files = @(Get-VsCodeSettingsFiles)
    if ($files.Count -eq 0) {
        $script:OkCount++
        Write-Host '[OK] VS Code: 未发现 settings.json'
        return
    }
    foreach ($f in $files) {
        $old = Read-TextFile $f.Path
        $result = Repair-VsCodeSettingsText $old
        if ($result.Changed) {
            $script:DriftCount++
            Write-Host "[DRIFT] $($f.Display): terminal.integrated.env.windows 仍含代理键: $($result.RemovedKeys -join ', ')"
        }
        else {
            $script:OkCount++
            Write-Host "[OK] $($f.Display): 无硬编码代理环境变量"
        }
        $httpProxy = Get-VsCodeHttpProxySetting $result.Text
        if ($httpProxy.Present) {
            $script:WarnCount++
            Write-Host "[WARN] $($f.Display) 显式设置了 http.proxy=$($httpProxy.Value)，不会跟随系统代理"
        }
    }
}

# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------

function Invoke-Install {
    Write-Host "sync-terminal-proxy $($script:SyncTerminalProxyVersion) - 安装/同步"
    Write-Host ("系统代理: " + (Format-SystemProxyInfo (Get-SystemProxyInfo)))
    Install-GitBash
    Install-Msys2
    Install-PowerShell7
    Install-VsCode
    Write-Host ("完成: 更新 {0} 项，已是最新 {1} 项，跳过 {2} 项，警告 {3} 项" -f $script:ChangeCount, $script:UnchangedCount, $script:SkipCount, $script:WarnCount)
    if ($DryRun) {
        Write-Host '预演模式: 未修改任何文件'
    }
    elseif ($script:BackupDir) {
        Write-Host "备份目录: $($script:BackupDir)"
    }
}

function Invoke-Status {
    Write-Host "sync-terminal-proxy $($script:SyncTerminalProxyVersion) - 状态检查"
    Write-Host ("系统代理: " + (Format-SystemProxyInfo (Get-SystemProxyInfo)))
    Get-GitBashStatus
    Get-Msys2Status
    Get-PowerShell7Status
    Get-VsCodeStatus
    Write-Host ("状态: {0} 项已同步，{1} 项需要同步，{2} 项跳过，{3} 项警告" -f $script:OkCount, $script:DriftCount, $script:SkipCount, $script:WarnCount)
    if ($script:DriftCount -gt 0) { return 1 }
    return 0
}

function Invoke-Uninstall {
    Write-Host "sync-terminal-proxy $($script:SyncTerminalProxyVersion) - 卸载"
    Write-Host ("系统代理: " + (Format-SystemProxyInfo (Get-SystemProxyInfo)))
    Uninstall-GitBash
    Uninstall-Msys2
    Uninstall-PowerShell7
    $script:SkipCount++
    Write-Host '[SKIP] VS Code 的代理键清理不做自动回滚；如需恢复请从备份目录手动还原'
    Write-Host ("完成: 移除/还原 {0} 项，无需改动 {1} 项，跳过 {2} 项，警告 {3} 项" -f $script:RemovedCount, $script:UnchangedCount, $script:SkipCount, $script:WarnCount)
    if ($DryRun) { Write-Host '预演模式: 未修改任何文件' }
}

try {
    if ($Status -and $Uninstall) {
        Write-Host '参数错误: -Status 与 -Uninstall 不能同时使用'
        exit 2
    }
    Initialize-Paths
    if ($Status) {
        $code = Invoke-Status
        exit $code
    }
    if ($Uninstall) {
        Invoke-Uninstall
        exit 0
    }
    Invoke-Install
    exit 0
}
catch {
    Write-Host ("[FATAL] " + $_.Exception.Message)
    exit 1
}
