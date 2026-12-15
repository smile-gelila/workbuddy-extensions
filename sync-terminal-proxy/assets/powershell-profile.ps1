# >>> sync-terminal-proxy: powershell >>>
# profile.ps1 - keep PowerShell 7 in sync with the Windows system proxy.
# Loaded for every host ($PROFILE.CurrentUserAllHosts).
#
# Reads HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings
# (ProxyEnable / ProxyServer / ProxyOverride / AutoConfigURL) and exports
# http_proxy, https_proxy, ftp_proxy, all_proxy and no_proxy (upper + lower
# case) for:
#   * native tools started from PowerShell (git, curl.exe, npm, pip, ...), and
#   * PowerShell 7's own web cmdlets (Invoke-WebRequest / Invoke-RestMethod),
#     which honour these variables through .NET HttpClient.DefaultProxy.
#
# Behaviour:
#   * Every new PowerShell process reads the registry, so proxy changes are
#     picked up automatically.
#   * Variables exported here are marked with SYSTEM_PROXY_SYNC=1. When pwsh
#     is started from a synced shell (Git Bash / MSYS2 / PowerShell), the
#     inherited values are refreshed from the registry instead of trusted.
#   * Variables set by the user before the first sync are respected and
#     mirrored between lower and upper case.
#   * Re-run this file (. $PROFILE.CurrentUserAllHosts) to refresh the
#     current session after changing the system proxy.
#
# The body runs in a child scope (& { ... }) so helpers do not leak.

& {
    $proxyVariables = @(
        'http_proxy', 'HTTP_PROXY', 'https_proxy', 'HTTPS_PROXY',
        'ftp_proxy', 'FTP_PROXY', 'all_proxy', 'ALL_PROXY',
        'no_proxy', 'NO_PROXY'
    )

    if ($env:SYSTEM_PROXY_SYNC -eq '1') {
        # Inherited from an earlier sync: those values are ours, refresh them.
        foreach ($name in $proxyVariables) {
            Remove-Item -LiteralPath "Env:$name" -ErrorAction SilentlyContinue
        }
    }
    # Leftovers from the previous implementation of this profile.
    foreach ($stale in 'MSYS2_SYSTEM_PROXY_LOADED', 'MSYS2_SYSTEM_PROXY_PAC', 'SYSTEM_PROXY_PAC') {
        Remove-Item -LiteralPath "Env:$stale" -ErrorAction SilentlyContinue
    }

    # Pick host[:port] for one scheme from "http=a;https=b;ftp=c;socks=d".
    # The legacy plain "host:port" form applies to every scheme.
    function Get-SystemProxyEntry {
        param([string]$Scheme, [string]$Server)
        if ([string]::IsNullOrWhiteSpace($Server)) { return $null }
        if ($Server -notmatch '=') { return $Server.Trim() }
        foreach ($entry in ($Server -split ';')) {
            $pair = $entry -split '=', 2
            if ($pair.Count -eq 2 -and $pair[0].Trim().ToLowerInvariant() -eq $Scheme) {
                return $pair[1].Trim()
            }
        }
        return $null
    }

    # Prefix a scheme unless the value already is a full URL.
    function ConvertTo-SystemProxyUrl {
        param([string]$Value, [string]$Scheme = 'http')
        if ([string]::IsNullOrWhiteSpace($Value)) { return $null }
        if ($Value -match '^[A-Za-z][A-Za-z0-9+.-]*://') { return $Value }
        return "${Scheme}://$Value"
    }

    # Export a lower/upper-case pair. An existing value (explicit user
    # override) wins and is copied to the missing case.
    function Set-SystemProxyEnv {
        param([string]$Name, [string]$Value)
        if ([string]::IsNullOrWhiteSpace($Value)) { return }
        $lower = $Name.ToLowerInvariant()
        $upper = $Name.ToUpperInvariant()
        $lowerValue = [Environment]::GetEnvironmentVariable($lower, 'Process')
        $upperValue = [Environment]::GetEnvironmentVariable($upper, 'Process')
        if (-not [string]::IsNullOrEmpty($lowerValue)) {
            if ([string]::IsNullOrEmpty($upperValue)) {
                [Environment]::SetEnvironmentVariable($upper, $lowerValue, 'Process')
            }
        } elseif (-not [string]::IsNullOrEmpty($upperValue)) {
            [Environment]::SetEnvironmentVariable($lower, $upperValue, 'Process')
        } else {
            [Environment]::SetEnvironmentVariable($lower, $Value, 'Process')
            [Environment]::SetEnvironmentVariable($upper, $Value, 'Process')
        }
    }

    $settings = Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
    if ($null -ne $settings) {
        $enable = [string]$settings.ProxyEnable
        $server = [string]$settings.ProxyServer
        $override = [string]$settings.ProxyOverride
        $pac = [string]$settings.AutoConfigURL

        # ProxyServer is only meaningful when ProxyEnable is on (0x1).
        if ($enable -match '^(1|0x1|0x00000001)$' -and -not [string]::IsNullOrWhiteSpace($server)) {
            $http = Get-SystemProxyEntry 'http' $server
            $https = Get-SystemProxyEntry 'https' $server
            $ftp = Get-SystemProxyEntry 'ftp' $server
            $socks = Get-SystemProxyEntry 'socks' $server

            if ($http) { Set-SystemProxyEnv 'http_proxy' (ConvertTo-SystemProxyUrl $http 'http') }
            if ($https) { Set-SystemProxyEnv 'https_proxy' (ConvertTo-SystemProxyUrl $https 'http') }
            if ($ftp) { Set-SystemProxyEnv 'ftp_proxy' (ConvertTo-SystemProxyUrl $ftp 'http') }

            # SOCKS is an all-protocol fallback only when no HTTP proxy is available.
            $hasHttp = -not [string]::IsNullOrEmpty([Environment]::GetEnvironmentVariable('http_proxy', 'Process'))
            $hasHttps = -not [string]::IsNullOrEmpty([Environment]::GetEnvironmentVariable('https_proxy', 'Process'))
            if ($socks -and -not $hasHttp -and -not $hasHttps) {
                Set-SystemProxyEnv 'all_proxy' (ConvertTo-SystemProxyUrl $socks 'socks5')
            }

            # Windows ProxyOverride ("<local>;localhost;10.*;...") -> comma
            # separated no_proxy list. "<local>" has no portable equivalent.
            $bypass = [System.Collections.Generic.List[string]]::new()
            $seen = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
            foreach ($hostName in @('localhost', '127.0.0.1', '::1')) {
                if ($seen.Add($hostName)) { $bypass.Add($hostName) }
            }
            if (-not [string]::IsNullOrWhiteSpace($override)) {
                foreach ($entry in ($override -split ';')) {
                    $item = $entry.Trim()
                    if ($item -and $item -ne '<local>' -and $seen.Add($item)) { $bypass.Add($item) }
                }
            }
            if ($bypass.Count -gt 0) { Set-SystemProxyEnv 'no_proxy' ($bypass -join ',') }
        }

        # PAC cannot be translated into environment variables; keep the URL around.
        if (-not [string]::IsNullOrWhiteSpace($pac)) {
            [Environment]::SetEnvironmentVariable('SYSTEM_PROXY_PAC', $pac.Trim(), 'Process')
        }
    }

    $env:SYSTEM_PROXY_SYNC = '1'
}
# <<< sync-terminal-proxy: powershell <<<
