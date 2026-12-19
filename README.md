# WorkBuddy Extensions

[简体中文](README_CN.md) | **English**

**WorkBuddy in-house extension collection**: 1 tool · 10 skills · 0 connectors.

Skill source lives in a single Git repository: on Windows, skills are linked into local skills directories using NTFS directory junctions; on other platforms it automatically falls back to directory symlinks. Together with commit linting and machine validation, this lets "editing skills" and "using skills" share the same files — the repository is the single source of truth, and local skills directories are just its entry points.

- **Compatibility**: WorkBuddy, CodeBuddy, and any AI agent following the SKILLS specification.
- **Security policy**: [SECURITY.md](SECURITY.md) (vulnerability reporting and sensitive data boundaries).
- **License**: MIT (see [LICENSE](LICENSE)).
- **References**: [WorkBuddy User Manual](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market) · [WorkBuddy Open Platform](https://open.workbuddy.cn/docs/skill)

**Quick navigation**: [Requirements](#requirements) · [Path conventions](#path-conventions) · [Quick start](#quick-start) · [Extensions](#extensions) · [Conventions](#conventions) · [Commit convention](#commit-convention) · [Adding a skill](#adding-a-skill) · [Rollback and uninstall](#rollback-and-uninstall) · [FAQ](#faq) · [Directory structure](#directory-structure)

## Requirements

- **All**: Git; WorkBuddy or CodeBuddy (or another agent compatible with the SKILLS specification)
- **Commit message linting**: POSIX sh + Git (Git Bash / WSL / MSYS on any), zero dependencies, Node.js not required
- **Link skill repository**: Windows + NTFS (uses directory junctions)
- **Sync model config**: Windows + PowerShell + scheduled task (registering the S4U task requires administrator privileges)
- **Sync terminal proxy**: Windows + PowerShell 5.1+; Git Bash / MSYS2 / PowerShell 7 / VS Code / Git are used if present and skipped otherwise; GitHub SSH proxying requires `connect.exe` bundled with Git for Windows
- **Report and data scripts**: Python 3; third-party dependencies are listed in each `SKILL.md`, currently only `reset-yinxiangbiji-updatedtime` needs any (`evernote3`, `thrift`)
- **AI model balance (ai-model-balance)**: Node.js 18+; needs Microsoft Edge or Google Chrome installed (drives the browser to reuse each platform's web login state); the only dependency is `playwright-core` (auto-installed to `~/.ai-model-balance/deps` on first run; offline install steps in `SKILL.md`); `login` needs a desktop session to show the browser window

## Path conventions

Both the repository location and the model data file location are hard constraints, not preferences. Each rule is hardcoded in the corresponding skill's scripts, and the two are independent:

- **Repository location** (`junction-skill-repository` only): only recognizes `%USERPROFILE%\OneDrive\workbuddy-extensions` and `D:\OneDrive\workbuddy-extensions`, identified by a direct `.git` child folder. If neither exists, it reports "repository folder not found" and exits without searching other disks or cloud folders; use `--repo` to specify another path explicitly.
- **Model data file location** (`sync-model-config` only): the cloud data file is named `wordbuddy-models.json`, and only `%USERPROFILE%\OneDrive` and `D:\OneDrive` are checked, in that order, using the first found. If neither exists, it reports "wordbuddy-models.json not found" and aborts without creating a new file or switching directories. It does not depend on the repository location — the symlinked `models.json` files are client-side config at `%USERPROFILE%\.workbuddy\models.json` and `%USERPROFILE%\.codebuddy\models.json`.

So read the path conventions in `junction-skill-repository` before moving the repository, and read those in `sync-model-config` before moving the cloud model file. Also, the commit lint hook writes an absolute path to `git-commitlint/hooks` into `core.hooksPath`; re-run `install.sh` after moving the repository.

## Quick start

1. **Link skills** — point local skills directories at the repository. Recommended: use [Link Skill Repository](junction-skill-repository/SKILL.md) and just ask:

   - "Junction all repository skills to local skills, dry-run first"
   - "Only link business-finance-brief and taleb-mind-map"
   - "Link all repository skills and clean up dangling links"
   - "This skill's SKILL.md has junction_disabled: true; re-sync and remove its link"

   On non-Windows platforms the script automatically falls back to directory symlinks. If the local skills volume is not NTFS (junctions unavailable), you can only **copy** the directory to `%USERPROFILE%\.workbuddy\skills` (or `%USERPROFILE%\.codebuddy\skills` for CodeBuddy): copying keeps two separate copies in the repo and locally, requiring manual sync and serving only as a fallback.

2. **Enable commit message linting** — run once from the repository root:

   ```bash
   ./git-commitlint/install.sh            # current repository only
   ./git-commitlint/install.sh --global   # all repositories
   ```

   Once enabled, every `git commit` validates the commit message using the rules in [`.commitlintrc`](.commitlintrc) at the repository root. See the [commit lint documentation](git-commitlint/README.md) for mechanics and exceptions.

3. **Install dependencies as needed** — most skills use only the standard library; those needing external packages provide install commands in their `SKILL.md`. Currently only one:

   ```bash
   python -m pip install -r ./reset-yinxiangbiji-updatedtime/scripts/requirements.txt
   ```

4. **Verify** — run `./git-commitlint/bin/commitlint status` to confirm the hook is installed; then run `python junction-skill-repository/scripts/link_skills.py --dry-run` (or ask "verify each local skill matches the repository") to confirm each skill's link status matches expectations.

## Extensions

### Tools

- **Git commit message lint** — Conventional Commits commit message validation hook: POSIX sh, zero dependencies, works globally or per repository, supports chaining existing repository hooks and CI range validation. (Platform: cross-platform; docs: [git-commitlint](git-commitlint/README.md))

### Skills

**Infrastructure**

- **Link Skill Repository** — links repository skill directories into local skills directories with NTFS junctions for a single source of truth; supports linking selected skills only, dry-run, force overwrite, disabling a single skill with `junction_disabled: true`, automatic dangling link cleanup, and per-item verification. (Platform: Windows, symlink fallback elsewhere; docs: [junction-skill-repository](junction-skill-repository/SKILL.md))
- **Sync Model Config** — normalizes WorkBuddy / CodeBuddy `models.json` into a single physical file `wordbuddy-models.json` in cloud storage, symlinks both client paths to it, and sets up a scheduled task to heal broken links and structure (every 3 minutes, S4U without a window). (Platform: Windows; docs: [sync-model-config](sync-model-config/SKILL.md))
- **Sync Terminal Proxy** — syncs the Windows system proxy to Git Bash, MSYS2, PowerShell 7, VS Code, Git and GitHub: each Shell / `pwsh` reads the registry at startup and exports proxy variables, child sessions refresh automatically, and stale values are cleared when the proxy is turned off; removes hardcoded stale proxy keys from VS Code integrated terminals; maintains a managed `http.proxy` block in `~/.gitconfig` and a managed `github.com` `ProxyCommand` block in `~/.ssh/config` (using Git's bundled `connect.exe` for HTTP/SOCKS proxies), preserves manual proxy settings, and supports dry-run, status checks, uninstall, and backups. (Platform: Windows; docs: [sync-terminal-proxy](sync-terminal-proxy/SKILL.md))

**Data correction**

- **Reset Evernote Note Updated Time** — scans notes where `updated ≠ created` and batch-aligns them to the creation time, writing a rollback log per note; aborts if the server does not keep the specified value. (Platform: cross-platform; docs: [reset-yinxiangbiji-updatedtime](reset-yinxiangbiji-updatedtime/SKILL.md))

**Balances and usage**

- **AI Model Balance** — one command for balances and usage across WorkBuddy, DeepSeek and MiniMax with numbers matching each web console: WorkBuddy available / total credits broken down into plan base / bonus / top-up / platform reward, DeepSeek topped-up balance, granted balance, total cost and period cost / API requests / tokens, MiniMax plan quotas (5-hour and weekly limits as used percentage with reset countdown, bonus video quota), credit balance and buckets, daily LLM tokens and cache hit rate; drives the local Edge/Chrome via `playwright-core` to reuse the web login state and calls the same APIs from inside the page; supports `--period` (today / 7d / 30d), `--json` and login state management (`status` / `login` / `logout`). (Platform: cross-platform, requires Chrome or Edge and a desktop session; docs: [ai-model-balance](ai-model-balance/SKILL.md))

**Reports and writing**

- **Taleb's Map of Ideas** — weaves Taleb's seven Chinese-edition books into one chain of thought (five-step convergence → seven-book progression route → viewpoints and arguments from the seven translations → full-chain convergence); outputs a self-contained responsive HTML file, optionally exports a WeChat inline version, and supports same-name overwrite sync to the Library. (Platform: cross-platform; docs: [taleb-mind-map](taleb-mind-map/SKILL.md))
- **AI LLM Selection Report** — generates or quarterly updates the "AI LLM Selection Report": compares capability, pricing, and use cases of major Chinese models, outputting a single-file HTML with capability / cost / long-context charts, a price table, scenario cards, three-tier routing, and sources. (Platform: cross-platform; docs: [ai-llm-selection-report](ai-llm-selection-report/SKILL.md))
- **AI Industry Trends** — generates AI industry trends reports (last month / last N days / custom range); four-dimension weighted scoring with dedup keeping up to 64 items, outputting a responsive single-file HTML with sector distribution and key timeline points. (Platform: cross-platform; docs: [ai-industry-trends](ai-industry-trends/SKILL.md))
- **Business & Finance Brief** — generates daily / weekly / monthly / last N days / custom range business and finance briefs; four-dimension weighted scoring with dedup keeping up to 64 items, outputting a responsive single-file HTML with China and US market charts; after delivery, uploads the HTML file itself to the ima personal knowledge base "新闻资讯" with the entry title exactly equal to the report filename (date and .html included), replacing the same-title entry in place without creating new notes. (Platform: cross-platform; docs: [business-finance-brief](business-finance-brief/SKILL.md))
- **A-Share Review** — generates a same-day A-share closing review: verdict first, then seven sections (market overview / themes / capital flows / technicals / drivers & calendar / outlook / sources & definitions), with offline ECharts charts, chart/table toggles, a sticky top section nav, and red-up/green-down colors; machine-validated before delivery, then automatically synced to the Library after delivery (an existing same-name file has its content overwritten in place with the link unchanged; a new file is created only when no same-name file exists). (Platform: cross-platform; docs: [a-share-review](a-share-review/SKILL.md))

> The "docs" link at the end of each item always points to that extension's documentation: tools to `README.md`, skills to `SKILL.md`. For skill usage and boundaries, the respective `SKILL.md` is authoritative; this page is only an index.

### Connectors

None yet. After connecting one, add a bullet item with "Connector / Description / Platform / Docs" and update the count at the top.

## Conventions

- **Source only in the repository**: templates, scripts, references, and examples in `assets/` belong in the repository; generated reports, screenshots, and temporary exports are deliverables. Product directories are ignored by skill-level `.gitignore` files (e.g. `reset-yinxiangbiji-updatedtime/out/`); do not commit them.
- **No secrets in the repository**: `sync-model-config` places `wordbuddy-models.json` containing `apiKey` in the cloud sync folder, and local backups under `~\.workbuddy\sync\backup\` are also plaintext; make sure your cloud account and sharing settings are trusted, and never commit these files. `ai-model-balance` keeps the platform login state it reuses under the local `~/.ai-model-balance/browser-profile` only — it is never written into the skill folder, and cookie / localStorage contents must not be pasted into the repository or chat.
- **Prefer machine validation**: report deliverables should be **self-contained single-file HTML**; run each skill's validation script before delivery. The commit lint hook only validates commit messages and does not replace content validation.
- **Archive by same-name overwrite**: when archiving reports to the Library, overwrite the same-name node to avoid version pile-up.
- **No hardcoded proxy addresses**: `sync-terminal-proxy` maintains startup files, PowerShell 7 profile, `~/.gitconfig`, and `~/.ssh/config` with `# >>> sync-terminal-proxy: <tag> >>>` managed blocks, backing up original files to `%USERPROFILE%\.sync-terminal-proxy\backup\` before changes; Shell / PowerShell read the registry at each startup, while Git and GitHub managed blocks are written at sync time from the current system proxy (re-run sync after switching proxies); VS Code only cleans proxy keys in `terminal.integrated.env.windows` and never modifies a user's explicit `http.proxy` (warns only); manual `http.proxy` in `~/.gitconfig` and `ProxyCommand`/`ProxyJump` applying to `github.com` in `~/.ssh/config` are likewise preserved with a warning only.

## Commit convention

- **Tool**: [git-commitlint](git-commitlint/README.md), following [Conventional Commits](https://www.conventionalcommits.org/).
- **Message language and granularity**: see the FAQ in [git-commitlint](git-commitlint/README.md).
- **Temporary skip**: `COMMITLINT_SKIP=1 git commit ...` skips message validation only; `--no-verify` skips all hooks and is for emergencies only.
- **Manual check**: `echo 'feat(api): add endpoint' | ./git-commitlint/bin/commitlint check -` validates format without committing.

### Versioning

The `version` field in `SKILL.md` frontmatter is the single source of skill version and does not follow repository tags. Bump it when changing behavior:

- **patch**: wording clarifications, typos, non-executing comments
- **minor**: new capabilities, parameters, branches
- **major**: output structure, file layout, or invocation changes

## Adding a skill

1. Create `<skill-name>/` at the repository root with at least a `SKILL.md`. Frontmatter `name` must match the directory name, with `version`, `display_name`, `description` filled in (recommended: also `description_en` with trigger words; add `examples_zh` / `examples_en` when there are fixed phrases).
2. Place resources by purpose in `assets/`, `references/`, and `scripts/`; scripts must run standalone inside the skill directory. Add a skill-level `.gitignore` if there is a product directory.
3. Update three places in this README and the Chinese version `README_CN.md`: the count at the top, the corresponding skill list, and the directory structure.
4. Use "Link Skill Repository" with `--only <new-skill> --dry-run` first, then link and verify item by item after confirming.
5. Commit as `feat(<skill>): ...`; the first version starts at `version: 1.0.0`.

## Rollback and uninstall

- **Unlink a skill**: add `junction_disabled: true` to the skill's `SKILL.md` frontmatter and re-sync (removes the local link automatically), or remove the local link manually with `rmdir`; dangling links are cleaned up automatically during sync. (Source: [junction-skill-repository](junction-skill-repository/SKILL.md))
- **Restore two independent configs**: run `sync-model-config\scripts\uninstall_models_sync.ps1` as administrator (add `-ConfigPath "<config>"` if config is not in the default location) to remove the task and restore two separate `models.json` files. (Source: [sync-model-config](sync-model-config/SKILL.md))
- **Remove terminal proxy sync**: run `sync-terminal-proxy\scripts\sync_terminal_proxy.ps1 -Uninstall` (add `-DryRun` to preview), removing managed blocks (including `~/.gitconfig`, `~/.ssh/config`) and scripts generated by this skill; VS Code proxy keys already cleaned are not rolled back and can be restored manually from `%USERPROFILE%\.sync-terminal-proxy\backup\`. (Source: [sync-terminal-proxy](sync-terminal-proxy/SKILL.md))
- **Undo batch timestamp changes**: write original values back from `rollback_*.csv` in the skill's `out/` directory. (Source: [reset-yinxiangbiji-updatedtime](reset-yinxiangbiji-updatedtime/SKILL.md))
- **Remove commit hooks**: `./git-commitlint/bin/commitlint uninstall` (add `--global` for global). (Source: [git-commitlint](git-commitlint/README.md))

## FAQ

- **Edited a skill but the client shows no change**: local skills may be junctions or older copied duplicates; restart the client to rescan if needed
- **A skill is missing from local skills**: check whether its `SKILL.md` frontmatter has `junction_disabled: true` (disabled items are not linked); set it back to `false` and rerun `link_skills.py`
- **All skills stopped working**: the repository was moved or renamed; rerun `install.sh` and `link_skills.py`
- **Commit rejected with "type not in allowlist"**: `CL_TYPES` in the root `.commitlintrc`; `commitlint config` prints the effective rules
- **Commit hook never runs**: `git config --get core.hooksPath`; if the repository sets a repository-level `core.hooksPath` (e.g. husky), its config takes precedence
- **`models.json` becomes a regular file again**: the app writes config via "temp file + rename"; the guard task self-heals within 3 minutes, which is expected
- **Sync model config says `wordbuddy-models.json` not found**: confirm OneDrive is signed in and synced; auto-detection only checks `%USERPROFILE%\OneDrive` and `D:\OneDrive`. If still missing, pass `-TargetPath` / `-Path` explicitly; do not create a new file or change directories on your own
- **Terminal proxy env vars are stale after changing the proxy port**: already-open terminals do not refresh automatically; open a new terminal, or reload in the current session: Git Bash `. ~/.system-proxy.sh`, MSYS2 `. /etc/profile.d/zz-system-proxy.sh`, PowerShell 7 `. $PROFILE.CurrentUserAllHosts`; VS Code integrated terminals need reopening. Run `sync_terminal_proxy.ps1 -Status` to check each target
- **Git or GitHub SSH still uses the old address after changing the proxy port**: Git and SSH do not run startup scripts; rerun `sync_terminal_proxy.ps1` to refresh managed blocks in `~/.gitconfig` and `~/.ssh/config`; `-Status` reports `[DRIFT] Git` / `[DRIFT] GitHub`; if manual `http.proxy` or `ProxyCommand`/`ProxyJump` applying to `github.com` exists, the skill only warns and does not take over
- **VS Code still does not follow the system proxy**: first check whether `settings.json` / `profiles\*\settings.json` explicitly sets `http.proxy` (the skill only warns, never modifies; clear it); then confirm integrated terminal proxy keys were not written back, run `sync_terminal_proxy.ps1 -DryRun` to preview or `-Status` to check drift
- **System proxy uses PAC auto-configuration**: Shell and PowerShell 7 only keep `SYSTEM_PROXY_PAC` for reference and do not expand PAC rules; tools relying on PAC routing should use a PAC-capable proxy client or manual configuration

## Directory structure

```
.
├── .commitlintrc                       # Commit message rules, effective per repo
├── .gitignore
├── LICENSE
├── README.md                           # English README
├── README_CN.md                        # Chinese README
├── SECURITY.md                         # Security policy
├── ai-model-balance/                   # AI model balance
├── business-finance-brief/             # Business & finance brief
├── git-commitlint/                     # Commit message lint
├── junction-skill-repository/          # Link skill repository
├── ai-industry-trends/                 # AI industry trends
├── a-share-review/                     # A-Share review
├── ai-llm-selection-report/            # AI LLM selection report
├── reset-yinxiangbiji-updatedtime/     # Reset Evernote updated time
├── sync-model-config/                  # Sync model config
├── sync-terminal-proxy/                # Sync terminal proxy
└── taleb-mind-map/                     # Taleb's map of ideas
```

## License

MIT, see [LICENSE](LICENSE). A separate MIT license copy is included in `git-commitlint/` for standalone distribution of that tool.
