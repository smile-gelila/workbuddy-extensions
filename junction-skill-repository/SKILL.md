---
name: junction-skill-repository
version: 1.3.1
display_name: 联接技能仓库
display_name_en: Junction Skill Repository
description: "把 OneDrive 数据目录下 workbuddy-extensions 仓库里的 WorkBuddy 技能文件夹，用 NTFS 目录联接（Junction）挂载到 ~/.workbuddy/skills，让本地技能目录与 git 仓库保持同一份内容。支持在指令里指定目标技能：单个、多个、逗号分隔或通配符，只挂这几项；不指定时全量同步。仓库定位规则固定：仓库父文件夹只查 %USERPROFILE%\\OneDrive 与 D:\\OneDrive 两处，其下名为 workbuddy-extensions 且直接包含 .git 子文件夹的目录才算仓库，两处都找不到即中断并提示找不到仓库文件夹。只识别含 SKILL.md 的顶层目录（工具包、CI 脚本不算技能），已存在的同名实体目录先比对内容再备份替换，内容有本地改动时默认拒绝覆盖，支持预演、失效链接清理与逐项校验。当用户要求「把技能 Junction/软链/链接到仓库」「skills 目录指向仓库」「仓库技能接入本地」「新技能建好后挂上去生效」「只联接某几个技能 / 指定技能挂载 / 单独挂一个技能」，或需要核对本地技能与仓库是否一致时使用。"
description_en: "Junction WorkBuddy skill folders from the workbuddy-extensions repo inside the user's OneDrive folder into ~/.workbuddy/skills so the local skills directory and the git repo share one source of truth. Accepts an explicit target list — one skill, several, comma-separated or glob patterns — to link only those; without it the whole repo syncs. Fixed repo resolution: only two parent folders are scanned — %USERPROFILE%\\OneDrive and D:\\OneDrive; the workbuddy-extensions folder that directly contains a .git subfolder is the repo, and when neither location qualifies it aborts with a 'repository folder not found' error. Treats only top-level folders containing SKILL.md as skills (toolkits and CI scripts are ignored), diffs files by real content and backs up existing real folders before replacing them, refuses to overwrite local modifications unless --force, and supports dry-run, dangling-link pruning and per-item verification."
examples_zh:
  - "把仓库里的技能全部 Junction 到本地 skills 目录，先预演一遍看看会改什么"
  - "只联接 business-finance-brief 和 taleb-mind-map 这两个技能"
  - "把 sync- 开头的技能挂上去，顺便清理失效链接"
examples_en:
  - "Junction every skill in the repo into the local skills directory, dry-run first"
  - "Link only business-finance-brief and taleb-mind-map"
  - "Link skills starting with sync- and prune dangling links"
agent_created: true
---

# 联接技能仓库

> **路径约定**：下文所有命令里的 `$SKILL_DIR` 指 **本 skill 所在目录**，即包含本 `SKILL.md` 的
> `junction-skill-repository` 文件夹。所有命令均为 **PowerShell（Windows）**；执行前先设置：
>
> ```powershell
> $SKILL_DIR = "C:\Users\<用户>\.workbuddy\skills\junction-skill-repository"  # 改成实际路径
> ```
>
> 若习惯 Git Bash，把每条 `python "$SKILL_DIR\..."` 改写成 `python "$SKILL_DIR/scripts/..."` 即可，语义不变。

## 用途

解决「技能改在哪、版本怎么管」的问题。默认情况下 `~/.workbuddy/skills` 里是一份独立副本，和源码仓库各存一份，
改一处另一处就落后。本技能用 **NTFS 目录联接（Junction）** 把 skills 下的每个技能目录指向仓库里的同名目录：

- 只有一份文件：改动直接落在仓库，可 diff、可 commit、可回溯。
- 链接对上层透明：WorkBuddy 扫描 skills 目录时照常读到 `SKILL.md`，无需任何配置。
- `mklink /J` 不需要管理员权限，也允许跨盘（C: → D: 是常态）。

## 指令选项

调用时按用户说法落到下面的一种；指定了目标技能就**只处理这几项**，不会顺带全量同步。

| 选项 | 用户怎么说 | 命令 |
|---|---|---|
| 全量同步（默认） | 「技能全部挂上去」「重跑一遍对齐」 | 不带参数 |
| **指定目标技能** | 「只联接 X」「把 A、B 挂上」「X 开头的技能」「单独挂一下这个技能」 | `--only X Y`、`--only "sync-*"` |
| 预演 | 「先看看会改什么」「别动文件，给个计划」 | `--dry-run` |
| 强制覆盖 | 「本地那份不要了」「确认丢弃本地改动」 | `--force` |
| 清理失效链接 | 「清掉失效链接」「仓库删了的技能本地还留着」 | `--prune` |

