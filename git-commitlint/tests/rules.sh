#!/bin/sh
# =============================================================================
# Rule tests: check that every .commitlintrc switch behaves as documented
#   usage: sh tests/rules.sh
# =============================================================================
set -u

_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." 2>/dev/null && pwd -P) || exit 1
_bin="$_root/bin/commitlint"
_work="$_root/tests/.tmp-rules"

rm -rf "$_work" 2>/dev/null || true
mkdir -p "$_work/home"
trap 'cd "'"$_root"'" && rm -rf tests/.tmp-rules' EXIT HUP INT TERM

HOME="$_work/home"
CL_COLOR='never'
export HOME CL_COLOR

_total=0
_fail=0

# _try <description> <ok|no> <config file> <message file>
_try() {
  _desc=$1
  _want=$2
  _cfg=$3
  _msg=$4
  _total=$((_total + 1))
  _out=$(COMMITLINT_CONFIG="$_cfg" "$_bin" check -f "$_msg" 2>&1)
  _rc=$?
  if [ "$_want" = 'ok' ]; then _ok=1; else _ok=0; fi
  if { [ "$_rc" -eq 0 ] && [ "$_ok" -eq 1 ]; } || { [ "$_rc" -ne 0 ] && [ "$_ok" -eq 0 ]; }; then
    printf 'PASS  %s\n' "$_desc"
  else
    _fail=$((_fail + 1))
    printf 'FAIL  %s (exit code %s)\n' "$_desc" "$_rc"
    printf '%s\n' "$_out" | sed -n '1,10p' | sed 's/^/      /'
  fi
}

# _expect_out <description> <literal-pattern> <yes|no> <config file> <message file>
_expect_out() {
  _desc=$1
  _pat=$2
  _want=$3
  _cfg=$4
  _msg=$5
  _total=$((_total + 1))
  _out=$(COMMITLINT_CONFIG="$_cfg" "$_bin" check -f "$_msg" 2>&1)
  if printf '%s' "$_out" | grep -Fq "$_pat"; then _has=1; else _has=0; fi
  if [ "$_want" = yes ]; then _expect=1; else _expect=0; fi
  if [ "$_has" = "$_expect" ]; then
    printf 'PASS  %s\n' "$_desc"
  else
    _fail=$((_fail + 1))
    printf 'FAIL  %s\n' "$_desc"
    printf '%s\n' "$_out" | sed -n '1,10p' | sed 's/^/      /'
  fi
}

# _expect_file <description> <literal-pattern> <yes|no> <file>
_expect_file() {
  _desc=$1
  _pat=$2
  _want=$3
  _file=$4
  _total=$((_total + 1))
  if grep -Fq "$_pat" "$_file" 2>/dev/null; then _has=1; else _has=0; fi
  if [ "$_want" = yes ]; then _expect=1; else _expect=0; fi
  if [ "$_has" = "$_expect" ]; then
    printf 'PASS  %s\n' "$_desc"
  else
    _fail=$((_fail + 1))
    printf 'FAIL  %s\n' "$_desc"
  fi
}

# _expect_count <description> <literal-pattern> <expected-count> <file>
_expect_count() {
  _desc=$1
  _pat=$2
  _want=$3
  _file=$4
  _total=$((_total + 1))
  _got=$(grep -Fc "$_pat" "$_file" 2>/dev/null) || _got=0
  if [ "$_got" = "$_want" ]; then
    printf 'PASS  %s\n' "$_desc"
  else
    _fail=$((_fail + 1))
    printf 'FAIL  %s (found %s, expected %s)\n' "$_desc" "$_got" "$_want"
  fi
}

