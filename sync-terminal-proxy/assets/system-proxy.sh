# system-proxy.sh - keep MSYS2 / Git Bash's proxy environment in sync with the
# Windows system proxy (per-user WinINET settings under HKCU\...\Internet Settings).
# Installed by the sync-terminal-proxy skill as:
#   Git Bash : ~/.system-proxy.sh
#              (sourced from ~/.bash_profile and ~/.bashrc)
#   MSYS2    : /etc/profile.d/zz-system-proxy.sh
#              (login: /etc/profile; interactive: /etc/bash.bashrc)
# Tools such as git, curl, wget, pacman, pip, npm, ... honour
# http_proxy / https_proxy / ftp_proxy / all_proxy / no_proxy.
#
# Behaviour:
#   * Every fresh shell reads the registry, so toggling the Windows system
#     proxy (Settings, Clash/v2ray "system proxy", ...) is picked up by the
#     next terminal automatically.
#   * Variables exported here are marked with SYSTEM_PROXY_SYNC=1. A shell
#     started from a synced environment refreshes those values from the
#     registry, so stale values neither leak into child shells nor survive
#     after the system proxy has been disabled.
#   * Variables set by the user before the first sync (e.g. http_proxy=... bash)
#     are respected and mirrored between lower and upper case.
#   * Sourcing this file again in an existing shell forces a refresh.

# Registry values are read through /proc/registry: no subprocess, no console
# window, no MSYS path mangling. reg.exe is only a fallback.
_SYSPROXY_PROC='/proc/registry/HKEY_CURRENT_USER/Software/Microsoft/Windows/CurrentVersion/Internet Settings'
_SYSPROXY_KEY='HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings'

# Read one value; REG_DWORD becomes its decimal value, REG_SZ its text.
_sysproxy_reg() {
  local _name="$1" _file _value= _reg
  if [ -d "$_SYSPROXY_PROC" ]; then
    _file="$_SYSPROXY_PROC/$_name"
    [ -r "$_file" ] || return 0
    if [ "$_name" = ProxyEnable ]; then
      # Absolute paths keep this working in non-login shells whose PATH has
      # not been set up by /etc/profile (e.g. a bare bash.exe from an editor).
      /usr/bin/od -An -tu4 -- "$_file" 2>/dev/null | /usr/bin/tr -d '[:space:]'
    else
      # REG_SZ is stored as its bytes plus a terminating NUL.
      IFS= read -r -d '' _value < "$_file" || true
      printf '%s' "$_value"
    fi
    return 0
  fi
  _reg="${SYSTEM_PROXY_REG:-/c/WINDOWS/system32/reg.exe}"
  _value=$("$_reg" query "$_SYSPROXY_KEY" //v "$_name" 2>/dev/null) || return 0
  printf '%s\n' "$_value" | /usr/bin/tr -d '\r' |
    /usr/bin/sed -n 's/^[[:space:]]*'"$_name"'[[:space:]]\{1,\}REG_[A-Z_]*[[:space:]]\{1,\}//p'
}

# Pick host[:port] for one scheme out of a ProxyServer string such as
# "http=127.0.0.1:11000;https=127.0.0.1:11000;ftp=127.0.0.1:11000;socks=127.0.0.1:11000".
# The legacy plain "host:port" form applies to every scheme.
_sysproxy_pick() {
  local _scheme="$1" _server="$2" _found=
  case "$_server" in
    *=*)
      _found=$(printf '%s' "$_server" | /usr/bin/tr ';' '\n' |
        /usr/bin/awk -F= -v s="$_scheme" 'tolower($1)==s {print $2; exit}')
      ;;
    *)
      _found="$_server"
      ;;
  esac
  printf '%s' "$_found"
}

# Prefix a scheme unless the value already is a full URL.
_sysproxy_url() {
  local _scheme="$1" _value="$2"
  [ -n "$_value" ] || return 0
  case "$_value" in
    *://*) printf '%s' "$_value" ;;
    *)     printf '%s://%s' "$_scheme" "$_value" ;;
  esac
}

