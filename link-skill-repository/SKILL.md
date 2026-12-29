---
name: link-skill-repository
version: 1.4.1
display_name: 链接技能仓库
display_name_en: Link Skill Repository
description: "通过 NTFS 目录链接（mklink /J）将 workbuddy-extensions 仓库中的技能挂载到本地 skills 目录（默认 ~/.workbuddy/skills），使本地技能目录与 git 仓库共享同一文件源。支持全量同步或按名称/通配符指定技能（--only）、只读预演（--dry-run）、带备份的强制覆盖（--force），依据 SKILL.md frontmatter 的 link_disabled 配置启用或移除单技能链接，并自动清理指向本仓库的失效链接。当用户要求把技能 Link/软链/链接到仓库、将 skills 目录指向仓库、挂载新技能或指定技能、仓库迁移后更新链接指向、禁用某技能 link、核对本地与仓库一致性或清理失效链接时使用。"
description_en: "Links WorkBuddy skills from the workbuddy-extensions repository into the local skills directory (default ~/.workbuddy/skills) via NTFS directory junctions (mklink /J), keeping local skills and the git repo on a single file source. Supports full sync or targeting specific skills by name or glob (--only), read-only previews (--dry-run), forced replacement with backup (--force), per-skill opt-out via link_disabled in SKILL.md frontmatter, and automatic pruning of dangling links pointing into the repo. Use when the user asks to link or symlink skills to the repository, point the skills directory at a repo, mount new or specific skills, update links after moving a repo, disable a skill's link, verify local links against the repo, or clean up broken links."
examples_zh:
  - "把仓库里的技能全部链接到本地 skills 目录，先预演一下会改哪些"
  - "只把 business-finance-brief 和 link-skill-repository 挂载上去"
  - "把 ai- 开头的技能链接到本地，顺便清理掉失效链接"
  - "仓库换到 D 盘了，帮我把本地技能链接全部改到新仓库"
  - "给这个技能加上 link_disabled: true，重新同步把本地链接移除"
examples_en:
  - "Link all skills from the repo into the local skills folder, dry-run first so I can review the plan"
  - "Mount only business-finance-brief and link-skill-repository"
  - "Link skills starting with ai- and clean up any dangling links"
  - "The repo moved to the D: drive; repoint all my local skill links to the new location"
  - "Set link_disabled: true on this skill and re-sync to remove its local link"
agent_created: true
---

# 链接技能仓库

> **路径约定**：`$SKILL_DIR` 为本技能所在目录（包含本 `SKILL.md` 的 `link-skill-repository` 文件夹）。以下示例为 PowerShell（Windows），先执行：
>
> ```powershell
> $SKILL_DIR = "$env:USERPROFILE\.workbuddy\skills\link-skill-repository"
> ```
>
> Git Bash 中将路径分隔符 `\` 改为 `/` 即可。

## 概述

将 `~/.workbuddy/skills` 下的技能目录替换为指向仓库同名目录的 NTFS 链接（`mklink /J`，无需管理员权限、支持跨盘），使改动直接落在 git 仓库中，避免本地副本与仓库分叉。WorkBuddy 可透明读取链接下的 `SKILL.md`。非 Windows 平台自动改用符号链接。

- **适用**：批量或按名单挂载仓库技能、仓库路径变更后批量改指向、核对链接一致性、按配置豁免或恢复单个技能、清理失效链接。
- **不适用**：仅需复制或离线分发技能（应打包 zip）、处理不含 `SKILL.md` 的非技能目录。
- **环境要求**：仓库与本地 `skills` 目录均位于本地 NTFS 卷（网络盘、FAT32/exFAT 不支持）；仓库放在 OneDrive 时建议设为「始终保留在此设备上」，避免云端占位文件导致读取或 git 状态异常。

## 核心规则

### 1. 仓库定位

优先级：`--repo` → 环境变量（`WORKBUDDY_SKILLS_REPO` / `WORKBUDDY_EXTENSIONS_REPO`）→ 固定路径自动查找。

- **自动查找**：仅检查 `%USERPROFILE%\OneDrive` 与 `D:\OneDrive` 两个父目录，要求其下目录名严格为 `workbuddy-extensions` 且直接包含 `.git` **子文件夹**，取首个命中项。不匹配 `OneDrive - 组织名`、`OneDriveTemp`、改名目录或 worktree（`.git` 为文件）。两处均不命中时立即中止（退出码 2），输出「未找到仓库文件夹」并逐条列出已检查路径及原因，不改动任何文件。
- **环境变量**：指向目录同样要求目录名为 `workbuddy-extensions` 且含 `.git` 子文件夹，否则打印警告并忽略该项。
- **`--repo` 显式指定**：路径不存在或不是目录时退出码 2；仅缺少 `.git` 子文件夹时打印警告但继续使用（便于 worktree）。

### 2. 技能识别与 `link_disabled` 开关

仅将仓库**顶层**且直接包含 `SKILL.md`（大小写不敏感）的目录识别为技能；其余目录统计为「忽略的非技能目录」。frontmatter 的 `name` 建议与目录名一致，不一致时告警但仍按目录名链接。

在技能 `SKILL.md` frontmatter 顶层设置 `link_disabled: true` 可禁用该技能的链接（不写或为 `false` 即启用）：

- 仅识别布尔值 `true` / `false`（大小写不敏感，可带引号或行内 `#` 注释）；值无法识别时输出 WARN 并按未禁用处理。
- 禁用后不创建链接；若本地存在指向**本仓库**的链接则移除（`DROP`，只删链接不动仓库文件）；本地为实体目录或链接指向仓库外时不改动（`OFF` / `SKIP`）。
- 禁用不会自动在本地保留副本：链接移除后如需本地可用，请将值改回 `false` 重新同步，或自行保留实体目录。

