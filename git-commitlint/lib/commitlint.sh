#!/bin/sh
# =============================================================================
# commitlint — commit message validation core (POSIX sh, no third-party runtime;
# uses standard POSIX utilities: od/awk/wc/tr/mktemp/git)
#
# Shared by hooks/* and bin/commitlint; never executed on its own.
# Public entry points:
#   cl_load_config                  load defaults + configuration files
#   cl_validate_message_file FILE   validate a commit message file (strips comments)
#   cl_validate_message_string STR  validate a complete commit message
#   cl_report                       print the failure report (called by the validators)
# =============================================================================

CL_VERSION="1.0.0"

# This file lives in <root>/lib/, so the project root is one level up
if [ -z "${CL_ROOT:-}" ]; then
  CL_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." 2>/dev/null && pwd -P)
fi

# -----------------------------------------------------------------------------
# Default configuration (overridable via ~/.commitlintrc, <repo>/.commitlintrc)
# NOTE: the := form means an explicitly *empty* environment value falls back to
# the default. Disable a rule with 0 (or leave a whitelist empty as documented)
# rather than exporting an empty string.
# -----------------------------------------------------------------------------
cl_set_defaults() {
  : "${CL_TYPES:=feat fix docs style refactor perf test build ci chore revert}"
  : "${CL_SCOPES:=}"
  : "${CL_REQUIRE_SCOPE:=0}"
  : "${CL_MAX_HEADER:=72}"
  : "${CL_SUBJECT_NO_PERIOD:=1}"
  : "${CL_SUBJECT_CASE:=any}"
  : "${CL_BODY_BLANK_LINE:=1}"
  : "${CL_REQUIRE_BREAKING_DESC:=0}"
  : "${CL_ALLOW_MERGE:=1}"
  : "${CL_ALLOW_REVERT:=1}"
  : "${CL_ALLOW_FIXUP:=1}"
  : "${CL_ALLOW_INITIAL:=1}"
  : "${CL_ALLOW_WIP:=0}"
  : "${CL_EXTRA_PATTERN:=}"
  : "${CL_TEMPLATE:=1}"
  : "${CL_CHAIN:=1}"
  : "${CL_COLOR:=auto}"
  : "${CL_HELP:=1}"
  : "${CL_VERBOSE:=0}"
  : "${CL_ALLOW_REPO_CONFIG:=1}"
  : "${CL_COMMENT_CHAR:=}"
}

# -----------------------------------------------------------------------------
# Primitives
# -----------------------------------------------------------------------------

# Character count by UTF-8 code point (locale independent; one CJK char counts as 1)
cl_strlen() {
  if command -v od >/dev/null 2>&1; then
    printf '%s' "$1" | od -An -v -tu1 | awk '
      { for (i = 1; i <= NF; i++) { b = $i + 0; if (b < 128 || b > 191) n++ } }
      END { print n + 0 }'
  else
    printf '%s' "$1" | wc -c | tr -d ' '
  fi
}

# Current repository root (empty outside a repository)
cl_repo_root() {
  git rev-parse --show-toplevel 2>/dev/null || printf ''
}

# git comment character (core.commentChar, "#" by default)
cl_comment_char() {
  _c=${CL_COMMENT_CHAR:-}
  if [ -z "$_c" ]; then
    _c=$(git config --get core.commentChar 2>/dev/null) || _c=''
  fi
  case "$_c" in
    ''|auto) _c='#' ;;
  esac
  printf '%s' "$_c"
}

cl_init_colors() {
  CL_C_RESET='' CL_C_RED='' CL_C_GREEN='' CL_C_YELLOW='' CL_C_DIM='' CL_C_BOLD=''
  _on=0
  case "${CL_COLOR:-auto}" in
    always|on) _on=1 ;;
    never|off|none) _on=0 ;;
    *) [ -t 2 ] && _on=1 ;;
  esac
  [ -n "${NO_COLOR:-}" ] && _on=0
  if [ "$_on" = 1 ]; then
    CL_C_RESET=$(printf '\033[0m')
    CL_C_RED=$(printf '\033[31m')
    CL_C_GREEN=$(printf '\033[32m')
    CL_C_YELLOW=$(printf '\033[33m')
    CL_C_DIM=$(printf '\033[2m')
    CL_C_BOLD=$(printf '\033[1m')
  fi
  return 0
}

