# CODEBUDDY.md

This file provides guidance to CodeBuddy Code when working in this repository.

## Repository shape

This repository is the single source of truth for WorkBuddy/CodeBuddy extensions: 1 tool (`git-commitlint`) and 9 skills. Local skill directories are not edited directly; on Windows they are NTFS junctions created by `junction-skill-repository/scripts/link_skills.py`. On other platforms the same script falls back to directory symlinks; on non-NTFS volumes a manual copy must be re-synced by hand.

`README.md` (English) and `README_CN.md` (Chinese) are the user-facing indexes; this file is the agent-facing guide. Keep all three aligned when the repository shape or workflows change.

There is no root build system, package manifest, lint aggregator, or test runner. Each extension directory is self-contained:

- `SKILL.md` is the behavioral spec. Its frontmatter `name` must match the directory name; `version` is the only version source and does not follow git tags.
- `assets/` holds example data and templates; `references/` holds schemas/scoring/design rules; `scripts/` holds standalone Python or PowerShell entry points; `tests/` and skill-level `.gitignore` exist where needed.
- Generated reports, screenshots, `out/`, and library exports are deliverables, not source. Keep them out of commits; files under `assets/` are intentional templates/examples and are source.

Two path rules are hard constraints, not preferences; read the owning `SKILL.md` before changing them:

- `junction-skill-repository` only auto-detects `%USERPROFILE%\OneDrive\workbuddy-extensions` and `D:\OneDrive\workbuddy-extensions`, requiring a direct `.git` child. Use `--repo` for anything else.
- `sync-model-config` only looks for `wordbuddy-models.json` at `%USERPROFILE%\OneDrive` then `D:\OneDrive`; it never searches elsewhere or creates the file.

`git-commitlint` is POSIX sh with zero runtime dependencies. Config precedence is built-in defaults → `~/.commitlintrc` → repository `.commitlintrc` → `COMMITLINT_CONFIG`. Installation writes an **absolute** `core.hooksPath` to `git-commitlint/hooks`, so re-run `install.sh` after moving the repository.

