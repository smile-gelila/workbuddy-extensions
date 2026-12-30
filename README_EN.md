# WorkBuddy Extensions

[简体中文](README.md) | English

A collection of extensions for WorkBuddy / CodeBuddy (also compatible with AI agents following the SKILLS specification), currently featuring **3 skills**.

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

### 2. Verify link status

```bash
# Dry run the skill link status to confirm local links match the repository
python link-skill-repository/scripts/link_skills.py --dry-run
```

## Extensions

| Type | Name | Platform | Documentation |
| --- | --- | --- | --- |
| Skill | Link Skill Repository | Windows (NTFS); falls back to symbolic links on other platforms | [SKILL.md](link-skill-repository/SKILL.md) |
| Skill | AI Model Usage | Cross-platform (requires Edge/Chrome; sign-in requires a desktop session) | [SKILL.md](ai-model-usage/SKILL.md) |
| Skill | Business & Finance Brief | Cross-platform | [SKILL.md](business-finance-brief/SKILL.md) |

## Directory Structure

```text
.
├── .gitignore                   # Git ignore rules
├── README.md                    # Project overview (Simplified Chinese)
├── README_EN.md                 # Project overview (English, this file)
├── ai-model-usage/              # AI model usage and balance query skill
├── business-finance-brief/      # Business and finance brief generation skill
└── link-skill-repository/       # Local skill directory link synchronization skill
```
