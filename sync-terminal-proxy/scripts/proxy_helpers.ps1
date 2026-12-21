# proxy_helpers.ps1 - pure helpers for the sync-terminal-proxy skill.
# Dot-sourced by scripts/sync_terminal_proxy.ps1 and tests/run-tests.ps1.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

$script:SyncTerminalProxyVersion = '1.2.0'

# ---------------------------------------------------------------------------
# Windows system proxy -> normalized snapshot
# ---------------------------------------------------------------------------

function ConvertTo-ProxyUrl {
    param([string]$Value, [string]$Scheme = 'http')
    if ([string]::IsNullOrWhiteSpace($Value)) { return $null }
    $trimmed = $Value.Trim()
    if ($trimmed -match '^[A-Za-z][A-Za-z0-9+.-]*://') { return $trimmed }
    return "${Scheme}://$trimmed"
}

# Pick host[:port] for one scheme out of "http=a;https=b;ftp=c;socks=d".
# The legacy plain "host:port" form applies to every scheme.
function Get-ProxyEntryForScheme {
    param([string]$Scheme, [string]$Server)
    if ([string]::IsNullOrWhiteSpace($Server)) { return $null }
    if ($Server.IndexOf('=') -lt 0) { return $Server.Trim() }
    foreach ($entry in ($Server -split ';')) {
        $pair = $entry -split '=', 2
        if ($pair.Count -eq 2 -and $pair[0].Trim().ToLowerInvariant() -eq $Scheme.ToLowerInvariant()) {
            return $pair[1].Trim()
        }
    }
    return $null
}

# Windows ProxyOverride ("<local>;localhost;10.*;...") -> comma separated list.
# "<local>" has no portable no_proxy equivalent and is skipped.
function ConvertTo-NoProxyList {
    param([string]$Override)
    $items = New-Object System.Collections.ArrayList
    $seen = @{}
    foreach ($hostName in @('localhost', '127.0.0.1', '::1')) {
        if (-not $seen.ContainsKey($hostName)) {
            $seen[$hostName] = $true
            [void]$items.Add($hostName)
        }
    }
    if (-not [string]::IsNullOrWhiteSpace($Override)) {
        foreach ($entry in ($Override -split ';')) {
            $item = $entry.Trim()
            if (-not $item) { continue }
            if ($item -eq '<local>') { continue }
            if (-not $seen.ContainsKey($item)) {
                $seen[$item] = $true
                [void]$items.Add($item)
            }
        }
    }
    return ($items.ToArray() -join ',')
}

# Normalize raw registry values (ProxyEnable / ProxyServer / ProxyOverride /
# AutoConfigURL) into a snapshot shared by status output and tests.
function ConvertFrom-ProxyRegistryValues {
    param($Enable, $Server, $Override, $Pac)
    $enabled = ([string]$Enable) -match '^(1|0x1|0x00000001)$'
    $rawServer = ''
    if ($null -ne $Server) { $rawServer = [string]$Server }
    $http = $null; $https = $null; $ftp = $null; $socks = $null; $noProxy = $null
    if ($enabled -and -not [string]::IsNullOrWhiteSpace($rawServer)) {
        $http = ConvertTo-ProxyUrl (Get-ProxyEntryForScheme 'http' $rawServer) 'http'
        $https = ConvertTo-ProxyUrl (Get-ProxyEntryForScheme 'https' $rawServer) 'http'
        $ftp = ConvertTo-ProxyUrl (Get-ProxyEntryForScheme 'ftp' $rawServer) 'http'
        $rawSocks = Get-ProxyEntryForScheme 'socks' $rawServer
        # SOCKS is an all-protocol fallback only when no HTTP proxy is available.
        if ($rawSocks -and -not $http -and -not $https) {
            $socks = ConvertTo-ProxyUrl $rawSocks 'socks5'
        }
        $noProxy = ConvertTo-NoProxyList ([string]$Override)
    }
    $rawPac = ''
    if ($null -ne $Pac) { $rawPac = [string]$Pac }
    if ($rawPac) { $rawPac = $rawPac.Trim() }
    return [pscustomobject]@{
        Enabled    = $enabled
        RawServer  = $rawServer.Trim()
        HttpProxy  = $http
        HttpsProxy = $https
        FtpProxy   = $ftp
        AllProxy   = $socks
        NoProxy    = $noProxy
        PacUrl     = $rawPac
    }
}