cl_err() {
  CL_ERRORS="${CL_ERRORS}$1
"
}

# Drop comment lines and leading blank lines, and cut at the `git commit -v` divider
# $1 = message file  $2 = comment character
cl_strip_comments() {
  awk -v cc="$2" '
    {
      sub(/\r$/, "")                      # tolerate CRLF written by Windows editors
      is_comment = (cc != "" && substr($0, 1, length(cc)) == cc)
      if (is_comment) {
        # ---- >8 ---- is the git commit -v divider; everything after it is diff
        if ($0 ~ />8 *-+ *$/) exit
        next
      }
      if (!started && $0 ~ /^[ \t]*$/) next
      started = 1
      print
    }
  ' "$1"
}

# -----------------------------------------------------------------------------
# Config loading: defaults < ~/.commitlintrc < <repo>/.commitlintrc < $COMMITLINT_CONFIG
# -----------------------------------------------------------------------------
cl_load_config() {
  cl_set_defaults
  _root=$(cl_repo_root)

  if [ -n "${HOME:-}" ] && [ -f "$HOME/.commitlintrc" ]; then
    . "$HOME/.commitlintrc"
  fi

  # Repository config is executable code; set CL_ALLOW_REPO_CONFIG=0 to distrust it
  if [ "${CL_ALLOW_REPO_CONFIG}" = 1 ] && [ -n "$_root" ] && [ -f "$_root/.commitlintrc" ]; then
    . "$_root/.commitlintrc"
  fi

  if [ -n "${COMMITLINT_CONFIG:-}" ] && [ -f "$COMMITLINT_CONFIG" ]; then
    . "$COMMITLINT_CONFIG"
  fi

  # Reject a non-numeric limit loudly instead of silently disabling the rule.
  case "$CL_MAX_HEADER" in
    ''|*[!0-9]*)
      printf '%s\n' "commitlint: invalid CL_MAX_HEADER='$CL_MAX_HEADER' (expected a non-negative integer), using 72" >&2
      CL_MAX_HEADER=72
      ;;
  esac

  CL_REPO_ROOT=$_root
  CL_CONFIG_LOADED=1
}