# Export lower/upper-case pair. A value that is already present (explicit
# user override) wins and is copied to the missing case.
_sysproxy_export() {
  local _lower="$1" _upper _value="$2" _cur_lower= _cur_upper=
  _upper=$(printf '%s' "$_lower" | /usr/bin/tr '[:lower:]' '[:upper:]')
  eval "_cur_lower=\${$_lower:-}"
  eval "_cur_upper=\${$_upper:-}"
  if [ -n "$_cur_lower" ]; then
    [ -n "$_cur_upper" ] || export "$_upper=$_cur_lower"
  elif [ -n "$_cur_upper" ]; then
    export "$_lower=$_cur_upper"
  else
    export "$_lower=$_value"
    export "$_upper=$_value"
  fi
}

# Values inherited from an earlier sync are ours: drop them and re-read the
# registry below. This is what propagates proxy changes into child shells.
if [ "${SYSTEM_PROXY_SYNC:-}" = "1" ]; then
  unset http_proxy HTTP_PROXY https_proxy HTTPS_PROXY ftp_proxy FTP_PROXY all_proxy ALL_PROXY no_proxy NO_PROXY
fi
# Drop leftovers from the previous implementation of this script.
unset MSYS2_SYSTEM_PROXY_LOADED MSYS2_SYSTEM_PROXY_PAC SYSTEM_PROXY_PAC

_sysproxy_enable=$(_sysproxy_reg ProxyEnable)
_sysproxy_server=$(_sysproxy_reg ProxyServer)
_sysproxy_override=$(_sysproxy_reg ProxyOverride)
_sysproxy_pac=$(_sysproxy_reg AutoConfigURL)

# ProxyServer is only meaningful when ProxyEnable is on (0x1).
case "$_sysproxy_enable" in
  1|0x1|0x00000001) ;;
  *) _sysproxy_server= ;;
esac

if [ -n "$_sysproxy_server" ]; then
  _sysproxy_http=$(_sysproxy_pick http  "$_sysproxy_server")
  _sysproxy_https=$(_sysproxy_pick https "$_sysproxy_server")
  _sysproxy_ftp=$(_sysproxy_pick ftp   "$_sysproxy_server")
  _sysproxy_socks=$(_sysproxy_pick socks "$_sysproxy_server")

  [ -n "$_sysproxy_http" ]  && _sysproxy_export http_proxy  "$(_sysproxy_url http "$_sysproxy_http")"
  [ -n "$_sysproxy_https" ] && _sysproxy_export https_proxy "$(_sysproxy_url http "$_sysproxy_https")"
  [ -n "$_sysproxy_ftp" ]   && _sysproxy_export ftp_proxy   "$(_sysproxy_url http "$_sysproxy_ftp")"

  # SOCKS is an all-protocol fallback only when no HTTP proxy is available.
  if [ -n "$_sysproxy_socks" ] && [ -z "${http_proxy:-}" ] && [ -z "${https_proxy:-}" ]; then
    _sysproxy_export all_proxy "$(_sysproxy_url socks5 "$_sysproxy_socks")"
  fi

  # Windows ProxyOverride ("<local>;localhost;10.*;...") -> comma separated
  # no_proxy list. "<local>" has no portable equivalent, so it is skipped.
  _sysproxy_no=$(printf 'localhost;127.0.0.1;::1;%s' "$_sysproxy_override" | /usr/bin/tr ';' '\n' | /usr/bin/awk '
    { gsub(/\r/, ""); gsub(/^[ \t]+|[ \t]+$/, "") }
    NF && $0 != "<local>" && !seen[tolower($0)]++ { printf "%s%s", (n++ ? "," : ""), $0 }
  ')
  [ -n "$_sysproxy_no" ] && _sysproxy_export no_proxy "$_sysproxy_no"
fi

# PAC cannot be translated into environment variables; keep the URL around.
[ -n "$_sysproxy_pac" ] && export SYSTEM_PROXY_PAC="$_sysproxy_pac"

export SYSTEM_PROXY_SYNC=1

unset -f _sysproxy_reg _sysproxy_pick _sysproxy_url _sysproxy_export
unset _SYSPROXY_PROC _SYSPROXY_KEY
unset _sysproxy_enable _sysproxy_server _sysproxy_override _sysproxy_pac
unset _sysproxy_http _sysproxy_https _sysproxy_ftp _sysproxy_socks _sysproxy_no