function Get-SystemProxyInfo {
    $path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
    try {
        $p = Get-ItemProperty -Path $path -ErrorAction Stop
    }
    catch {
        return ConvertFrom-ProxyRegistryValues $null $null $null $null
    }
    return ConvertFrom-ProxyRegistryValues $p.ProxyEnable $p.ProxyServer $p.ProxyOverride $p.AutoConfigURL
}

function Format-SystemProxyInfo {
    param($Info)
    if ($null -eq $Info -or -not $Info.Enabled) {
        $text = '未启用（直连）'
        if ($Info -and $Info.PacUrl) { $text += "；PAC=$($Info.PacUrl)" }
        return $text
    }
    $parts = New-Object System.Collections.ArrayList
    if ($Info.HttpProxy)  { [void]$parts.Add("http=$($Info.HttpProxy)") }
    if ($Info.HttpsProxy) { [void]$parts.Add("https=$($Info.HttpsProxy)") }
    if ($Info.FtpProxy)   { [void]$parts.Add("ftp=$($Info.FtpProxy)") }
    if ($Info.AllProxy)   { [void]$parts.Add("all=$($Info.AllProxy)") }
    if ($Info.NoProxy)    { [void]$parts.Add("no_proxy=$($Info.NoProxy)") }
    if ($Info.PacUrl)     { [void]$parts.Add("PAC=$($Info.PacUrl)") }
    return '已启用 | ' + ($parts.ToArray() -join ' | ')
}

# ---------------------------------------------------------------------------
# Text / newline / managed block helpers
# ---------------------------------------------------------------------------

function ConvertTo-LfNewlines {
    param([string]$Text)
    if ($null -eq $Text) { return '' }
    return ($Text -replace "`r`n", "`n" -replace "`r", "`n")
}

function Get-TextNewline {
    param([string]$Text, [string]$Default = "`n")
    if ($Text -and $Text.Contains("`r`n")) { return "`r`n" }
    if ($Text -and $Text.Contains("`n")) { return "`n" }
    return $Default
}

function ConvertTo-NewlineStyle {
    param([string]$Text, [string]$Newline = "`n")
    $lf = ConvertTo-LfNewlines $Text
    if ($Newline -eq "`r`n") { return ($lf -replace "`n", "`r`n") }
    return $lf
}

function Read-TextFile {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    return [System.IO.File]::ReadAllText($Path)
}

function Write-TextFile {
    param([string]$Path, [string]$Text)
    $parent = Split-Path -Path $Path -Parent
    if ($parent -and -not (Test-Path -LiteralPath $parent -PathType Container)) {
        [void](New-Item -ItemType Directory -Path $parent -Force)
    }
    $encoding = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Text, $encoding)
}

function Get-ManagedBlockPattern {
    param([string]$Tag)
    $escaped = [regex]::Escape($Tag)
    return '(?ms)^[ \t]*# >>> sync-terminal-proxy: ' + $escaped + ' >>>[ \t]*\r?\n.*?^[ \t]*# <<< sync-terminal-proxy: ' + $escaped + ' <<<[ \t]*(?:\r?\n)?'
}

function Get-ManagedBlock {
    param([string]$Text, [string]$Tag)
    if ([string]::IsNullOrEmpty($Text)) { return $null }
    $m = [regex]::Match($Text, (Get-ManagedBlockPattern $Tag))
    if (-not $m.Success) { return $null }
    return (ConvertTo-LfNewlines $m.Value).TrimEnd("`n")
}

function Set-ManagedBlock {
    param([string]$Text, [string]$Tag, [string]$Block, [string]$Newline = '')
    $source = $Text
    if ($null -eq $source) { $source = '' }
    $lfBlock = (ConvertTo-LfNewlines $Block).TrimEnd("`n")
    if (-not $Newline) { $Newline = Get-TextNewline $source }
    $styledBlock = ConvertTo-NewlineStyle $lfBlock $Newline
    $pattern = Get-ManagedBlockPattern $Tag

    if ($source -and [regex]::IsMatch($source, $pattern)) {
        $replacement = $styledBlock + $Newline
        # MatchEvaluator avoids '$' substitution in the replacement block.
        $evaluator = [System.Text.RegularExpressions.MatchEvaluator] { param($m) $replacement }
        return [regex]::Replace($source, $pattern, $evaluator)
    }

    if ([string]::IsNullOrWhiteSpace($source)) {
        return $styledBlock + $Newline
    }
    $trimmed = $source.TrimEnd("`r", "`n")
    return $trimmed + $Newline + $Newline + $styledBlock + $Newline
}