**指定目标技能的解析规则**（全部大小写不敏感）：

1. 技能名就是目录名，照抄即可；多个技能用空格或逗号分隔都认（`--only a b` 与 `--only "a,b"` 等价）。
2. 支持通配 `*` 和 `?`，如 `--only "sync-*"` 按名称前缀匹配技能。
3. 一个都没命中 → **报错退出 2，不做任何改动**，并列出仓库里可选的技能名；只命中一部分 → 处理命中的，未命中的单独告警，不会静默扩大范围。
4. 名字写错时会提示最接近的候选，避免把大小写或连字符记偏差。
5. 推荐组合：先 `--only A B --dry-run` 看清清单，确认后再去掉 `--dry-run`。
6. `--only` 同时作用于 `--prune`：清理时只考虑这些名字对应的链接。

## 何时使用

- 用户要求把技能文件夹 Junction / 软链 / 链接到仓库，或把 `skills` 目录指向 OneDrive 里的 `workbuddy-extensions` 仓库。
- 在仓库里新建或拉取了技能，需要挂到本地让 WorkBuddy 识别（只有一个新技能时用 `--only` 只挂它）。
- 怀疑本地技能与仓库不一致，需要核对链接指向、清理失效链接。
- 仓库换了盘符或路径（如仓库从 D 盘工作目录搬进 OneDrive），需要批量改指向。

不适用：只想复制技能、需要离线分发（应打包 zip）；处理非技能目录（工具包、CI 配置、文档站不参与链接）。

## 前提

- 仓库位于 `%USERPROFILE%\OneDrive\workbuddy-extensions` 或 `D:\OneDrive\workbuddy-extensions`，且该目录下**直接**有 `.git` **子文件夹**（worktree 的 `.git` 文件不算）。
- 仓库根目录下**每个技能一个文件夹**，技能文件夹内**直接**放 `SKILL.md`。
- 技能目录与技能名同名；`SKILL.md` 的 frontmatter `name` 建议与目录名一致（不一致时脚本会告警但继续）。
- 仅 NTFS 卷支持 Junction。网络盘、FAT32/exFAT、部分虚拟磁盘不支持，会创建失败。
- 非 Windows 平台自动退化为符号链接。

## 工作流

### 1. 定位仓库

按固定规则两步走，不做模糊猜测：

**第一步：确定候选父文件夹（只有两处）**

1. `%USERPROFILE%\OneDrive`，即 `C:\Users\<用户>\OneDrive`
2. `D:\OneDrive`

**第二步：在父文件夹下判定仓库**

`<父文件夹>\workbuddy-extensions` 同时满足两条才算仓库根目录：

- 名称就是 `workbuddy-extensions`（不认改名、不认 `workbuddy-extensions-old` 之类变体）；
- 该目录下**直接**有 `.git` **子文件夹**。

两处都找不到 → **直接中断执行**，提示「未找到仓库文件夹」，不做任何链接改动，
并逐条列出已检查的路径与失败原因（父文件夹不存在 / `workbuddy-extensions` 不存在 / `.git` 是文件不是子文件夹 / 缺少 `.git` 子文件夹）。

- 不再扫家目录、不匹配 `OneDrive - 组织名`、不看 `OneDriveTemp` 一类缓存目录：只认上面两条固定路径。
- `.git` 必须是**子文件夹**；git worktree 的 `.git` 是文件，自动定位不会认，需 `--repo` 显式指定。
- `--repo` 与环境变量（`WORKBUDDY_SKILLS_REPO` / `WORKBUDDY_EXTENSIONS_REPO`）优先于自动定位，
  脚本顺序为「显式参数 → 环境变量 → 固定两处父文件夹」，取第一个命中的值。

不确定规则命中了哪里时，先确认再执行：

```powershell
# 两处父文件夹是否存在（True / False）
Test-Path "$env:USERPROFILE\OneDrive", "D:\OneDrive"
# 父文件夹下的仓库是否满足「名称 + .git 子文件夹」
Test-Path "$env:USERPROFILE\OneDrive\workbuddy-extensions\.git", "D:\OneDrive\workbuddy-extensions\.git"
```

### 2. 识别技能

只把**顶层**且**直接包含 `SKILL.md`**（大小写不敏感）的目录视为技能。
`git-commitlint` 这类工具包虽然也是目录，但没有 `SKILL.md`，会被统计为「忽略的非技能目录」，不参与链接。

### 2.1 指定目标技能（可选）

用户只点名了某几个技能时，用 `--only` 把处理范围收窄，别顺手全量：

