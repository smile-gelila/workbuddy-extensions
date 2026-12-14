#!/bin/sh
# =============================================================================
# End-to-end tests: a real repository plus a real core.hooksPath, verifying that
# commits are actually blocked
#   usage: sh tests/e2e.sh
#   note: everything happens in temporary repositories; your own git config and
#         repositories are neither read nor modified.
# =============================================================================
set -u

_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." 2>/dev/null && pwd -P) || exit 1
_bin="$_root/bin/commitlint"
_work="$_root/tests/.tmp-e2e"

rm -rf "$_work" 2>/dev/null || true
mkdir -p "$_work/home"
trap 'cd "'"$_root"'" && rm -rf tests/.tmp-e2e' EXIT HUP INT TERM

# Isolated configuration: no leaking in or out of the personal environment
HOME="$_work/home"
GIT_CONFIG_GLOBAL="$_work/gitconfig"
GIT_CONFIG_NOSYSTEM=1
GIT_AUTHOR_NAME='Tester'
GIT_AUTHOR_EMAIL='tester@example.com'
GIT_COMMITTER_NAME='Tester'
GIT_COMMITTER_EMAIL='tester@example.com'
CL_COLOR='never'
export HOME GIT_CONFIG_GLOBAL GIT_CONFIG_NOSYSTEM \
  GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL CL_COLOR

_total=0
_fail=0
_pass() { _total=$((_total + 1)); printf 'PASS  %s\n' "$1"; }
_fail_case() { _total=$((_total + 1)); _fail=$((_fail + 1)); printf 'FAIL  %s\n' "$1"; }

# run_case <description> <ok|no> <command...>
run_case() {
  _desc=$1
  _expect=$2
  shift 2
  _out=$("$@" 2>&1)
  _rc=$?
  if [ "$_expect" = 'ok' ]; then _want=0; else _want=1; fi
  if { [ "$_rc" -eq 0 ] && [ "$_want" -eq 0 ]; } || { [ "$_rc" -ne 0 ] && [ "$_want" -eq 1 ]; }; then
    _pass "$_desc"
  else
    _fail_case "$_desc (exit code $_rc, expected $_expect)"
    printf '%s\n' "$_out" | sed -n '1,12p' | sed 's/^/      /'
  fi
}

_repo="$_work/repo"
mkdir -p "$_repo"
cd "$_repo" || exit 1
git init -q . || exit 1
git config user.name 'Tester'
git config user.email 'tester@example.com'

# ---------------------------------------------------------------------------
printf '\n[1] install\n'
# ---------------------------------------------------------------------------
run_case 'install writes core.hooksPath for the current repository' ok "$_bin" install
_hp=$(git config --local --get core.hooksPath 2>/dev/null) || _hp=''
case "$_hp" in
  */hooks|*\\hooks) _pass "core.hooksPath points at the hooks directory: $_hp" ;;
  *) _fail_case "unexpected core.hooksPath: ${_hp:-<empty>}" ;;
esac
run_case 'range on an empty repository is a friendly no-op' ok "$_bin" range HEAD

# ---------------------------------------------------------------------------
printf '\n[2] message validation\n'
# ---------------------------------------------------------------------------
echo a >a.txt
git add a.txt
run_case 'a non-conforming message is blocked (update: ...)' no git commit -m 'update: tweak something'
[ "$(git rev-list --count HEAD 2>/dev/null || echo 0)" = '0' ] &&
  _pass 'no commit is created after a block' || _fail_case 'a commit was created despite the block'

run_case 'a message without a type is blocked' no git commit -m 'tweaked something'
run_case 'a missing space after the colon is blocked' no git commit -m 'feat:no space'
# POSIX-only way to build a long header (no seq dependency)
_i=1
_long=''
while [ "$_i" -le 80 ]; do
  _long=${_long}a
  _i=$((_i + 1))
done
run_case 'an overlong header is blocked' no git commit -m "feat: $_long"

_out=$(git commit -m 'update: tweak something' 2>&1)
printf '%s' "$_out" | grep -q 'commitlint' &&
  _pass 'a failure prints the commitlint report' || _fail_case 'the commitlint report is missing on failure'

run_case 'a conforming message is accepted' ok git commit -m 'feat(cli): add the init subcommand'
run_case '--no-verify skips the check' ok git commit --no-verify --allow-empty -m 'update: temporary bypass'
run_case 'COMMITLINT_SKIP=1 skips the check' ok env COMMITLINT_SKIP=1 git commit --allow-empty -m 'update: environment bypass'

# ---------------------------------------------------------------------------
printf '\n[3] coexisting with project-owned hooks\n'
# ---------------------------------------------------------------------------
cat >.git/hooks/pre-commit <<'EOF'
#!/bin/sh
echo ran >"$(git rev-parse --show-toplevel)/.precommit-ran"
EOF
chmod +x .git/hooks/pre-commit
echo b >b.txt
git add b.txt
run_case 'the project-owned pre-commit is chained' ok git commit -m 'chore(hooks): verify hook chaining'
[ -f .precommit-ran ] && _pass 'the project-owned pre-commit really ran' || _fail_case 'the project-owned pre-commit did not run'
rm -f .precommit-ran