function Remove-ManagedBlock {
    param([string]$Text, [string]$Tag)
    if ([string]::IsNullOrEmpty($Text)) { return '' }
    $pattern = Get-ManagedBlockPattern $Tag
    if (-not [regex]::IsMatch($Text, $pattern)) { return $Text }
    $newline = Get-TextNewline $Text
    $result = [regex]::Replace($Text, $pattern, '')
    if ([string]::IsNullOrWhiteSpace($result)) { return '' }
    $result = $result -replace '(\r?\n)+$', ''
    return $result + $newline
}

function Test-ManagedBlock {
    param([string]$Text, [string]$Tag)
    if ([string]::IsNullOrEmpty($Text)) { return $false }
    return [regex]::IsMatch($Text, (Get-ManagedBlockPattern $Tag))
}

# Detect a shell startup line such as:
#   [ -r "$HOME/.system-proxy.sh" ] && . "$HOME/.system-proxy.sh"
#   if [ -r /etc/profile.d/zz-system-proxy.sh ]; then . /etc/profile.d/zz-system-proxy.sh; fi
function Test-ScriptSourceLine {
    param([string]$Text, [string]$ScriptName)
    if ([string]::IsNullOrEmpty($Text)) { return $false }
    $escaped = [regex]::Escape($ScriptName)
    $pattern = '(?m)^[^\r\n#]*?(?:\.|source)[ \t]+[^\r\n]*' + $escaped
    return [regex]::IsMatch($Text, $pattern)
}

# True when a hook file only contains comments/blank lines and proxy sourcing
# lines (the legacy unmanaged layout written before managed blocks existed).
function Test-ProxyOnlyHookFile {
    param([string]$Text, [string]$ScriptName)
    if ([string]::IsNullOrWhiteSpace($Text)) { return $true }
    foreach ($line in ((ConvertTo-LfNewlines $Text) -split "`n")) {
        $t = $line.Trim()
        if (-not $t) { continue }
        if ($t.StartsWith('#')) { continue }
        if ($t -match [regex]::Escape($ScriptName)) { continue }
        return $false
    }
    return $true
}

# ---------------------------------------------------------------------------
# Minimal JSONC scanner (comments, trailing commas, strings with escapes)
# Used to surgically clean VS Code settings without reformatting the file.
# ---------------------------------------------------------------------------

function Skip-JsoncTrivia {
    param([string]$Text, [int]$Index)
    $len = $Text.Length
    $i = $Index
    while ($i -lt $len) {
        $c = $Text[$i]
        if ([char]::IsWhiteSpace($c)) { $i++; continue }
        if ($c -eq '/' -and ($i + 1) -lt $len) {
            $next = $Text[$i + 1]
            if ($next -eq '/') {
                $i += 2
                while ($i -lt $len -and $Text[$i] -ne "`n" -and $Text[$i] -ne "`r") { $i++ }
                continue
            }
            if ($next -eq '*') {
                $i += 2
                while (($i + 1) -lt $len -and -not ($Text[$i] -eq '*' -and $Text[$i + 1] -eq '/')) { $i++ }
                if (($i + 1) -lt $len) { $i += 2 } else { $i = $len }
                continue
            }
        }
        break
    }
    return $i
}

function Read-JsoncString {
    param([string]$Text, [int]$QuoteIndex)
    $len = $Text.Length
    $i = $QuoteIndex + 1
    $sb = New-Object System.Text.StringBuilder
    while ($i -lt $len) {
        $c = $Text[$i]
        if ($c -eq '"') {
            return [pscustomobject]@{ Value = $sb.ToString(); EndIndex = ($i + 1) }
        }
        if ($c -eq '\' -and ($i + 1) -lt $len) {
            $e = [string]$Text[$i + 1]
            $append = $e
            $consumed = 2
            if ($e -eq 'n') { $append = [string][char]10 }
            elseif ($e -eq 'r') { $append = [string][char]13 }
            elseif ($e -eq 't') { $append = [string][char]9 }
            elseif ($e -eq 'b') { $append = [string][char]8 }
            elseif ($e -eq 'f') { $append = [string][char]12 }
            elseif ($e -eq 'u' -and ($i + 5) -lt $len) {
                $hex = $Text.Substring($i + 2, 4)
                try {
                    $append = [string][char][Convert]::ToInt32($hex, 16)
                    $consumed = 6
                } catch { }
            }
            [void]$sb.Append($append)
            $i += $consumed
            continue
        }
        [void]$sb.Append($c)
        $i++
    }
    return [pscustomobject]@{ Value = $sb.ToString(); EndIndex = $len }
}