# _try_repo <description> <ok|no> <allow-repo-config> <config file> <message file>
_try_repo() {
  _desc=$1
  _want=$2
  _allow=$3
  _cfg=$4
  _msg=$5
  _total=$((_total + 1))
  _out=$(cd "$_work/repo-cfg" && CL_ALLOW_REPO_CONFIG="$_allow" COMMITLINT_CONFIG="$_cfg" "$_bin" check -f "$_msg" 2>&1)
  _rc=$?
  if [ "$_want" = 'ok' ]; then _ok=1; else _ok=0; fi
  if { [ "$_rc" -eq 0 ] && [ "$_ok" -eq 1 ]; } || { [ "$_rc" -ne 0 ] && [ "$_ok" -eq 0 ]; }; then
    printf 'PASS  %s\n' "$_desc"
  else
    _fail=$((_fail + 1))
    printf 'FAIL  %s (exit code %s)\n' "$_desc" "$_rc"
    printf '%s\n' "$_out" | sed -n '1,10p' | sed 's/^/      /'
  fi
}

msg() { printf '%s\n' "$2" >"$_work/$1.txt"; printf '%s' "$_work/$1.txt"; }
cfg() { printf '%s\n' "$2" >"$_work/$1.conf"; printf '%s' "$_work/$1.conf"; }

# ---------------------------------------------------------------------------
printf '\n[1] scope rules\n'
# ---------------------------------------------------------------------------
c=$(cfg scope 'CL_REQUIRE_SCOPE=1')
m=$(msg a 'feat: no scope here')
_try 'required scope: a missing scope is rejected' no "$c" "$m"
m=$(msg b 'feat(api): has a scope')
_try 'required scope: a scoped message passes' ok "$c" "$m"

c=$(cfg scopes 'CL_SCOPES="api web"')
m=$(msg c 'feat(db): scope not in the list')
_try 'scope whitelist rejects an unknown scope' no "$c" "$m"
m=$(msg d 'feat(web): scope in the list')
_try 'scope whitelist accepts a listed scope' ok "$c" "$m"

# ---------------------------------------------------------------------------
printf '\n[2] type / length / case\n'
# ---------------------------------------------------------------------------
c=$(cfg types 'CL_TYPES="feat fix"')
m=$(msg e 'docs: not in the type list')
_try 'custom type list rejects an unlisted type' no "$c" "$m"
m=$(msg f 'fix: in the type list')
_try 'custom type list accepts a listed type' ok "$c" "$m"

c=$(cfg max 'CL_MAX_HEADER=20')
m=$(msg g 'feat: this header is clearly longer than the twenty character limit')
_try 'custom header limit rejects an overlong header' no "$c" "$m"
m=$(msg h 'feat: short header')
_try 'header within the limit passes' ok "$c" "$m"

c=$(cfg lower 'CL_SUBJECT_CASE=lower')
m=$(msg i 'feat: Add Login Page')
_try 'CL_SUBJECT_CASE=lower rejects uppercase' no "$c" "$m"
m=$(msg j 'feat: 增加登录页')
_try 'CL_SUBJECT_CASE=lower accepts a CJK subject' ok "$c" "$m"

# ---------------------------------------------------------------------------
printf '\n[3] exemption switches\n'
# ---------------------------------------------------------------------------
c=$(cfg nmerge 'CL_ALLOW_MERGE=0')
m=$(msg k "Merge branch 'dev'")
_try 'CL_ALLOW_MERGE=0 rejects merge commits' no "$c" "$m"

c=$(cfg nfixup 'CL_ALLOW_FIXUP=0')
m=$(msg l 'fixup! feat: original commit')
_try 'CL_ALLOW_FIXUP=0 rejects fixup! commits' no "$c" "$m"

c=$(cfg wip 'CL_ALLOW_WIP=1')
m=$(msg m 'WIP save point')
_try 'CL_ALLOW_WIP=1 accepts WIP commits' ok "$c" "$m"

# ---------------------------------------------------------------------------
printf '\n[4] custom pattern (gitmoji style)\n'
# ---------------------------------------------------------------------------
c=$(cfg emoji "CL_EXTRA_PATTERN='^:[a-z0-9_+-]+: .+'")
m=$(msg n ':sparkles: add the export feature')
_try 'CL_EXTRA_PATTERN accepts a gitmoji commit' ok "$c" "$m"
m=$(msg o 'just some random text')
_try 'CL_EXTRA_PATTERN leaves other non-conforming messages rejected' no "$c" "$m"

