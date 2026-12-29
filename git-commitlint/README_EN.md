# git-commitlint

[简体中文](README.md) | English

A **git commit message linter written in POSIX sh with no third-party runtime**. It uses standard POSIX utilities (`od`/`awk`/`wc`/`tr`/`mktemp`/`git`). Install it once and any project joins by setting a single `core.hooksPath`; from then on every `git commit` is checked against the [Conventional Commits](https://www.conventionalcommits.org/) convention.

```text
------------------------------------------------------------
 commitlint · commit message does not follow the convention
------------------------------------------------------------
 current header
   update: tweak things

 expected format
   type(scope)!: subject
   example: feat(auth): support SMS code login

 issues
   x type "update" is not in the allowed list (allowed types: feat fix docs style refactor perf test build ci chore revert)

 hints
   · skip once: git commit --no-verify
   · custom rules: .commitlintrc at the repository root (generate one with commitlint init)
   · specification: https://www.conventionalcommits.org/
------------------------------------------------------------
```

## Features

- **No third-party runtime**: `sh`, `git` and standard POSIX utilities (`od`, `awk`, `wc`, `tr`, `mktemp`). No Node, no Python, no npm. Same behaviour on Windows (Git Bash), macOS and Linux.
- **Install once, works everywhere**: `git config --global core.hooksPath <this repo>/hooks` and every repository is validated immediately.
- **Never breaks existing hooks**: built-in passthrough. Hooks in a repository's `.git/hooks/<name>` still run.
- **Configurable rules**: types, scope whitelist, header length, case, required scope and more can be overridden in `.commitlintrc`, and the repository config travels with the code.
- **CJK-friendly**: header length is counted in characters (UTF-8 code points) rather than bytes, and full-width input such as `：` or `（）` is detected with an explicit hint instead of a confusing error.
- **CI-ready**: `commitlint range origin/main..HEAD` validates history without relying on local hooks.
- **Generated commits stay out of the way**: `Merge`, `Revert`, `fixup!`, `squash!`, `amend!` and `Initial commit` are allowed by default; `WIP` commits are allowed when `CL_ALLOW_WIP=1`.

## Quick start

### 1. Put it somewhere permanent

The path is written into your git config, so **do not move or delete it afterwards** (if you do, just run the install step again).

```bash
git clone <this repository> ~/tools/git-commitlint
# or copy the directory to any fixed location, e.g. D:/tools/git-commitlint
```

### 2. Install

```bash
# Option A: every repository of the current user (recommended)
~/tools/git-commitlint/install.sh --global

# Option B: the current repository only
cd /path/to/your-project
/path/to/git-commitlint/install.sh
```

All `install.sh` does is write `core.hooksPath` (and make the hooks executable), so you can also do it by hand:

```bash
# global
git config --global core.hooksPath "D:/tools/git-commitlint/hooks"
# current repository
git config --local  core.hooksPath "D:/tools/git-commitlint/hooks"
```

### 3. Verify

```bash
git commit --allow-empty -m 'update: whatever'
# expected: blocked, with a report explaining what is wrong

git commit --allow-empty -m 'chore: check commit message validation'
# expected: commit succeeds

~/tools/git-commitlint/bin/commitlint status   # is it wired up?
```

`install.sh` prints where the config was written, whether an existing `core.hooksPath` was overwritten, and which hooks are active.

## Commit convention

```
<type>(<scope>)!: <subject>
 │      │      │  └─ description, required, no trailing period
 │      │      └──── optional, marks a breaking change (BC)
 │      └──────────── optional, affected area
 └─────────────────── required, commit type
```

| Type | Meaning |
| --- | --- |
| `feat` | A new feature |
| `fix` | A bug fix |
| `docs` | Documentation only |
| `style` | Formatting (no logic change) |
| `refactor` | Refactoring (neither a feature nor a fix) |
| `perf` | Performance improvement |
| `test` | Adding or updating tests |
| `build` | Build system or dependency changes |
| `ci` | CI configuration or scripts |
| `chore` | Chores (not touching src or test) |
| `revert` | Reverting a previous commit |

```text
feat(auth): support login with an SMS code
fix(order): prevent stock from going negative on concurrent orders
docs: add deployment instructions
refactor(core)!: rewrite the config loader

BREAKING CHANGE: the CONFIG_PATH environment variable is gone, use --config.
```

## Configuration

Rules are layered as **defaults → `~/.commitlintrc` → `<repo>/.commitlintrc` → `$COMMITLINT_CONFIG`**, later entries win. The repository config travels with the code; personal preferences belong in `~/.commitlintrc`.

Generate a fully commented template:

```bash
cd your-project && <this repo>/bin/commitlint init
```

| Setting | Default | Description |
| --- | --- | --- |
| `CL_TYPES` | `feat fix docs style refactor perf test build ci chore revert` | Allowed commit types |
| `CL_SCOPES` | empty | Scope whitelist; empty means unrestricted |
| `CL_REQUIRE_SCOPE` | `0` | Require a scope on every commit |
| `CL_MAX_HEADER` | `72` | Maximum header length in characters; `0` disables the limit |
| `CL_SUBJECT_NO_PERIOD` | `1` | Forbid a trailing period |
| `CL_SUBJECT_CASE` | `any` | `any` / `lower` (no uppercase) |
| `CL_BODY_BLANK_LINE` | `1` | Require a blank line between header and body |
| `CL_REQUIRE_BREAKING_DESC` | `0` | Require `BREAKING CHANGE:` whenever `!` is used |
| `CL_ALLOW_MERGE` | `1` | Allow `Merge ...` |
| `CL_ALLOW_REVERT` | `1` | Allow `Revert ...` |
| `CL_ALLOW_FIXUP` | `1` | Allow `fixup!` / `squash!` / `amend!` |
| `CL_ALLOW_INITIAL` | `1` | Allow `Initial commit` |
| `CL_ALLOW_WIP` | `0` | Allow commits starting with `WIP` |
| `CL_EXTRA_PATTERN` | empty | Extra header pattern to allow (ERE), e.g. gitmoji: `'^:[a-z0-9_+-]+: .+'` |
| `CL_TEMPLATE` | `1` | Write the format hint into the editor buffer |
| `CL_CHAIN` | `1` | Chain to the repository's own hooks of the same name |
| `CL_COLOR` | `auto` | `auto` / `always` / `never` |
| `CL_HELP` | `1` | Print the help block on failure |
| `CL_VERBOSE` | `0` | Print a line when the message passes |
| `CL_ALLOW_REPO_CONFIG` | `1` | Set `0` in `~/.commitlintrc` to ignore `<repo>/.commitlintrc` |
| `CL_COMMENT_CHAR` | empty (auto) | Comment prefix for editor hints; defaults to git `core.commentChar` (`#`) |

Example:

```sh
# .commitlintrc
CL_TYPES="feat fix docs chore"
CL_SCOPES="api web auth"
CL_MAX_HEADER=64
```

> `.commitlintrc` is a shell file that gets sourced. For untrusted repositories, set `CL_ALLOW_REPO_CONFIG=0` in `~/.commitlintrc` to stop the repository config from loading.

## Skipping the check

```bash
git commit --no-verify -m 'update: emergency'   # skip all hooks for this commit
COMMITLINT_SKIP=1 git commit -m '...'           # skip only the message check
```

## Validating in CI

Local hooks can be bypassed with `--no-verify`, so add a second line of defence in CI:

```bash
# validate the commits of this branch against the mainline
/path/to/git-commitlint/bin/commitlint range origin/main..HEAD

# validate the last 20 commits
/path/to/git-commitlint/bin/commitlint range HEAD~20..HEAD
```

GitHub Actions:

```yaml
name: commitlint
on: [pull_request]
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0          # full history is required to resolve origin/main
      - run: git fetch origin main --depth=1
      - run: ~/tools/git-commitlint/bin/commitlint range origin/main..HEAD
```

GitLab CI:

```yaml
commitlint:
  image: alpine/git
  variables:
    GIT_DEPTH: 0                  # disable shallow cloning
  script:
    - ~/tools/git-commitlint/bin/commitlint range "$CI_MERGE_REQUEST_DIFF_BASE_SHA..HEAD"
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
```

The paths above match the `~/tools/git-commitlint` location from Quick start. If you vendor this tool into a repository subdirectory instead (for example `./tools/git-commitlint`), change the command paths to be relative to that repository's checkout.

## Coexisting with existing hooks

Once `core.hooksPath` is set, git runs hooks from that directory only, so the hooks in a repository's `.git/hooks/` stop firing. This tool handles it like this:

- `hooks/commit-msg` and `hooks/prepare-commit-msg` are implemented here;
- the other common hooks (`pre-commit`, `pre-push`, `post-commit`, `post-merge`, ...) are four-line forwarders that run the repository's own `.git/hooks/<name>` first and then exit;
- so a "shared hooks directory" and "project-owned hooks" work at the same time; `CL_CHAIN=0` turns the forwarding off.

Two exceptions to keep in mind:

1. If a repository sets a **repository-level** `core.hooksPath` (husky sets it to `.husky`, for example), the repository setting wins and this tool is bypassed. Either merge both sets of hooks or run `install.sh` inside that repository.
2. A chained repository hook must be executable. Permissions are easily lost on Windows; the error message will tell you to run `chmod +x`.

## Windows notes

- Run `install.sh` in Git Bash; it writes the path in the `D:/a/b` form that git understands.
- Hook files must use **LF** line endings, otherwise they fail with `bad interpreter: /bin/sh^M`. This repository pins `eol=lf` in `.gitattributes`; mind the line endings if you copy files by hand.
- `chmod +x` works under Git Bash and the installer runs it for you. If you see "not executable, skipped", run `chmod +x hooks/*` manually.
- This works in Git Bash / WSL / MSYS only. Committing from plain cmd or PowerShell is fine (IDE-embedded git also calls git.exe) because git runs the hooks through sh.

## Command reference

```text
commitlint <command> [options]

check [file|-]        validate one commit message (default: .git/COMMIT_EDITMSG)
range <A..B|rev>      validate a range of commits
install [--global]    install the hooks (set core.hooksPath)
uninstall [--global]  uninstall the hooks
status                show installation status
config                print every rule currently in effect
init [--force]        write a .commitlintrc template into the current repository
version               print the version
help                  print help
```

`check` also reads from standard input (pipe) and accepts `-e <file>`, which makes it easy to wire into other toolchains.

## FAQ

**Nothing happens when I commit?**

```bash
git config --get core.hooksPath    # does it point at this project's hooks directory?
ls -l "$(git config --get core.hooksPath)/commit-msg"   # does it exist and is it executable?
./bin/commitlint status            # self-check
```

**Do I need to restart anything after editing `.commitlintrc`?** No, it is re-read on every commit.

**Does a colon inside the subject confuse the parser?** Only the first colon splits, so `fix: handle http://x correctly` works.

**Why is a CJK header not reported as too long?** Length is counted in characters: one CJK character counts as 1. The `type: ` prefix counts too.

**Can I warn without blocking?** Set `CL_VERBOSE=1` to see passing commits too. Reporting without blocking is better done in CI; locally you would have to wrap `commit-msg` in a script that ignores the exit code.

**What about submodules?** A `--global` install applies to submodules as well. If a submodule sets its own repository-level `core.hooksPath`, that setting wins.

**How to choose the language for commit messages?** Match the conditions in order: 1) Use the language specified by the user; 2) Refer to the primary language of the last three commit messages; 3) Default to English.