### 3. 失效链接自动清理

每次运行（含 `--dry-run`）自动扫描本地 `skills` 目录：对**指向当前本仓库**且目标已不存在的链接执行清理（`PRUNE`），仅删除链接本身；指向其它位置（含旧仓库路径）的链接一律不动。`--prune` 仅为兼容保留；`--dry-run` 只报告计划，不删除文件。

## 标准流程

### 1. 预演（推荐先执行）

`--dry-run` 只读不写，输出每个技能的处理分支、失效链接清理与禁用计划。预演汇总数字为**计划数量**，被阻止项不会导致退出码 3。

```powershell
# 全量预演
python "$SKILL_DIR\scripts\link_skills.py" --dry-run

# 指定目标技能预演（支持空格/逗号分隔、通配符）
python "$SKILL_DIR\scripts\link_skills.py" --only business-finance-brief taleb-mind-map --dry-run
python "$SKILL_DIR\scripts\link_skills.py" --only "sync-*" --dry-run
```

使用 `--only` 时，先核对输出首部的「指定目标技能 N 个：…」确认范围无误。

### 2. 执行同步

去掉 `--dry-run` 即可执行；去掉 `--only` 即全量同步。常用变体：

```powershell
# 全量同步（自动定位仓库，自动清理失效链接）
python "$SKILL_DIR\scripts\link_skills.py"

# 指定仓库与本地技能目录
python "$SKILL_DIR\scripts\link_skills.py" --repo "D:\OneDrive\workbuddy-extensions" --skills-dir "$env:USERPROFILE\.workbuddy\skills"

# 确认本地未同步改动可丢弃后强制覆盖指定技能
python "$SKILL_DIR\scripts\link_skills.py" --force --only business-finance-brief
```

脚本按本地现状与技能开关分别处理：

| 本地现状与开关 | 动作 | 标签 |
|---|---|---|
| 已启用，本地不存在 | 创建链接 | `NEW` |
| 已启用，已是链接且指向正确 | 跳过（幂等） | `OK` |
| 已启用，是链接但指向别处（含仓库外手工链接） | 删除旧链接并重建指向仓库（不动原目标内容，失败自动回滚原链接） | `MOVE` |
| 已启用，实体目录且与仓库内容一致 | 移入备份后创建链接 | `REPL` |
| 已启用，实体目录但内容不一致 | 列出差异并拒绝覆盖；`--force` 时备份后替换 | `WARN` / `HELD` |
| `link_disabled: true`，本地无链接 / 实体目录 / 仓库外链接 / 无法读取的链接 | 不创建或保留现状，不改动 | `OFF` / `SKIP` |
| `link_disabled: true`，本地为指向本仓库的链接 | 移除链接（仓库内容不变） | `DROP` |
| 指向当前仓库的悬空链接（受 `--only` 范围约束） | 移除失效链接（仅删链接） | `PRUNE` |

**实体目录安全闸门**：与仓库逐文件按真实内容比对（不依赖 mtime）。存在内容不同或仅本地有的文件时，列出前 5 个差异文件并拒绝覆盖，执行模式退出码为 3。默认备份位置为 `~/.workbuddy/.skills-backup-<时间戳>/`（可通过 `--backup-dir` 指定；重名时自动追加 `-1`、`-2` 后缀，不覆盖旧备份），采用移动而非复制，确认无误后可自行删除。`--no-backup` 会跳过备份直接删除，不建议使用。

### 3. 自动校验

执行结束后自动复检并逐项输出 PASS / FAIL（`--only` 时仅校验命中项）：

- 启用项：必须是重解析点、指向仓库目标正确，且能透过链接读到 `SKILL.md`；
- 禁用项：本地不得存在指向本仓库的链接（无链接、保留实体目录或仅保留仓库外链接均视为通过）。

任一 FAIL 退出码为 1。日常可用 `--dry-run` 随时核对本地与仓库是否发生漂移。

## 参数与退出码