function Skip-JsoncValue {
    param([string]$Text, [int]$Index)
    $len = $Text.Length
    $i = Skip-JsoncTrivia $Text $Index
    if ($i -ge $len) { return $i }
    $c = $Text[$i]
    if ($c -eq '"') {
        return (Read-JsoncString $Text $i).EndIndex
    }
    if ($c -eq '{' -or $c -eq '[') {
        $depth = 0
        while ($i -lt $len) {
            $ch = $Text[$i]
            if ($ch -eq '"') {
                $i = (Read-JsoncString $Text $i).EndIndex
                continue
            }
            if ($ch -eq '/' -and ($i + 1) -lt $len) {
                $next = $Text[$i + 1]
                if ($next -eq '/') {
                    while ($i -lt $len -and $Text[$i] -ne "`n" -and $Text[$i] -ne "`r") { $i++ }
                    continue
                }
                if ($next -eq '*') {
                    $i += 2
                    while (($i + 1) -lt $len -and -not ($Text[$i] -eq '*' -and $Text[$i + 1] -eq '/')) { $i++ }
                    if (($i + 1) -lt $len) { $i += 2 }
                    continue
                }
            }
            if ($ch -eq '{' -or $ch -eq '[') { $depth++; $i++; continue }
            if ($ch -eq '}' -or $ch -eq ']') {
                $depth--
                $i++
                if ($depth -eq 0) { return $i }
                continue
            }
            $i++
        }
        return $i
    }
    while ($i -lt $len) {
        $ch = $Text[$i]
        if ([char]::IsWhiteSpace($ch) -or $ch -eq ',' -or $ch -eq '}' -or $ch -eq ']') { break }
        if ($ch -eq '/' -and ($i + 1) -lt $len -and ($Text[$i + 1] -eq '/' -or $Text[$i + 1] -eq '*')) { break }
        $i++
    }
    return $i
}

# Parse the members of a JSONC object starting at the '{' at OpenIndex.
# Returns @{ CloseIndex = <int>; Members = @(@{ Name; KeyStart; ValueStart; ValueEnd }) }.
function Get-JsoncObjectMembers {
    param([string]$Text, [int]$OpenIndex)
    $members = @()
    $len = $Text.Length
    if ($OpenIndex -lt 0 -or $OpenIndex -ge $len -or $Text[$OpenIndex] -ne '{') {
        return [pscustomobject]@{ CloseIndex = -1; Members = @() }
    }
    $i = Skip-JsoncTrivia $Text ($OpenIndex + 1)
    $closeIndex = -1
    while ($i -lt $len) {
        if ($Text[$i] -eq '}') { $closeIndex = $i; break }
        if ($Text[$i] -ne '"') { break }
        $keyInfo = Read-JsoncString $Text $i
        $keyStart = $i
        $i = Skip-JsoncTrivia $Text $keyInfo.EndIndex
        if ($i -ge $len -or $Text[$i] -ne ':') { break }
        $i = Skip-JsoncTrivia $Text ($i + 1)
        $valueStart = $i
        $valueEnd = Skip-JsoncValue $Text $i
        if ($valueEnd -le $valueStart) { break }
        $members += [pscustomobject]@{
            Name       = $keyInfo.Value
            KeyStart   = $keyStart
            ValueStart = $valueStart
            ValueEnd   = $valueEnd
        }
        $i = Skip-JsoncTrivia $Text $valueEnd
        if ($i -lt $len -and $Text[$i] -eq ',') {
            $i = Skip-JsoncTrivia $Text ($i + 1)
            continue
        }
        if ($i -lt $len -and $Text[$i] -eq '}') {
            $closeIndex = $i
            break
        }
        break
    }
    return [pscustomobject]@{ CloseIndex = $closeIndex; Members = @($members) }
}

function Get-JsoncRootObject {
    param([string]$Text)
    if ([string]::IsNullOrEmpty($Text)) { return [pscustomobject]@{ CloseIndex = -1; Members = @() } }
    $i = Skip-JsoncTrivia $Text 0
    if ($i -ge $Text.Length -or $Text[$i] -ne '{') {
        return [pscustomobject]@{ CloseIndex = -1; Members = @() }
    }
    return Get-JsoncObjectMembers $Text $i
}