# ---------------------------------------------------------------------------
printf '\n[5] breaking change description\n'
# ---------------------------------------------------------------------------
c=$(cfg breaking 'CL_REQUIRE_BREAKING_DESC=1')
m=$(msg p 'feat(api)!: remove the legacy endpoints')
_try 'required BREAKING CHANGE: a missing description is rejected' no "$c" "$m"
m=$(msg q 'feat(api)!: remove the legacy endpoints')
printf '\nBREAKING CHANGE: the legacy endpoints are retired, migrate to v2.\n' >>"$m"
_try 'required BREAKING CHANGE: passes once the description is present' ok "$c" "$m"

# Everything after the git commit -v divider is diff, never message body
m=$(msg r 'feat(api)!: remove the legacy endpoints')
cat >>"$m" <<'EOF'

# ------------------------ >8 ------------------------
BREAKING CHANGE: this line only lives in the diff and must be ignored
EOF
_try 'the git commit -v diff is not validated' no "$c" "$m"

# ---------------------------------------------------------------------------
printf '\n[6] blank-line / period opt-outs\n'
# ---------------------------------------------------------------------------
c=$(cfg noblank 'CL_BODY_BLANK_LINE=0')
m=$(msg s 'feat: body without a blank line')
printf 'body text right under the header\n' >>"$m"
_try 'CL_BODY_BLANK_LINE=0 accepts a body without a blank line' ok "$c" "$m"
c=$(cfg withblank 'CL_BODY_BLANK_LINE=1')
_try 'CL_BODY_BLANK_LINE=1 still rejects a body without a blank line' no "$c" "$m"

c=$(cfg multiblank 'CL_BODY_BLANK_LINE=1')
m=$(msg v 'feat: multiple blank lines are allowed')
printf '\n\nbody text after two blank lines\n' >>"$m"
_try 'multiple blank lines are accepted' ok "$c" "$m"

c=$(cfg noperiod 'CL_SUBJECT_NO_PERIOD=0')
m=$(msg t 'feat: trailing period is allowed now.')
_try 'CL_SUBJECT_NO_PERIOD=0 accepts a trailing period' ok "$c" "$m"
c=$(cfg withperiod 'CL_SUBJECT_NO_PERIOD=1')
m=$(msg u 'feat: trailing period is still rejected.')
_try 'CL_SUBJECT_NO_PERIOD=1 rejects a trailing period' no "$c" "$m"

# ---------------------------------------------------------------------------
printf '\n[7] help / verbosity / numeric limit / config output\n'
# ---------------------------------------------------------------------------
c=$(cfg nohelp 'CL_HELP=0')
m=$(msg w 'update: no help wanted')
_expect_out 'CL_HELP=0 hides the hint block' 'hints' no "$c" "$m"
c=$(cfg help 'CL_HELP=1')
_expect_out 'CL_HELP=1 shows the hint block' 'hints' yes "$c" "$m"

c=$(cfg verbose 'CL_VERBOSE=1')
m=$(msg x 'feat: verbose pass')
_expect_out 'CL_VERBOSE=1 reports a passing commit' 'commitlint: passed' yes "$c" "$m"
c=$(cfg quiet 'CL_VERBOSE=0')
_expect_out 'CL_VERBOSE=0 stays quiet on success' 'commitlint: passed' no "$c" "$m"

c=$(cfg badmax 'CL_MAX_HEADER=abc')
m=$(msg y 'feat: short header')
_expect_out 'invalid CL_MAX_HEADER is reported' 'invalid CL_MAX_HEADER' yes "$c" "$m"
_try 'invalid CL_MAX_HEADER falls back to 72' ok "$c" "$m"

_out=$("$_bin" config 2>&1)
_cfg_out="$_work/config.out"
printf '%s\n' "$_out" >"$_cfg_out"
_n=$(grep -c '^  CL_' "$_cfg_out") || _n=0
_total=$((_total + 1))
if [ "$_n" -eq 21 ]; then
  printf 'PASS  config prints all 21 rules\n'
else
  _fail=$((_fail + 1))
  printf 'FAIL  config prints all 21 rules (found %s)\n' "$_n"
fi
for _key in CL_HELP CL_VERBOSE CL_ALLOW_REPO_CONFIG CL_COMMENT_CHAR; do
  _expect_file "config includes $_key" "$_key" yes "$_cfg_out"