```powershell
# 只挂这两个
python "$SKILL_DIR\scripts\link_skills.py" --only business-finance-brief taleb-mind-map

# 逗号写法等价；先预演确认
python "$SKILL_DIR\scripts\link_skills.py" --only "business-finance-brief,taleb-mind-map" --dry-run

# 通配：按名称前缀匹配（当前命中 sync-model-config）
python "$SKILL_DIR\scripts\link_skills.py" --only "sync-*"
```

执行前会打印一行「指定目标技能 N 个：…」，先核对这行再看下面的 NEW / OK / MOVE / REPL 明细。
名字全没命中时脚本直接退出 2，skills 目录不会有任何变化。

### 3. 预演

先跑 `--dry-run` 看计划。输出会明确列出每个技能将走哪条分支：新建、改指向、替换实体目录、跳过、或阻止。

```powershell
python "$SKILL_DIR\scripts\link_skills.py" --dry-run
```

### 4. 执行

```powershell
python "$SKILL_DIR\scripts\link_skills.py"
```

脚本对四种情况分别处理：

| 现状 | 动作 |
|---|---|
| 目录不存在 | 直接创建 Junction |
| 已是链接且指向正确 | 跳过（幂等） |
| 是链接但指向别处 | 删除链接、重建（不改动任何文件内容） |
| 是实体目录 | 与仓库逐文件比对 → 备份 → 删除 → 建 Junction |

**实体目录的安全闸门**：比对发现「内容不同」或「仅本地有」的文件时，脚本列出前 5 个差异文件并**拒绝覆盖**，
退出码 3。确认这些本地改动可以丢弃后，才加 `--force` 重跑。备份默认落在
`~/.workbuddy/.skills-backup-<时间戳>/`，是移走而非销毁，可随时取回。

### 5. 校验

执行结束会自动复检：每项必须是重解析点、指向正确、且能透过链接读到 `SKILL.md`，逐行打印 PASS/FAIL。
有 FAIL 时退出码为 1。指定了 `--only` 时只校验这几项。

核对本地与仓库是否漂移，任意时刻可重跑（不改动已正确的项）：

```powershell
python "$SKILL_DIR\scripts\link_skills.py" --dry-run
```

### 6. 清理失效链接

仓库里删掉某个技能后，本地会留下指向不存在目标的悬空链接。加 `--prune` 移除：

```powershell
python "$SKILL_DIR\scripts\link_skills.py" --prune

# 只清指定技能的失效链接
python "$SKILL_DIR\scripts\link_skills.py" --prune --only some-skill
```

清理范围仅限**指向本仓库**的悬空链接；指向其他位置的链接一律不动。

## 常用命令

```powershell
# 预演（只读，推荐先跑）
python "$SKILL_DIR\scripts\link_skills.py" --dry-run

# 按 OneDrive 规则自动定位仓库
python "$SKILL_DIR\scripts\link_skills.py"

# 指定仓库与技能目录
python "$SKILL_DIR\scripts\link_skills.py" --repo "D:\OneDrive\workbuddy-extensions" --skills-dir "$env:USERPROFILE\.workbuddy\skills"

# 指定目标技能：只处理某几个
python "$SKILL_DIR\scripts\link_skills.py" --only business-finance-brief taleb-mind-map

# 指定目标技能：通配 + 先预演
python "$SKILL_DIR\scripts\link_skills.py" --only "sync-*" --dry-run

# 确认本地改动可丢弃后强制覆盖
python "$SKILL_DIR\scripts\link_skills.py" --force --only business-finance-brief

# 清理失效链接
python "$SKILL_DIR\scripts\link_skills.py" --prune
```

## 参数

| 参数 | 说明 |
|---|---|
| `--repo PATH` | 仓库根目录；缺省只查 `%USERPROFILE%\OneDrive` 与 `D:\OneDrive`，取其下名为 `workbuddy-extensions` 且含 `.git` 子文件夹的目录 |
| `--skills-dir PATH` | 本地技能目录，默认 `~/.workbuddy/skills` |
| `--backup-dir PATH` | 实体目录备份位置，默认 `~/.workbuddy/.skills-backup-<时间戳>` |
| `--only NAME...` / `-o` | 指定目标技能，只处理这些；支持多个、逗号分隔、`*` `?` 通配，大小写不敏感；一个都没命中则退出 2 |
| `--dry-run` | 只打印计划，不修改文件 |
| `--force` | 实体目录与仓库不一致时仍覆盖（默认拒绝） |
| `--no-backup` | 不备份直接删除实体目录（不推荐） |
| `--prune` | 移除指向本仓库但目标已消失的链接（配 `--only` 时只清这些名字） |
| `--version` | 打印版本号（`1.3.1`）并退出，不改动任何文件 |

退出码：`0` 全部成功；`1` 有失败项；`2` 仓库或技能目录不合法、`--only` 未命中任何技能；`3` 有技能因内容不一致被阻止（仅执行模式；`--dry-run` 只报告计划，不会因被阻止返回 3）。