function Test-ProxyEnvKeyName {
    param([string]$Name)
    switch ($Name.ToLowerInvariant()) {
        'http_proxy'  { return $true }
        'https_proxy' { return $true }
        'ftp_proxy'   { return $true }
        'all_proxy'   { return $true }
        'no_proxy'    { return $true }
    }
    return $false
}

# Rebuild a JSONC object from kept members (used only for terminal env objects,
# whose formatting is normalized; unrelated parts of the file stay byte-identical).
function Build-JsoncObjectText {
    param([string]$Text, [int]$OpenIndex, [int]$CloseIndex, $Members)
    $rawMembers = @()
    foreach ($m in $Members) {
        $rawMembers += $Text.Substring($m.KeyStart, $m.ValueEnd - $m.KeyStart)
    }
    $isMultiline = $Text.Substring($OpenIndex, $CloseIndex - $OpenIndex + 1).Contains("`n")
    if (-not $isMultiline) {
        if ($rawMembers.Count -eq 0) { return '{}' }
        return '{ ' + ($rawMembers -join ', ') + ' }'
    }
    $nl = "`n"
    if ($Text.Substring($OpenIndex, $CloseIndex - $OpenIndex + 1).Contains("`r`n")) { $nl = "`r`n" }
    $memberIndent = ''
    if ($Members.Count -gt 0) {
        $firstKey = $Members[0].KeyStart
        $lineStart = $firstKey
        while ($lineStart -gt 0 -and $Text[$lineStart - 1] -ne "`n") { $lineStart-- }
        $prefix = $Text.Substring($lineStart, $firstKey - $lineStart)
        if ($prefix -match '^[ \t]*$') { $memberIndent = $prefix }
    }
    $closeLineStart = $CloseIndex
    while ($closeLineStart -gt 0 -and $Text[$closeLineStart - 1] -ne "`n") { $closeLineStart-- }
    $closeIndent = $Text.Substring($closeLineStart, $CloseIndex - $closeLineStart)
    if ($closeIndent -notmatch '^[ \t]*$') { $closeIndent = '' }
    if ($rawMembers.Count -eq 0) { return "{}" }
    return '{' + $nl + (($rawMembers | ForEach-Object { $memberIndent + $_ }) -join (',' + $nl)) + $nl + $closeIndent + '}'
}

