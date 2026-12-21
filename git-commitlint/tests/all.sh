#!/bin/sh
# =============================================================================
# Run every test suite: unit -> rules -> end-to-end
#   usage: sh tests/all.sh
# =============================================================================
set -u

_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." 2>/dev/null && pwd -P) || exit 1
_rc=0

for _t in run-tests rules e2e; do
  printf '\n==================== %s ====================\n' "$_t"
  sh "$_root/tests/$_t.sh" || _rc=1
done

printf '\n'
if [ "$_rc" -eq 0 ]; then
  printf 'all tests passed\n'
else
  printf 'some tests failed\n'
fi
exit "$_rc"