# ---------------------------------------------------------------------------
printf '\n[4] generated commits\n'
# ---------------------------------------------------------------------------
_base=$(git symbolic-ref --short HEAD)
git checkout -q -b feature
echo c >c.txt
git add c.txt
git commit -q -m 'feat(feature): add c.txt'
git checkout -q "$_base"
echo d >d.txt
git add d.txt
git commit -q -m 'feat(main): add d.txt'
run_case 'merge commits are accepted' ok git merge --no-ff -m "Merge branch 'feature'" feature
run_case 'fixup! commits are accepted' ok git commit --allow-empty -m 'fixup! feat(feature): add c.txt'

# ---------------------------------------------------------------------------
printf '\n[5] repository-level .commitlintrc\n'
# ---------------------------------------------------------------------------
printf 'CL_REQUIRE_SCOPE=1\n' >.commitlintrc
run_case 'with a required scope, a message without one is blocked' no git commit --allow-empty -m 'feat: no scope written'
run_case 'with a required scope, a scoped message passes' ok git commit --allow-empty -m 'feat(ui): scope written'
rm -f .commitlintrc

# ---------------------------------------------------------------------------
printf '\n[6] history validation (CI usage)\n'
# ---------------------------------------------------------------------------
run_case 'range check: passes when every commit conforms' ok "$_bin" range HEAD~2..HEAD
git commit -q --no-verify --allow-empty -m 'bad message in history'
run_case 'range check: fails when history holds a non-conforming commit' no "$_bin" range HEAD~1..HEAD
_out=$("$_bin" range HEAD~1..HEAD 2>&1)
printf '%s' "$_out" | grep -q 'failed' && _pass 'range check names the offending commit' || _fail_case 'range check does not name the offending commit'

# ---------------------------------------------------------------------------
printf '\n[7] status\n'
# ---------------------------------------------------------------------------
_out=$("$_bin" status 2>&1)
printf '%s' "$_out" | grep -q '<- this tool' && _pass 'status recognises this tool' || _fail_case 'status did not recognise the installation'
run_case 'uninstall removes the hooks' ok "$_bin" uninstall
[ -z "$(git config --local --get core.hooksPath 2>/dev/null)" ] &&
  _pass 'the configuration is cleared after uninstall' || _fail_case 'the configuration is left behind after uninstall'
run_case 'no validation happens after uninstall' ok git commit --allow-empty -m 'update: anything goes'

# A foreign core.hooksPath must be left alone, and restored after install/uninstall
git config --local core.hooksPath 'custom-hooks'
_out=$("$_bin" uninstall 2>&1)
_hp=$(git config --local --get core.hooksPath 2>/dev/null) || _hp=''
if [ "$_hp" = 'custom-hooks' ]; then
  _pass 'uninstall preserves a foreign core.hooksPath'
else
  _fail_case "uninstall overwrote a foreign core.hooksPath: ${_hp:-<empty>}"
fi
run_case 'install over a foreign hooksPath succeeds' ok "$_bin" install
run_case 'uninstall restores the previous hooksPath' ok "$_bin" uninstall
_hp=$(git config --local --get core.hooksPath 2>/dev/null) || _hp=''
if [ "$_hp" = 'custom-hooks' ]; then
  _pass 'uninstall restored the backed-up hooksPath'
else
  _fail_case "uninstall did not restore the backed-up hooksPath: ${_hp:-<empty>}"
fi
git config --local --unset core.hooksPath 2>/dev/null || true

# ---------------------------------------------------------------------------
printf '\n[8] global install (recommended)\n'
# ---------------------------------------------------------------------------
_repo2="$_work/repo2"
mkdir -p "$_repo2"
cd "$_repo2" || exit 1
git init -q .
git config user.name 'Tester'
git config user.email 'tester@example.com'

run_case 'install --global writes the global configuration' ok "$_bin" install --global
_hp=$(git config --global --get core.hooksPath 2>/dev/null) || _hp=''
case "$_hp" in
  */hooks|*\\hooks) _pass "global core.hooksPath: $_hp" ;;
  *) _fail_case "unexpected global core.hooksPath: ${_hp:-<empty>}" ;;
esac

echo g >g.txt
git add g.txt
run_case 'after a global install, a fresh repository is blocked too' no git commit -m 'update: global test'
run_case 'after a global install, a conforming message passes' ok git commit -m 'feat: global install works'
run_case 'uninstall --global removes the global installation' ok "$_bin" uninstall --global
run_case 'no validation happens after a global uninstall' ok git commit --allow-empty -m 'update: anything goes'

# ---------------------------------------------------------------------------
printf '\n'
if [ "$_fail" -gt 0 ]; then
  printf 'e2e tests: %d checks, %d failed\n' "$_total" "$_fail"
  exit 1
fi
printf 'e2e tests: all %d checks passed\n' "$_total"
exit 0