# Remove proxy variables from VS Code's terminal.integrated.env.windows.
# Returns @{ Text; Changed; RemovedKeys; Notes }.
function Repair-VsCodeSettingsText {
    param([string]$Text)
    $removed = @()
    $notes = @()
    if ([string]::IsNullOrEmpty($Text)) {
        return [pscustomobject]@{ Text = $Text; Changed = $false; RemovedKeys = @(); Notes = @() }
    }
    $root = Get-JsoncRootObject $Text
    if ($root.CloseIndex -lt 0) {
        return [pscustomobject]@{ Text = $Text; Changed = $false; RemovedKeys = @(); Notes = @('settings.json 不是可解析的 JSONC 对象，已跳过') }
    }
    $target = $null
    foreach ($m in $root.Members) {
        if ($m.Name -ieq 'terminal.integrated.env.windows') { $target = $m; break }
    }
    if ($null -eq $target) {
        return [pscustomobject]@{ Text = $Text; Changed = $false; RemovedKeys = @(); Notes = @() }
    }
    if ($target.ValueStart -ge $Text.Length -or $Text[$target.ValueStart] -ne '{') {
        return [pscustomobject]@{ Text = $Text; Changed = $false; RemovedKeys = @(); Notes = @('terminal.integrated.env.windows 的值不是对象，已跳过') }
    }
    $envObj = Get-JsoncObjectMembers $Text $target.ValueStart
    if ($envObj.CloseIndex -lt 0) {
        return [pscustomobject]@{ Text = $Text; Changed = $false; RemovedKeys = @(); Notes = @('terminal.integrated.env.windows 无法解析，已跳过') }
    }
    $kept = @()
    foreach ($m in $envObj.Members) {
        if (Test-ProxyEnvKeyName $m.Name) { $removed += $m.Name } else { $kept += $m }
    }
    if ($removed.Count -eq 0) {
        return [pscustomobject]@{ Text = $Text; Changed = $false; RemovedKeys = @(); Notes = @() }
    }

    if ($kept.Count -gt 0) {
        $newObj = Build-JsoncObjectText $Text $target.ValueStart $envObj.CloseIndex $kept
        $newText = $Text.Substring(0, $target.ValueStart) + $newObj + $Text.Substring($envObj.CloseIndex + 1)
        return [pscustomobject]@{ Text = $newText; Changed = $true; RemovedKeys = @($removed); Notes = @() }
    }

    # All proxy keys removed: drop the whole top-level property when it sits on
    # its own line(s); otherwise keep the key with an empty object.
    $keyStart = $target.KeyStart
    $lineStart = $keyStart
    while ($lineStart -gt 0 -and ($Text[$lineStart - 1] -eq ' ' -or $Text[$lineStart - 1] -eq "`t")) { $lineStart-- }
    $standalone = ($lineStart -eq 0 -or $Text[$lineStart - 1] -eq "`n" -or $Text[$lineStart - 1] -eq "`r")
    $after = $target.ValueEnd
    if ($standalone) {
        $j = $after
        while ($j -lt $Text.Length -and ($Text[$j] -eq ' ' -or $Text[$j] -eq "`t")) { $j++ }
        if ($j -lt $Text.Length -and $Text[$j] -eq ',') {
            $j++
            while ($j -lt $Text.Length -and ($Text[$j] -eq ' ' -or $Text[$j] -eq "`t")) { $j++ }
        }
        if ($j -lt $Text.Length -and $Text[$j] -eq "`r") { $j++ }
        if ($j -lt $Text.Length -and $Text[$j] -eq "`n") {
            $j++
            $newText = $Text.Remove($lineStart, $j - $lineStart)
            return [pscustomobject]@{ Text = $newText; Changed = $true; RemovedKeys = @($removed); Notes = @() }
        }
        $standalone = $false
    }
    $newText = $Text.Substring(0, $target.ValueStart) + '{}' + $Text.Substring($target.ValueEnd)
    $notes += 'terminal.integrated.env.windows 与其他内容同行，已保留空对象 {}'
    return [pscustomobject]@{ Text = $newText; Changed = $true; RemovedKeys = @($removed); Notes = @($notes) }
}

# Return @{ Present; Value } for a non-empty top-level "http.proxy" setting.
function Get-VsCodeHttpProxySetting {
    param([string]$Text)
    $result = [pscustomobject]@{ Present = $false; Value = $null }
    if ([string]::IsNullOrEmpty($Text)) { return $result }
    $root = Get-JsoncRootObject $Text
    if ($root.CloseIndex -lt 0) { return $result }
    foreach ($m in $root.Members) {
        if ($m.Name -ieq 'http.proxy') {
            if ($m.ValueStart -lt $Text.Length -and $Text[$m.ValueStart] -eq '"') {
                $val = (Read-JsoncString $Text $m.ValueStart).Value
                if (-not [string]::IsNullOrWhiteSpace($val)) {
                    return [pscustomobject]@{ Present = $true; Value = $val.Trim() }
                }
            }
        }
    }
    return $result
}

# ---------------------------------------------------------------------------
# Git / GitHub proxy helpers
# ---------------------------------------------------------------------------

# Git only honours [http] proxy (https.proxy is ignored by Git), so prefer the
# HTTPS proxy entry, then HTTP, then a SOCKS-only fallback.
function Get-GitProxyValue {
    param($Info)
    if ($null -eq $Info -or -not $Info.Enabled) { return $null }
    if ($Info.HttpsProxy) { return $Info.HttpsProxy }
    if ($Info.HttpProxy) { return $Info.HttpProxy }
    if ($Info.AllProxy) { return $Info.AllProxy }
    return $null
}

function Get-GitConfigBlock {
    param($Info)
    $proxy = Get-GitProxyValue $Info
    if ([string]::IsNullOrWhiteSpace($proxy)) { return $null }
    return (@(
        '# >>> sync-terminal-proxy: git >>>',
        '# Managed by sync-terminal-proxy: git follows the Windows system proxy.',
        '[http]',
        "`tproxy = $proxy",
        '# <<< sync-terminal-proxy: git <<<'
    ) -join "`n")
}