done

# ---------------------------------------------------------------------------
printf '\n[8] repository config switch and comment character\n'
# ---------------------------------------------------------------------------
_repo="$_work/repo-cfg"
mkdir -p "$_repo"
(cd "$_repo" && git init -q .) || exit 1
printf 'CL_TYPES="custom"\n' >"$_repo/.commitlintrc"
_empty=$(cfg empty2 'CL_COLOR=never')
m=$(msg z 'custom: accepted from repo config')
_try_repo 'CL_ALLOW_REPO_CONFIG=1 loads the repo config' ok 1 "$_empty" "$m"
_try_repo 'CL_ALLOW_REPO_CONFIG=0 ignores the repo config' no 0 "$_empty" "$m"

c=$(cfg cc 'CL_COMMENT_CHAR=";"')
m="$_work/cc.txt"
{
  printf '%s\n' '; editor generated comment'
  printf '%s\n' 'feat: comment char override works'
} >"$m"
_try 'CL_COMMENT_CHAR strips a custom comment prefix' ok "$c" "$m"
c=$(cfg cchash 'CL_COMMENT_CHAR="#"')
_try 'the default "#" does not strip a ";" comment' no "$c" "$m"

# ---------------------------------------------------------------------------
printf '\n[9] template injection and hook chaining\n'
# ---------------------------------------------------------------------------
_hook="$_root/hooks/prepare-commit-msg"
_tmpl=$(cfg tmpl 'CL_TEMPLATE=1')
_notmpl=$(cfg notmpl 'CL_TEMPLATE=0')
_tfile="$_work/tmpl.txt"
printf '%s\n' 'feat: mention commitlint in a normal subject' >"$_tfile"
COMMITLINT_CONFIG="$_tmpl" sh "$_hook" "$_tfile" </dev/null >/dev/null 2>&1
_expect_file 'a subject mentioning commitlint still gets the template' '# commitlint · commit message format:' yes "$_tfile"
printf '%s\n' 'feat: no template wanted' >"$_tfile"
COMMITLINT_CONFIG="$_notmpl" sh "$_hook" "$_tfile" </dev/null >/dev/null 2>&1
_expect_file 'CL_TEMPLATE=0 skips the template' '# commitlint · commit message format:' no "$_tfile"
printf '%s\n' '# commitlint · commit message format: type(scope)!: subject' >"$_tfile"
COMMITLINT_CONFIG="$_tmpl" sh "$_hook" "$_tfile" </dev/null >/dev/null 2>&1
_expect_count 'an existing marker is not duplicated' '# commitlint · commit message format:' 1 "$_tfile"

_repo2="$_work/repo-chain"
mkdir -p "$_repo2"
(cd "$_repo2" && git init -q .) || exit 1
mkdir -p "$_repo2/.git/hooks"
cat >"$_repo2/.git/hooks/pre-commit" <<'EOF'
#!/bin/sh
printf 'ran\n' >"$(git rev-parse --show-toplevel)/.chained"
EOF
chmod +x "$_repo2/.git/hooks/pre-commit"
rm -f "$_repo2/.chained"
(cd "$_repo2" && CL_CHAIN=1 sh "$_root/hooks/pre-commit") >/dev/null 2>&1
_expect_file 'CL_CHAIN=1 runs the repository hook' 'ran' yes "$_repo2/.chained"
rm -f "$_repo2/.chained"
(cd "$_repo2" && CL_CHAIN=0 sh "$_root/hooks/pre-commit") >/dev/null 2>&1
_total=$((_total + 1))
if [ -f "$_repo2/.chained" ]; then
  _fail=$((_fail + 1))
  printf 'FAIL  CL_CHAIN=0 skips the repository hook\n'
else
  printf 'PASS  CL_CHAIN=0 skips the repository hook\n'
fi

# ---------------------------------------------------------------------------
printf '\n'
if [ "$_fail" -gt 0 ]; then
  printf 'rule tests: %d checks, %d failed\n' "$_total" "$_fail"
  exit 1
fi
printf 'rule tests: all %d checks passed\n' "$_total"
exit 0
