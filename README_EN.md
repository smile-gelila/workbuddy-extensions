# WorkBuddy Extensions

[简体中文](README.md) | English

A collection of extensions for WorkBuddy / CodeBuddy (also compatible with AI agents following the SKILLS specification), currently featuring **1 tool and 3 skills**.

All skill source code is maintained in this Git repository and mounted into your local skills directory via NTFS directory links. This keeps development/editing and client loading pointed at the exact same files, with native support for diffing, committing, and version history.

## Quick Start

### 1. Link skills locally

Mount the skills from this repository into your local skills directory (defaults to `~/.workbuddy/skills`):

```bash
# Dry run first: only prints the planned changes without modifying any files
python link-skill-repository/scripts/link_skills.py --dry-run

# Link all skills once verified
python link-skill-repository/scripts/link_skills.py
```

### 2. Enable commit message checks

Run the installation script once from the repository root (takes effect by setting `core.hooksPath`):

```bash
# Apply to the current repository only
./git-commitlint/install.sh

# Apply globally to all repositories for the current user
./git-commitlint/install.sh --global
```

### 3. Verify the installation

```bash
# Check the commitlint hook mounting status
./git-commitlint/bin/commitlint status

# Validate a commit message without committing
echo 'feat(link-skill-repository): support custom target dir' | ./git-commitlint/bin/commitlint check -

# Dry run the skill link status to confirm local links match the repository
python link-skill-repository/scripts/link_skills.py --dry-run
```

## Extensions

| Type | Name | Platform | Documentation |
| --- | --- | --- | --- |
| Tool | Git Commit Lint | Cross-platform (POSIX sh) | [README](git-commitlint/README.md) |
| Skill | Link Skill Repository | Windows (NTFS); falls back to symbolic links on other platforms | [SKILL.md](link-skill-repository/SKILL.md) |
| Skill | AI Model Usage | Cross-platform (requires Edge/Chrome; sign-in requires a desktop session) | [SKILL.md](ai-model-usage/SKILL.md) |
| Skill | Business & Finance Brief | Cross-platform | [SKILL.md](business-finance-brief/SKILL.md) |

## Directory Structure

```text
.
├── .commitlintrc                # Commit message lint rules for this repository
├── .gitignore                   # Git ignore rules
├── LICENSE                      # MIT license
├── README.md                    # Project overview (Simplified Chinese)
├── README_EN.md                 # Project overview (English, this file)
├── ai-model-usage/              # AI model usage and balance query skill
├── business-finance-brief/      # Business and finance brief generation skill
├── git-commitlint/              # Commit message lint tool (POSIX sh)
└── link-skill-repository/       # Local skill directory link synchronization skill
```

## License

[MIT](LICENSE) License.