# Manual [http] proxy entries outside the managed block. Kind=global covers
# [http] proxy; Kind=url covers [http "<url>"] proxy (takes precedence for that URL).
function Get-GitManualProxyOverrides {
    param([string]$Text)
    $found = @()
    if ([string]::IsNullOrEmpty($Text)) { return @() }
    $lf = ConvertTo-LfNewlines (Remove-ManagedBlock $Text 'git')
    $section = ''
    $subsection = ''
    foreach ($line in ($lf -split "`n")) {
        $t = $line.Trim()
        if (-not $t -or $t.StartsWith('#') -or $t.StartsWith(';')) { continue }
        $m = [regex]::Match($t, '^\[\s*([A-Za-z0-9.-]+)(?:\s+"((?:[^"\\]|\\.)*)")?\s*\]')
        if ($m.Success) {
            $section = $m.Groups[1].Value.ToLowerInvariant()
            $subsection = ''
            if ($m.Groups[2].Success) { $subsection = $m.Groups[2].Value }
            continue
        }
        $kv = [regex]::Match($t, '^([A-Za-z][A-Za-z0-9-]*)\s*=\s*(.*)$')
        if (-not $kv.Success) { continue }
        if ($kv.Groups[1].Value.ToLowerInvariant() -ne 'proxy') { continue }
        $value = $kv.Groups[2].Value.Trim()
        if ($section -eq 'http') {
            if ($subsection) {
                $found += [pscustomobject]@{ Kind = 'url'; Key = ('http.' + $subsection + '.proxy'); Value = $value }
            }
            else {
                $found += [pscustomobject]@{ Kind = 'global'; Key = 'http.proxy'; Value = $value }
            }
        }
    }
    return @($found)
}

# "http://127.0.0.1:11000/" -> "127.0.0.1:11000" (connect.exe syntax).
function ConvertTo-ProxyHostPort {
    param([string]$Url)
    if ([string]::IsNullOrWhiteSpace($Url)) { return $null }
    $v = $Url.Trim()
    $v = $v -replace '^[A-Za-z][A-Za-z0-9+.-]*://', ''
    $slash = $v.IndexOf('/')
    if ($slash -ge 0) { $v = $v.Substring(0, $slash) }
    $at = $v.LastIndexOf('@')
    if ($at -ge 0) { $v = $v.Substring($at + 1) }
    if ([string]::IsNullOrWhiteSpace($v)) { return $null }
    return $v
}

function Get-GitHubSshProxySpec {
    param($Info)
    if ($null -eq $Info -or -not $Info.Enabled) { return $null }
    if ($Info.HttpProxy) {
        $hp = ConvertTo-ProxyHostPort $Info.HttpProxy
        if ($hp) { return [pscustomobject]@{ Mode = 'http'; HostPort = $hp } }
    }
    if ($Info.HttpsProxy) {
        $hp = ConvertTo-ProxyHostPort $Info.HttpsProxy
        if ($hp) { return [pscustomobject]@{ Mode = 'http'; HostPort = $hp } }
    }
    if ($Info.AllProxy) {
        $hp = ConvertTo-ProxyHostPort $Info.AllProxy
        if ($hp) { return [pscustomobject]@{ Mode = 'socks'; HostPort = $hp } }
    }
    return $null
}