**What granularity should commits be split into?** Split changes: group related changes into a single commit, ideally one logical unit of change rather than a mix of unrelated edits. For example, adding a new feature. Commit groups in batches: commit each group in dependency order. For example, if adding two features A and B where B logically depends on A, commit A and then B.


## Layout

```text
git-commitlint/
├── hooks/                    # core.hooksPath points here
│   ├── commit-msg            # message validation (the core)
│   ├── prepare-commit-msg    # format hint inside the editor
│   └── pre-commit …          # the rest: forward to the repository's own hooks
├── lib/
│   ├── commitlint.sh         # the validation rules
│   └── chain.sh              # hook forwarding
├── bin/commitlint            # command line tool
├── config/commitlintrc.example  # template copied by `commitlint init`
├── tests/                    # unit / rule / end-to-end tests
├── tools/gen-passthrough-hooks.sh
├── install.sh
├── README.md
└── README_EN.md
```

The effective `.commitlintrc` is **not** inside this tool's directory: `commitlint init` writes it to the root of the repository being linted. `~/.commitlintrc` and `$COMMITLINT_CONFIG` are read as well (see Configuration for precedence).

## Development and testing

```bash
sh tests/run-tests.sh   # 30 fixtures + 1 stdin case: valid and invalid commit messages
sh tests/rules.sh       # 43 checks: configuration switches and hook behaviour
sh tests/e2e.sh         # 35 checks: real repositories + core.hooksPath (incl. global install)
sh tests/all.sh         # everything at once
```

The end-to-end suite creates temporary repositories with an isolated `HOME` and `GIT_CONFIG_GLOBAL`, so your git configuration is untouched.

A few cases are intentionally in Chinese: the fixtures `long-cjk.txt`, `cjk-72.txt`, `cjk-73.txt`, `fullwidth-colon.txt`, `fullwidth-paren.txt` and `fullwidth-period.txt`, plus the CJK subject in `tests/rules.sh`. They cover character counting and full-width input handling, so keep them when editing the suite.

## License

[MIT](../LICENSE) License.
