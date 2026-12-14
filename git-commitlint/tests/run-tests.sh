#!/bin/sh
# =============================================================================
# Unit tests: validate every message under tests/cases/{valid,invalid}
#   usage: sh tests/run-tests.sh
#   exit code: 0 all passed; 1 at least one failure
# =============================================================================
set -u

_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." 2>/dev/null && pwd -P) || exit 1
_bin="$_root/bin/commitlint"

# Isolate HOME so a personal ~/.commitlintrc cannot affect the results
_iso="$_root/tests/.tmp-home"
rm -rf "$_iso" 2>/dev/null || true
mkdir -p "$_iso"
trap 'cd "'"$_root"'" && rm -rf tests/.tmp-home' EXIT HUP INT TERM
HOME="$_iso"
export HOME
CL_COLOR='never'
CL_VERBOSE=0
export CL_COLOR CL_VERBOSE

_total=0
_fail=0

_bump() { _total=$((_total + 1)); printf '.'; }

_report_fail() {
  _fail=$((_fail + 1))
  printf '\nFAIL  %s\n' "$1"
  [ -n "${2-}" ] && printf '      %s\n' "$2"
}

# ---- cases that must pass ----
for _f in "$_root"/tests/cases/valid/*.txt; do
  [ -f "$_f" ] || continue
  _bump
  if ! _out=$("$_bin" check -f "$_f" 2>&1); then
    _report_fail "expected pass but failed: $(basename "$_f") | header: $(sed -n '1p' "$_f")" \
      "$(printf '%s' "$_out" | sed -n '4,8p' | tr '\n' ' ')"
  fi
done

# ---- cases that must fail ----
for _f in "$_root"/tests/cases/invalid/*.txt; do
  [ -f "$_f" ] || continue
  _bump
  if _out=$("$_bin" check -f "$_f" 2>&1); then
    _report_fail "expected failure but passed: $(basename "$_f") | header: $(sed -n '1p' "$_f")"
  fi
done

# ---- empty input (stdin) ----
_bump
if printf '' | "$_bin" check - >/dev/null 2>&1; then
  _report_fail 'expected failure but passed: empty input (stdin)'
fi

printf '\n'
if [ "$_fail" -gt 0 ]; then
  printf 'unit tests: %d cases, %d failed\n' "$_total" "$_fail"
  exit 1
fi
printf 'unit tests: all %d cases passed\n' "$_total"
exit 0