function Get-GitHubSshBlock {
    param($Info, [string]$ConnectExe)
    $spec = Get-GitHubSshProxySpec $Info
    if ($null -eq $spec -or [string]::IsNullOrWhiteSpace($ConnectExe)) { return $null }
    $flag = '-H'
    if ($spec.Mode -eq 'socks') { $flag = '-S' }
    $exe = $ConnectExe.Trim() -replace '\\', '/'
    return (@(
        '# >>> sync-terminal-proxy: github >>>',
        '# Managed by sync-terminal-proxy: route GitHub SSH through the Windows system proxy.',
        'Host github.com',
        "`tProxyCommand `"$exe`" $flag $($spec.HostPort) %h %p",
        '# <<< sync-terminal-proxy: github <<<'
    ) -join "`n")
}

function Test-SshHostPatternMatch {
    param([string[]]$Patterns, [string]$HostName = 'github.com')
    $matched = $false
    foreach ($raw in @($Patterns)) {
        if ([string]::IsNullOrWhiteSpace($raw)) { continue }
        $negated = $false
        $p = $raw.Trim()
        if ($p.StartsWith('!')) { $negated = $true; $p = $p.Substring(1) }
        if (-not $p) { continue }
        $sb = New-Object System.Text.StringBuilder
        foreach ($ch in $p.ToCharArray()) {
            if ($ch -eq '*') { [void]$sb.Append('.*') }
            elseif ($ch -eq '?') { [void]$sb.Append('.') }
            else { [void]$sb.Append([regex]::Escape([string]$ch)) }
        }
        $pattern = '^' + $sb.ToString() + '$'
        if ([regex]::IsMatch($HostName, $pattern, [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)) {
            if ($negated) { return $false }
            $matched = $true
        }
    }
    return $matched
}

# Active ProxyCommand / ProxyJump entries that apply to github.com outside the
# managed github block. Commented lines and blocks for other hosts are ignored.
function Get-SshGithubManualProxies {
    param([string]$Text)
    $found = @()
    if ([string]::IsNullOrWhiteSpace($Text)) { return @() }
    $lf = ConvertTo-LfNewlines (Remove-ManagedBlock $Text 'github')
    $currentHosts = @()
    $inMatch = $false
    $seenBlock = $false
    foreach ($line in ($lf -split "`n")) {
        $t = $line.Trim()
        if (-not $t -or $t.StartsWith('#')) { continue }
        $m = [regex]::Match($t, '^([A-Za-z0-9]+)(?:\s*=\s*|\s+)(.*)$')
        if (-not $m.Success) { continue }
        $keyword = $m.Groups[1].Value.ToLowerInvariant()
        $rest = $m.Groups[2].Value.Trim()
        if ($keyword -eq 'host') {
            $currentHosts = @($rest -split '\s+' | Where-Object { $_ })
            $inMatch = $false
            $seenBlock = $true
            continue
        }
        if ($keyword -eq 'match') {
            $currentHosts = @()
            $inMatch = $true
            $seenBlock = $true
            continue
        }
        if ($keyword -eq 'proxycommand' -or $keyword -eq 'proxyjump') {
            if ($inMatch) { continue }
            $applies = $false
            if ($currentHosts.Count -eq 0) { $applies = -not $seenBlock }
            else { $applies = Test-SshHostPatternMatch $currentHosts 'github.com' }
            if ($applies) {
                $found += [pscustomobject]@{ Key = $keyword; Value = $rest }
            }
        }
    }
    return @($found)
}

# Locate connect.exe bundled with Git for Windows (ucrt64 or mingw64).
function Find-GitConnectExe {
    param([string]$Explicit = '')
    if (-not [string]::IsNullOrWhiteSpace($Explicit)) {
        if (Test-Path -LiteralPath $Explicit -PathType Leaf) { return (Resolve-Path -LiteralPath $Explicit).Path }
        return $null
    }
    $candidates = New-Object System.Collections.ArrayList
    $gitCmd = Get-Command 'git.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($gitCmd -and $gitCmd.Source) {
        $gitRoot = Split-Path -Path (Split-Path -Path $gitCmd.Source -Parent) -Parent
        [void]$candidates.Add((Join-Path $gitRoot 'ucrt64\bin\connect.exe'))
        [void]$candidates.Add((Join-Path $gitRoot 'mingw64\bin\connect.exe'))
        [void]$candidates.Add((Join-Path $gitRoot 'usr\bin\connect.exe'))
    }
    $bases = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, (Join-Path $env:LOCALAPPDATA 'Programs'))
    foreach ($base in $bases) {
        if (-not $base) { continue }
        $gitDir = Join-Path $base 'Git'
        [void]$candidates.Add((Join-Path $gitDir 'ucrt64\bin\connect.exe'))
        [void]$candidates.Add((Join-Path $gitDir 'mingw64\bin\connect.exe'))
        [void]$candidates.Add((Join-Path $gitDir 'usr\bin\connect.exe'))
    }
    foreach ($c in $candidates) {
        if ($c -and (Test-Path -LiteralPath $c -PathType Leaf)) { return (Resolve-Path -LiteralPath $c).Path }
    }
    return $null
}

# Default MSYS2 install roots probed in order when -Msys2Root is not given.
$script:Msys2DefaultSearchRoots = @('C:\msys64', 'D:\msys64')

# Return the first existing MSYS2 root from the candidate list, or $null.
function Find-Msys2Root {
    param([string[]]$Candidates = $script:Msys2DefaultSearchRoots)
    foreach ($c in @($Candidates)) {
        if ([string]::IsNullOrWhiteSpace($c)) { continue }
        if (Test-Path -LiteralPath $c -PathType Container) { return $c }
    }
    return $null
}