| 参数 | 说明 |
|---|---|
| `--repo PATH` | 显式指定仓库根目录（规则见「核心规则 · 仓库定位」） |
| `--skills-dir PATH` | 本地技能目录，默认 `~/.workbuddy/skills` |
| `--backup-dir PATH` | 实体目录备份目录，默认 `~/.workbuddy/.skills-backup-<时间戳>`（即本地技能目录的同级目录） |
| `--only NAME...` / `-o` | 仅处理指定技能（规则见下），同时限定链接处理、校验与失效链接清理范围 |
| `--dry-run` | 只读预演，不创建目录、链接或备份，不修改任何文件 |
| `--force` | 实体目录与仓库内容不一致时仍覆盖（先移入备份） |
| `--no-backup` | 覆盖实体目录前不备份（不推荐） |
| `--prune` | 兼容参数；失效链接清理默认自动执行 |
| `--version` | 打印版本号（`1.4.1`）并退出 |

**`--only` 匹配规则**（大小写不敏感）：

- 技能名即目录名；支持空格或中/英文逗号分隔多个值，支持 `*`、`?` 通配符（如 `--only a b`、`--only "a,b"`、`--only "sync-*"`）。
- 全部未命中 → 退出码 2，不做任何改动，列出仓库可选技能；部分未命中 → 处理已命中项，对未命中项单独告警并提示最接近的候选名。
- 参数仅含逗号或空串等无有效名字的情况同样退出码 2，绝不退化为全量同步。

**退出码**：`0` 全部成功；`1` 存在失败项或校验 FAIL；`2` 仓库或技能目录路径不合法、仓库未发现技能、或 `--only` 无有效输入/未命中任何技能；`3` 存在因内容不一致被阻止的实体目录（仅执行模式）。

## 安全规范

- **禁止对 `skills` 目录使用 `rm -rf`**：递归删除可能穿透链接删掉仓库真实文件。手工删除链接请用 `rmdir <link>`（不进入目标）或交由脚本处理。资源管理器中直接删除链接安全，但**进入链接内部删除文件会删到仓库内容**。
- `--only` 通配、`--force` 覆盖或 `link_disabled: true` 移除链接前，先运行 `--dry-run` 核对命中清单及 `HELD` / `DROP` 项，避免通配过宽。
- 启用技能的本地链接若指向仓库外，同步会按 `MOVE` 改指向本仓库（只替换链接本身，不动原目标内容）；如需保留原指向，先配置 `link_disabled: true`。
- 仓库路径变更后不要手工搬移链接，直接重跑脚本由 `MOVE` 统一改指向。链接关系是单向实时映射，文件历史版本依赖 git 恢复。

## 故障排查

| 现象 | 原因与处理 |
|---|---|
| 报「未找到仓库文件夹」 | 两处固定父目录下无合规仓库（如未登录 OneDrive、目录改名、缺少 `.git` 子文件夹或属于 worktree）。按提示的已检查原因修正目录，或用 `--repo` 显式指定 |
| `--only` 报未命中并退出 2，或仅命中部分 | 名称拼写/连字符有误，或参数只有逗号/空串。参考输出的候选技能名修正后重跑；通配符加引号避免被 shell 提前展开 |
| 报「与仓库不一致」并退出 3 | 本地实体目录有未同步改动。先将需保留的改动回填仓库，或确认丢弃后加 `--force` 重跑 |
| 技能未挂载或本地原链接被移除 | 检查该技能 `SKILL.md` frontmatter 是否含 `link_disabled: true` 或无法识别的值；按需修正后重新同步 |
| 创建失败，提示「拒绝访问」 | `mklink /J` 不需要管理员特权；通常是 `skills` 目录无写权限，或文件被编辑器、杀软、OneDrive 占用。检查权限并关闭占用进程后重试 |
| 创建失败，提示非 NTFS 或跨卷异常 | 目标盘为网络盘或 FAT32/exFAT，改用本地 NTFS 卷 |
| 链接正常但技能未生效 / 读不到 `SKILL.md` | 重启会话或等待技能扫描刷新；确认 `SKILL.md` 可读、frontmatter `name` 与目录名一致；若因 OneDrive 按需下载为云端占位，设为「始终保留在此设备上」并等待同步完成 |
| 仓库搬迁后残留指向旧路径的失效链接 | 自动清理仅针对当前仓库路径；确认指向旧仓库的残留链接无用后，手工执行 `rmdir <链接路径>` |
| OneDrive 下 git 操作偶发失败或 `.git` 冲突 | OneDrive 同步与 git 写入争用文件；执行 git 操作前暂停同步，完成后恢复 |

## 已知边界

- 仅处理仓库顶层技能目录；嵌套多层存放的技能需先在仓库内展平。
- 悬空链接清理仅覆盖指向**当前本仓库路径**的链接；`--only` 也会限制清理范围，范围外悬空链接需用匹配模式覆盖或不带 `--only` 再跑一次。
- 备份为目录移动，占用空间与技能体积相同；链接本身不提供版本回退，依赖 git 管理历史。