# -----------------------------------------------------------------------------
# Header parsing: type(scope)!: subject
# -----------------------------------------------------------------------------
cl_parse_header() {
  _hdr=$1
  CL_H_TYPE='' CL_H_SCOPE='' CL_H_SUBJECT='' CL_H_BREAK=0
  CL_H_SEP=0        # 0=no colon 1=colon without space 2=colon + space
  CL_H_NEED_SPACE=0

  _prefix=''
  _rest=''
  _found=0
  _has_scope=0

  # Parentheses form a scope only when they appear before the delimiter colon;
  # "feat: update (api) now" is a plain subject, not a scoped header.
  case "$_hdr" in
    *'('*')'*)
      _pre_paren=${_hdr%%'('*}
      case "$_pre_paren" in
        *':'*) _has_scope=0 ;;
        *)     _has_scope=1 ;;
      esac
      ;;
  esac

  if [ "$_has_scope" = 1 ]; then
    _pre_paren=${_hdr%%'('*}
    _after_open=${_hdr#*'('}
    _sc=${_after_open%%')'*}
    _tail=${_after_open#*')'}
    CL_H_SCOPE=$_sc

    case "$_tail" in
      '!'*) CL_H_BREAK=1; _tail=${_tail#\!} ;;
    esac
    case "$_tail" in
      ':'*)
        _found=1
        _rest=${_tail#?}
        _prefix=$_pre_paren'('$_sc')'
        [ "$CL_H_BREAK" = 1 ] && _prefix=${_prefix}'!'
        ;;
      '') ;;
      *) cl_err "unexpected text \"$_tail\" between the scope and the colon" ;;
    esac
  else
    case "$_hdr" in
      *':')
        _found=1
        _prefix=${_hdr%:}
        _rest=''
        ;;
      *':'*)
        _found=1
        _prefix=${_hdr%%:*}
        _rest=${_hdr#*:}
        ;;
      *) _prefix=$_hdr ;;
    esac
    case "$_prefix" in
      *'!') CL_H_BREAK=1; _prefix=${_prefix%!} ;;
    esac
  fi

  if [ "$_found" = 0 ]; then
    CL_H_TYPE=$_hdr
    return 0
  fi

  case "$_rest" in
    ' '*) CL_H_SEP=2 ;;
    *)    CL_H_SEP=1 ;;
  esac

  _lead=${_rest%%[! ]*}
  CL_H_SUBJECT=${_rest#"$_lead"}
  if [ -n "$_rest" ]; then
    [ "${#_lead}" = 1 ] || CL_H_NEED_SPACE=1
    [ "$CL_H_SEP" = 1 ] && CL_H_NEED_SPACE=1
  fi

  case "$_prefix" in
    *'('*')'*) CL_H_TYPE=${_prefix%%'('*} ;;
    *)         CL_H_TYPE=$_prefix ;;
  esac
  return 0
}

# -----------------------------------------------------------------------------
# Exemptions (merge / revert / fixup / Initial commit / custom pattern)
# -----------------------------------------------------------------------------
cl_is_exempt() {
  _h=$1
  CL_EXEMPT_REASON=''

  if [ -n "${CL_EXTRA_PATTERN}" ]; then
    if printf '%s' "$_h" | grep -Eq "$CL_EXTRA_PATTERN" 2>/dev/null; then
      CL_EXEMPT_REASON='matched CL_EXTRA_PATTERN'
      return 0
    fi
  fi

  case "$_h" in
    'Merge '*)
      [ "$CL_ALLOW_MERGE" = 1 ] && { CL_EXEMPT_REASON='merge commit'; return 0; } ;;
    'Revert '*)
      [ "$CL_ALLOW_REVERT" = 1 ] && { CL_EXEMPT_REASON='revert commit'; return 0; } ;;
    'fixup! '*|'squash! '*|'amend! '*)
      [ "$CL_ALLOW_FIXUP" = 1 ] && { CL_EXEMPT_REASON='autosquash commit'; return 0; } ;;
    'Initial commit')
      [ "$CL_ALLOW_INITIAL" = 1 ] && { CL_EXEMPT_REASON='initial commit'; return 0; } ;;
    'WIP'*|'wip'*)
      [ "$CL_ALLOW_WIP" = 1 ] && { CL_EXEMPT_REASON='WIP commit'; return 0; } ;;
  esac
  return 1
}

# -----------------------------------------------------------------------------
# Individual rules
# -----------------------------------------------------------------------------
cl_check_type() {
  _t=$CL_H_TYPE
  if [ -z "$_t" ]; then
    cl_err "missing type prefix (allowed types: $CL_TYPES)"
    return 0
  fi
  case "$_t" in
    *[!A-Za-z]*) cl_err "type \"$_t\" may only contain ASCII letters"; return 0 ;;
    *[A-Z]*)     cl_err "type \"$_t\" must be lowercase" ;;
  esac
  case " $CL_TYPES " in
    *" $_t "*) return 0 ;;
  esac
  # Case was already reported above; do not add a duplicate "not allowed" error
  _lower=$(printf '%s' "$_t" | tr 'A-Z' 'a-z')
  case " $CL_TYPES " in
    *" $_lower "*) return 0 ;;
  esac
  cl_err "type \"$_t\" is not in the allowed list (allowed types: $CL_TYPES)"
  return 0
}

