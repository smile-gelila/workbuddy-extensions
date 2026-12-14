#!/bin/sh
# =============================================================================
# Generate passthrough hooks: forward git's call to the repository's own
# .git/hooks/<name>
#
# Why: with core.hooksPath set, git only runs hooks from that directory, so the
# hooks under the repository's .git/hooks/ stop firing. This script writes a
# four-line forwarder for every common hook, letting the shared hooks directory
# and project-owned hooks coexist.
#
# Usage: sh tools/gen-passthrough-hooks.sh [--force]
#   existing hooks are kept by default; --force overwrites them
# =============================================================================
set -eu

_force=0
for _arg in "$@"; do
  case "$_arg" in
    --force|-f) _force=1 ;;
    -h|--help)
      printf '%s\n' 'usage: sh tools/gen-passthrough-hooks.sh [--force]'
      exit 0
      ;;
    *) printf '%s\n' "gen-passthrough-hooks: unknown option: $_arg" >&2; exit 2 ;;
  esac
done

_self=$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd -P) || exit 1
_root=$(CDPATH= cd -- "$_self/.." && pwd -P) || exit 1
_hooks="$_root/hooks"

# Client-side hooks to forward (commit-msg / prepare-commit-msg are implemented here)
_names='applypatch-msg pre-applypatch post-applypatch
pre-commit pre-merge-commit pre-push pre-rebase
post-commit post-checkout post-merge post-rewrite'

for _n in $_names; do
  if [ -e "$_hooks/$_n" ] && [ "$_force" != 1 ]; then
    printf 'kept hooks/%s (exists; use --force to overwrite)\n' "$_n"
    continue
  fi
  cat >"$_hooks/$_n" <<EOF
#!/bin/sh
# Provided by git-commitlint: chain to the repository's own .git/hooks/$_n
set -u
_self=\$(CDPATH= cd -- "\$(dirname -- "\$0")" 2>/dev/null && pwd -P) || exit 1
_root=\$(CDPATH= cd -- "\$_self/.." 2>/dev/null && pwd -P) || exit 1
. "\$_root/lib/chain.sh"
cl_chain '$_n' "\$0" "\$@"
exit \$?
EOF
  chmod +x "$_hooks/$_n"
  printf 'generated hooks/%s\n' "$_n"
done