## 安全规则

- **不要用 `rm -rf` 处理 skills 目录**：Junction 被递归删除时，部分工具会穿透链接删掉仓库里的真实文件。
  删链接用 `rmdir <link>`（对 Junction 有效且不进入目标），或直接让脚本 `--prune` 处理。
- 在资源管理器里删除 Junction 是安全的（只删链接），但**进入**链接目录后删除会删到仓库内容。
- 用 `--only` 缩小范围时先 `--dry-run` 核对那行「指定目标技能 N 个」，别把通配写得过宽。
- 备份目录确认无误后再清理，不要在建链接后立刻删除。
- 仓库路径变更后不要手工搬链接，重跑脚本即可得到 `MOVE` 结果。

## 故障排查

| 现象 | 原因与处理 |
|---|---|
| 提示「未找到仓库文件夹」并列出「父文件夹不存在」 | 只查 `%USERPROFILE%\OneDrive` 与 `D:\OneDrive`，两处都没有该父文件夹：OneDrive 未登录同步，或数据目录不在固定位置。完成登录同步后重跑，或 `--repo` 直接指向仓库 |
| 提示「未找到仓库文件夹」，注明 `workbuddy-extensions（不存在）` | 父文件夹在，但仓库没克隆在里面或改过名。把仓库放到 `<父文件夹>/workbuddy-extensions/`，或 `--repo` 指定 |
| 提示「未找到仓库文件夹」，注明「缺少 .git 子文件夹」 | 目录名对了但里面不是仓库根：`git clone` 到了下一层，或缺一份完整克隆。确认 `workbuddy-extensions` 下**直接**有 `.git` 子文件夹 |
| 提示「未找到仓库文件夹」，注明「.git 是文件不是子文件夹」 | 该目录是 git worktree（`.git` 为文件）。自动定位不认这种形态，用 `--repo` 显式指定，或换一份普通克隆 |
| `--only` 报「没能匹配到任何技能」并退出 2 | 名字拼错、大小写或连字符不一致，或仓库里确实没有。照提示的候选名改写；通配记得加引号，别让 shell 提前展开 |
| 只挂了一部分，另一些提示未命中 | 多条名字里有个别写错。命中的已处理，把未命中的名字改正后补跑一次即可 |
| 创建失败，提示「拒绝访问」 | 脚本恒用 `mklink /J`（Junction 不需要管理员特权），「客户端没有所需的特权」只适用于符号链接、对本脚本不适用；该错误通常是 `~/.workbuddy\skills` 无写权限，或目标被编辑器/杀软/OneDrive 占用。检查目录权限并关闭占用后重跑 |
| 创建失败，提示不是 NTFS | 目标盘为网络盘或 FAT32/exFAT，Junction 不支持，换本地 NTFS 盘 |
| 链接建好了但技能不生效 | 重启会话或等待技能扫描刷新；确认链接下 `SKILL.md` 可读、frontmatter `name` 与目录名一致 |
| 报「与仓库不一致」并退出 3 | 本地有未同步改动。先看列出的差异文件，需要保留就回填到仓库，再 `--force` 重跑 |
| 链接指向旧盘符 | 仓库搬过位置。重跑脚本自动 `MOVE`；若旧目标已消失，加 `--prune` |
| 技能能链接但读不到 `SKILL.md` | OneDrive「按需下载」把文件留成云端占位。对仓库目录执行「始终保留在此设备上」，等同步完成再重跑 |
| git 操作偶发失败或 `.git` 冲突 | OneDrive 同步与 git 写入抢同一批文件。执行 git 前先暂停同步，结束后恢复 |
| 删除时提示文件被占用 | 关闭正在索引或编辑该目录的编辑器、杀软扫描、OneDrive 同步，再重试 |

## 已知边界

- 脚本只处理仓库**顶层**技能目录；嵌套多层的技能集合需先在仓库里展平。
- 自动定位只认两处固定父文件夹与一种仓库形态：`OneDrive - 组织名`、`OneDriveTemp`、改名后的仓库目录、git worktree（`.git` 为文件）都不会被识别，只能靠 `--repo` 显式指定。
- `--only` 只影响本次处理与校验范围，不会顺带清理范围外的悬空链接（要清理就明确加 `--prune`）。
- 链接是单向的：仓库删除文件会立刻反映到 skills，无版本回退能力，依赖 git 保证可恢复。
- 备份是移动而非压缩，占用空间与技能总体积相同。
- 仓库放在 OneDrive 内：云端占位文件会让读取/git 状态判断失真，建议把该目录设为「始终保留在此设备上」，并避免在同步进行中做 git 提交。