`sync-model-config` scripts dot-source `sync_helpers.ps1`; `install_models_sync.ps1` writes `sync-config.json`, and the guard task reads only that config (default 3-minute S4U loop, whole-file last-write-wins). `sync-terminal-proxy` scripts dot-source `proxy_helpers.ps1`; `sync_terminal_proxy.ps1` installs `assets/system-proxy.sh` and `assets/powershell-profile.ps1` as standalone files or managed blocks (`# >>> sync-terminal-proxy: <tag> >>>`), removes hardcoded proxy keys from VS Code `terminal.integrated.env.windows` with a JSONC scanner, writes a managed `[http] proxy` block to `~/.gitconfig` and a `Host github.com` `ProxyCommand` block (Git's bundled `connect.exe`, `-H` HTTP or `-S` SOCKS) to `~/.ssh/config` using the current registry snapshot (manual `http.proxy` / applicable `ProxyCommand`/`ProxyJump` are respected with a warning), and backs up changed files under `%USERPROFILE%\.sync-terminal-proxy\backup\`; `-Status` exits 1 on drift (including stale Git/GitHub blocks after a proxy port change), `-DryRun` and `-Status` are non-mutating, and `-Uninstall` does not roll back cleaned VS Code settings. `reset-yinxiangbiji-updatedtime` is a Python CLI with `token/status/scan/apply/rollback` subcommands and CSV rollback logs under `out/`.

Report skills (`ai-brief`, `business-finance-brief`, `ai-llm-selection-report`, `taleb-mind-map`, `a-share-review-brief`) share one pipeline: structured JSON or a template copy + references → a generator or metrics/chart script → self-contained single-file HTML → a check script → optional same-name-overwrite library sync. Their check scripts are the real quality gate; the commit hook only validates messages.

## Commands

Run from the repository root unless a skill note says otherwise. Replace `<html>`, `<json>`, etc. with real paths.

### Commit convention and hooks

```bash
./git-commitlint/install.sh                       # local repo
./git-commitlint/install.sh --global              # all repos
./git-commitlint/bin/commitlint status
./git-commitlint/bin/commitlint config
git config --get core.hooksPath
./git-commitlint/bin/commitlint check -f path/to/msg.txt
echo 'feat(api): add endpoint' | ./git-commitlint/bin/commitlint check -
./git-commitlint/bin/commitlint range origin/main..HEAD
./git-commitlint/bin/commitlint uninstall
```

Messages follow Conventional Commits. Repository `.commitlintrc` currently allows `feat fix docs style refactor perf test build ci chore revert`, leaves scope optional, caps the header at 72 characters, requires a blank line before the body, and rejects a trailing period. `COMMITLINT_SKIP=1 git commit ...` skips message validation only; `--no-verify` skips all hooks.

Message language and granularity follow `.codebuddy/rules/git-commit-conventional.md`: use the user-specified language, otherwise the most recent commit's language when identifiable, otherwise English; group related edits into one logical commit and commit dependent groups in order.

### Tests and checks

```bash
sh git-commitlint/tests/all.sh                    # unit -> rules -> e2e
sh git-commitlint/tests/run-tests.sh              # message fixtures only
sh git-commitlint/tests/rules.sh                  # .commitlintrc switches
sh git-commitlint/tests/e2e.sh                    # temporary repos + isolated git config

python -m unittest discover -s junction-skill-repository/tests -v
python -m unittest discover -s junction-skill-repository/tests \
  -p test_link_skills.py -k test_explicit_missing_repo_exits_2 -v   # one test

powershell -NoProfile -ExecutionPolicy Bypass -File sync-model-config\tests\run-tests.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File sync-terminal-proxy\tests\run-tests.ps1
python business-finance-brief/scripts/selftest.py                   # expects SELFTEST_OK
python a-share-review-brief/scripts/selftest.py                     # check_brief fixtures, expects SELFTEST_OK
python taleb-mind-map/tests/check_widths.py                         # structural + CSS assertions
```

`sync-model-config/tests/run-tests.ps1` and `sync-terminal-proxy/tests/run-tests.ps1` are linear assertion scripts with no per-case selector; `sync-terminal-proxy` tests run in temp sandboxes without touching real configs (including a stub `connect.exe` under the sandbox via `-ConnectExe`) and print `ALL TESTS PASSED` / `RESULT passed=N failed=0`. For a single commit-message fixture use `commitlint check -f git-commitlint/tests/cases/valid/feat.txt`. `taleb-mind-map/tests/check_widths.py` asserts the four viewport widths (390/700/800/1000); real rendering still needs a browser.

### Skill entry points

```bash
# Junction skill: always preview before changing local skills
# A skill with frontmatter junction_disabled: true is skipped; any existing repo link is removed.
# Dangling links pointing into the repo are pruned on every run (--prune is a compatible alias).
python junction-skill-repository/scripts/link_skills.py --dry-run
python junction-skill-repository/scripts/link_skills.py --only <skill> --dry-run
python junction-skill-repository/scripts/link_skills.py --only <skill>
python junction-skill-repository/scripts/link_skills.py --prune --dry-run

# AI brief: build -> check -> sync
python ai-brief/scripts/build_ai_brief.py --data <json> --days 15 --out-dir .
python ai-brief/scripts/check_ai_brief.py <html>                     # CHECK_OK
python ai-brief/scripts/sync_to_library.py <html> --if-changed [--dry-run]

# Business/finance brief: supports 日报/周报/月报, presets, and custom windows
python business-finance-brief/scripts/build_report.py --data <json> --dry
python business-finance-brief/scripts/build_report.py --data <json> --mode 周报 --out-dir .
python business-finance-brief/scripts/check_report.py <html>

# A-share review brief: copy template -> edit content -> check -> sync
python a-share-review-brief/scripts/check_brief.py "A股复盘简报 20261214.html"   # BRIEF_OK
python a-share-review-brief/scripts/selftest.py                                  # SELFTEST_OK

# LLM selection report: metrics -> charts -> HTML -> check
python ai-llm-selection-report/scripts/compute_metrics.py <models.json> --json-out <metrics.json>
python ai-llm-selection-report/scripts/render_charts.py <models.json> --out <charts-dir>
python ai-llm-selection-report/scripts/check_report.py <html> --metrics <metrics.json>   # QUALITY_OK

# Taleb mind map: edit template copy, then clean/export
python taleb-mind-map/scripts/clean_html.py <html> --write
python taleb-mind-map/scripts/export_wechat.py <html> -o <wechat-html>

# Evernote time reset: install once, then dry-run before apply
python -m pip install -r reset-yinxiangbiji-updatedtime/scripts/requirements.txt
python reset-yinxiangbiji-updatedtime/scripts/notes_time.py status
python reset-yinxiangbiji-updatedtime/scripts/notes_time.py scan
python reset-yinxiangbiji-updatedtime/scripts/notes_time.py apply --min-delta-days 1
python reset-yinxiangbiji-updatedtime/scripts/notes_time.py rollback --log <csv> [--apply]

# Terminal proxy sync: preview -> install -> status -> uninstall
powershell -NoProfile -ExecutionPolicy Bypass -File sync-terminal-proxy\scripts\sync_terminal_proxy.ps1 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File sync-terminal-proxy\scripts\sync_terminal_proxy.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File sync-terminal-proxy\scripts\sync_terminal_proxy.ps1 -Status
powershell -NoProfile -ExecutionPolicy Bypass -File sync-terminal-proxy\scripts\sync_terminal_proxy.ps1 -Uninstall
```

Windows/PowerShell skills use backslash script paths in their own docs; Git Bash equivalents work with forward slashes. Only `reset-yinxiangbiji-updatedtime` needs third-party Python packages (`evernote3`, `thrift`); the other Python scripts are standard-library only.

For `sync-terminal-proxy`, read `sync-terminal-proxy/SKILL.md` before install/uninstall: they rewrite shell startup files, the PowerShell 7 profile, VS Code settings, `~/.gitconfig` and `~/.ssh/config` (changed files are backed up under `%USERPROFILE%\.sync-terminal-proxy\backup\`). Non-mutating checks:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File sync-terminal-proxy\scripts\sync_terminal_proxy.ps1 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File sync-terminal-proxy\scripts\sync_terminal_proxy.ps1 -Status
```

For `sync-model-config`, read `sync-model-config/SKILL.md` before running install/uninstall: they create/delete symlinks and a scheduled task. Non-mutating checks:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File sync-model-config\scripts\normalize_models_json.ps1 -DryRun
```

## Workflow when changing a skill

1. Edit `SKILL.md` plus the relevant assets/references/scripts; bump `version` in frontmatter (patch for wording, minor for new capability/parameter/branch, major for output/layout/invocation change).
2. Run that skill's own check or selftest. For report skills, validate the generated HTML before delivery; `REPORT_OK` / `CHECK_OK` / `QUALITY_OK` / `BRIEF_OK` / `SELFTEST_OK` are expected markers.
3. If adding a skill, update the README count, skill list, and directory tree in both `README.md` and `README_CN.md`; create `SKILL.md` with `version: 1.0.0`, preview the junction with `--only <new-skill> --dry-run`, then commit as `feat(<skill>): ...`.
4. Never commit generated reports or `out/`; `assets/` templates/examples are source. Never commit any `models.json` containing `apiKey`.