cl_check_scope() {
  _sc=$CL_H_SCOPE
  if [ -z "$_sc" ]; then
    [ "$CL_REQUIRE_SCOPE" = 1 ] && cl_err 'this repository requires a scope, e.g. "feat(api): ..."'
    return 0
  fi
  case "$_sc" in
    *' '*) cl_err "scope \"$_sc\" must not contain spaces"; return 0 ;;
    *':'*) cl_err "scope \"$_sc\" must not contain ':'"; return 0 ;;
    *'('*) cl_err "scope \"$_sc\" must not contain '('"; return 0 ;;
    *')'*) cl_err "scope \"$_sc\" must not contain ')'"; return 0 ;;
  esac
  if [ -n "$CL_SCOPES" ]; then
    case " $CL_SCOPES " in
      *" $_sc "*) ;;
      *) cl_err "scope \"$_sc\" is not in the allowed list (allowed: $CL_SCOPES)" ;;
    esac
  fi
  return 0
}

cl_check_subject() {
  _subj=$CL_H_SUBJECT
  if [ -z "$_subj" ]; then
    cl_err 'missing description after the colon'
    return 0
  fi
  if [ "$CL_SUBJECT_NO_PERIOD" = 1 ]; then
    case "$_subj" in
      *.) cl_err 'description must not end with a period' ;;
      *。) cl_err 'description must not end with a full-width period "。"' ;;
    esac
  fi
  if [ "$CL_SUBJECT_CASE" = lower ]; then
    case "$_subj" in
      *[A-Z]*) cl_err 'description must be lowercase (set CL_SUBJECT_CASE=any if proper nouns are common)' ;;
    esac
  fi
  return 0
}

# Format-independent checks: trailing whitespace, header length
cl_check_shape() {
  _h=$1
  case "$_h" in
    *' '|*'	') cl_err 'header has trailing whitespace' ;;
  esac
  if [ "$CL_MAX_HEADER" -gt 0 ] 2>/dev/null; then
    _n=$(cl_strlen "$_h")
    if [ "$_n" -gt "$CL_MAX_HEADER" ]; then
      cl_err "header is $_n characters, over the limit of $CL_MAX_HEADER"
    fi
  fi
  return 0
}

cl_check_header() {
  _h=$1
  CL_H_SEP=0
  CL_H_NEED_SPACE=0
  CL_H_BREAK=0
  _fw=0

  # Common IME slips: full-width colon / parentheses. Report only the root cause,
  # not the errors derived from it.
  case "$_h" in
    *'：'*) cl_err 'found a full-width colon "：", use the ASCII colon ":" instead'; _fw=1 ;;
  esac
  case "$_h" in
    *'（'*|*'）'*) cl_err 'found full-width parentheses, use ASCII "(" and ")" instead'; _fw=1 ;;
  esac

  if [ "$_fw" = 0 ]; then
    cl_parse_header "$_h"
    if [ "$CL_H_SEP" = 0 ]; then
      cl_err "missing the \"type: description\" structure (allowed types: $CL_TYPES)"
    else
      [ "$CL_H_NEED_SPACE" = 1 ] && cl_err 'exactly one space is required after the colon, e.g. "feat: description"'
      cl_check_type
      cl_check_scope
      cl_check_subject
    fi
  fi

  cl_check_shape "$_h"
  return 0
}

cl_check_body() {
  _body=$1

  if [ -n "$_body" ] && [ "$CL_BODY_BLANK_LINE" = 1 ]; then
    _l2=$(printf '%s\n' "$_body" | sed -n '1p')
    [ -n "$_l2" ] && cl_err 'a blank line is required between the header and the body'
  fi

  if [ "$CL_H_BREAK" = 1 ] && [ "$CL_REQUIRE_BREAKING_DESC" = 1 ]; then
    printf '%s\n' "${CL_MSG}" | grep -qE '^BREAKING[ -]CHANGE:' ||
      cl_err 'the header marks a breaking change with "!", add a "BREAKING CHANGE: ..." line to the body'
  fi
  return 0
}

