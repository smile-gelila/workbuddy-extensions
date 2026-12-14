#!/bin/sh
# =============================================================================
# commitlint — hook chaining
#
# Once core.hooksPath is set, git no longer calls the hooks in the repository's
# own .git/hooks/. This library keeps them working: if a hook with the same name
# exists and is executable, run it first, then continue with our own logic.
# Disable with CL_CHAIN=0.
# =============================================================================

# Resolve a path through symlinks without relying on readlink -f (absent on
# macOS). Falls back to the physical directory when readlink is unavailable.
cl_chain_resolve() {
  _p=$1
  case "$_p" in
    /*|[A-Za-z]:[\\/]*) ;;
    *) _p=$(pwd -P)/$_p ;;
  esac
  _i=0
  while [ "$_i" -lt 10 ]; do
    [ -L "$_p" ] || break
    _l=$(readlink "$_p" 2>/dev/null) || break
    [ -n "$_l" ] || break
    case "$_l" in
      /*|[A-Za-z]:[\\/]*) _p=$_l ;;
      *) _p=$(dirname -- "$_p")/$_l ;;
    esac
    _i=$((_i + 1))
  done
  _dir=$(CDPATH= cd -- "$(dirname -- "$_p")" 2>/dev/null && pwd -P) || return 1
  printf '%s\n' "$_dir/$(basename -- "$_p")"
}

# $1 = hook name  $2 = path of this hook (self-recursion guard)  $3.. = hook args
cl_chain() {
  _name=$1
  _self=$2
  shift 2

  [ "${CL_CHAIN:-1}" = 1 ] || return 0
  command -v git >/dev/null 2>&1 || return 0

  _gitdir=$(git rev-parse --git-common-dir 2>/dev/null) || return 0
  [ -n "$_gitdir" ] || return 0

  case "$_gitdir" in
    /*|[A-Za-z]:[\\/]*) ;;
    *) _gitdir=$(pwd -P)/$_gitdir ;;
  esac

  _tgt="$_gitdir/hooks/$_name"
  [ -f "$_tgt" ] || return 0

  # Self-recursion guard: bail out when the target is this very hook, even if
  # one side is reached through a symlink.
  _tgt_real=$(cl_chain_resolve "$_tgt")
  _self_real=$(cl_chain_resolve "$_self")
  [ "$_tgt_real" = "$_self_real" ] && return 0

  if [ ! -x "$_tgt" ]; then
    printf '%s\n' "commitlint: found $_tgt but it is not executable, skipped (fix with: chmod +x)" >&2
    return 0
  fi

  "$_tgt" "$@"
}