# -----------------------------------------------------------------------------
# Failure report
# -----------------------------------------------------------------------------
cl_report() {
  cl_init_colors
  _bar='------------------------------------------------------------'
  {
    printf '%s\n' "${CL_C_RED}${_bar}${CL_C_RESET}"
    printf '%s\n' "${CL_C_RED}${CL_C_BOLD} commitlint · commit message does not follow the convention${CL_C_RESET}"
    printf '%s\n' "${CL_C_RED}${_bar}${CL_C_RESET}"
    if [ -n "${CL_HEADER:-}" ]; then
      printf '%s\n' " ${CL_C_DIM}current header${CL_C_RESET}"
      printf '%s\n' "   ${CL_HEADER}"
      printf '\n'
    fi
    printf '%s\n' " ${CL_C_DIM}expected format${CL_C_RESET}"
    printf '%s\n' '   type(scope)!: subject'
    printf '%s\n' "   ${CL_C_DIM}example: feat(auth): support SMS code login${CL_C_RESET}"
    printf '\n'
    printf '%s\n' " ${CL_C_DIM}issues${CL_C_RESET}"
    printf '%s' "$CL_ERRORS" | while IFS= read -r _e; do
      [ -n "$_e" ] && printf '   %s %s\n' "${CL_C_RED}x${CL_C_RESET}" "$_e"
    done
    if [ "${CL_HELP:-1}" = 1 ]; then
      printf '\n'
      printf '%s\n' " ${CL_C_DIM}hints${CL_C_RESET}"
      printf '%s\n' '   · skip once: git commit --no-verify'
      printf '%s\n' '   · custom rules: .commitlintrc at the repository root (generate one with commitlint init)'
      printf '%s\n' '   · specification: https://www.conventionalcommits.org/'
    fi
    printf '%s\n' "${CL_C_RED}${_bar}${CL_C_RESET}"
  } >&2
}

# -----------------------------------------------------------------------------
# Entry point: string
# -----------------------------------------------------------------------------
cl_validate_message_string() {
  CL_MSG=${1-}
  CL_ERRORS=''
  CL_HEADER=''
  CL_EXEMPT_REASON=''

  # Usable when sourced by other scripts: make sure defaults and config files
  # are loaded even when the caller never invoked cl_load_config explicitly.
  [ "${CL_CONFIG_LOADED:-0}" = 1 ] || cl_load_config

  case "$CL_MSG" in
    ''|*[![:space:]]*) ;;
    *) CL_MSG='' ;;
  esac
  if [ -z "$CL_MSG" ]; then
    cl_err 'commit message is empty, write at least one "type: description" line'
    cl_report
    return 1
  fi

  CL_HEADER=$(printf '%s\n' "$CL_MSG" | sed -n '1p')

  if cl_is_exempt "$CL_HEADER"; then
    [ "${CL_VERBOSE:-0}" = 1 ] && printf '%s\n' "commitlint: passed (${CL_EXEMPT_REASON})" >&2
    return 0
  fi

  cl_check_header "$CL_HEADER"
  cl_check_body "$(printf '%s\n' "$CL_MSG" | sed -n '2,$p')"

  if [ -n "$CL_ERRORS" ]; then
    cl_report
    return 1
  fi

  [ "${CL_VERBOSE:-0}" = 1 ] && printf '%s\n' 'commitlint: passed' >&2
  return 0
}

# -----------------------------------------------------------------------------
# Entry point: file (used by the hook)
# -----------------------------------------------------------------------------
cl_validate_message_file() {
  _file=${1-}
  if [ -z "$_file" ] || [ ! -f "$_file" ]; then
    printf '%s\n' "commitlint: commit message file not found: ${_file:-<empty>}" >&2
    return 1
  fi
  _cc=$(cl_comment_char)
  _msg=$(cl_strip_comments "$_file" "$_cc")
  cl_validate_message_string "$_msg"
}
