---
name: junction-skill-repository
version: 1.4.1
display_name: 联接技能仓库
display_name_en: Junction Skill Repository
description: "把 OneDrive 数据目录下 workbuddy-extensions 仓库里的 WorkBuddy 技能文件夹，用 NTFS 目录联接（Junction）挂载到 ~/.workbuddy/skills，让本地技能目录与 git 仓库保持同一份内容。支持在指令里指定目标技能：单个、多个、逗号分隔或通配符，只挂这几项；不指定时全量同步。仓库定位规则固定：仓库父文件夹只查 %USERPROFILE%\\OneDrive 与 D:\\OneDrive 两处，其下名为 workbuddy-extensions 且直接包含 .git 子文件夹的目录才算仓库，两处都找不到即中断并提示找不到仓库文件夹。只识别含 SKILL.md 的顶层目录（工具包、CI 脚本不算技能）；SKILL.md frontmatter 配置 junction_disabled: true 的技能禁用 junction，不创建链接并移除其已有的本地链接；本地 skills 目录里指向本仓库但目标已消失的失效链接会自动清理。已存在的同名实体目录先比对内容再备份替换，内容有本地改动时默认拒绝覆盖，支持预演、强制覆盖与逐项校验。当用户要求「把技能 Junction/软链/链接到仓库」「skills 目录指向仓库」「仓库技能接入本地」「新技能建好后挂上去生效」「只联接某几个技能 / 指定技能挂载 / 单独挂一个技能」，或需要禁用某技能的 junction、核对本地技能与仓库是否一致时使用。"
description_en: "Junction WorkBuddy skill folders from the workbuddy-extensions repo inside the user's OneDrive folder into ~/.workbuddy/skills so the local skills directory and the git repo share one source of truth. Accepts an explicit target list — one skill, several, comma-separated or glob patterns — to link only those; without it the whole repo syncs. Fixed repo resolution: only two parent folders are scanned — %USERPROFILE%\\OneDrive and D:\\OneDrive; the workbuddy-extensions folder that directly contains a .git subfolder is the repo, and when neither location qualifies it aborts with a 'repository folder not found' error. Treats only top-level folders containing SKILL.md as skills (toolkits and CI scripts are ignored). A skill whose SKILL.md frontmatter sets junction_disabled: true is excluded: no link is created and any existing local link to it is removed. Dangling links in the skills directory that point into this repo are cleaned up automatically. Existing real folders are diffed by real content and backed up before being replaced; local modifications are never overwritten unless --force is given; dry-run, forced overwrite and per-item verification are supported."
examples_zh:
  - "把仓库里的技能全部 Junction 到本地 skills 目录，先预演一遍看看会改什么"
  - "只联接 business-finance-brief 和 taleb-mind-map 这两个技能"
  - "把 sync- 开头的技能挂上去，顺便清理失效链接"
  - "这个技能的 SKILL.md 写了 junction_disabled: true，重新同步一下把它的链接去掉"
examples_en:
  - "Junction every skill in the repo into the local skills directory, dry-run first"
  - "Link only business-finance-brief and taleb-mind-map"
  - "Link skills starting with sync- and prune dangling links"
  - "This skill sets junction_disabled: true in SKILL.md — re-sync and remove its local link"
agent_created: true
---

# 联接技能仓库

> **路径约定**：下文命令里的 `$SKILL_DIR` 指本 skill 所在目录（即包含本 `SKILL.md` 的 `junction-skill-repository` 文件夹）。示例均为 **PowerShell（Windows）**，执行前先设置：
>
> ```powershell
> $SKILL_DIR = "$env:USERPROFILE\.workbuddy\skills\junction-skill-repository"
> ```
>
> Git Bash 下把 `python "$SKILL_DIR\scripts\..."` 写成 `python "$SKILL_DIR/scripts/..."` 即可，语义不变。

## 用途

解决「技能改在哪、版本怎么管」：默认 `~/.workbuddy/skills` 是独立副本，与源码仓库各存一份，改一处另一处就落后。本技能用 **NTFS 目录联接（Junction）** 把本地每个技能目录指向仓库里的同名目录：

- **单一真相源**：只有一份文件，改动直接落在仓库，可 diff、可 commit、可回溯。
- **对上层透明**：WorkBuddy 扫描 skills 目录照常读到 `SKILL.md`，无需额外配置。
- **无需管理员权限**：`mklink /J` 即可创建，且支持跨盘（C: → D: 是常态）。
- **按需豁免**：技能可在 `SKILL.md` frontmatter 写 `junction_disabled: true` 退出联接；已建的链接会被移除。
- **自动自愈**：指向本仓库但目标已消失的悬空链接，每次同步自动清理。

## 指令选项

按用户说法落到下表一种；指定了目标技能就**只处理这几项**，不会顺带全量同步。

| 选项 | 用户怎么说 | 命令 |
|---|---|---|
| 全量同步（默认） | 「技能全部挂上去」「重跑一遍对齐」 | 不带参数 |
| **指定目标技能** | 「只联接 X」「把 A、B 挂上」「X 开头的技能」「单独挂一下这个技能」 | `--only X Y`、`--only "sync-*"` |
| 预演 | 「先看看会改什么」「别动文件，给个计划」 | `--dry-run` |
| 强制覆盖 | 「本地那份不要了」「确认丢弃本地改动」 | `--force` |
| 禁用某技能的 junction | 「这个技能不要联接」「给它加上 `junction_disabled: true`」 | 在 `SKILL.md` frontmatter 写 `junction_disabled: true` 后重新同步，无需额外参数 |
| 清理失效链接 | 「清掉失效链接」「仓库删了的技能本地还留着」 | 默认自动执行；`--prune` 保留兼容 |

**指定目标技能（`--only`）的解析规则**（全部大小写不敏感）：

1. 技能名就是目录名，照抄即可；多个技能用空格或逗号分隔都认（`--only a b` 与 `--only "a,b"` 等价）。
2. 支持通配 `*` 和 `?`，如 `--only "sync-*"` 按名称前缀匹配。
3. 一个都没命中 → **报错退出 2，不做任何改动**，并列出仓库里可选的技能名；只命中一部分 → 处理命中的，未命中的单独告警，不会静默扩大范围。
4. `--only` 只包含逗号或空串、没有任何有效名字时同样报错退出 2，绝不退化成全量同步。
5. 名字写错时提示最接近的候选，避免把大小写或连字符记偏差。
6. 推荐先 `--only A B --dry-run` 看清清单，确认后再去掉 `--dry-run`。
7. `--only` 同时限定失效链接清理范围：只清理名字命中模式的条目。

## 何时使用

- 要求把技能文件夹 Junction / 软链 / 链接到仓库，或把 `skills` 目录指向 OneDrive 里的 `workbuddy-extensions` 仓库。
- 仓库里新建或拉取了技能，需要挂到本地让 WorkBuddy 识别（只有一个新技能时用 `--only` 只挂它）。
- 某个技能不想走 Junction（例如需要独立本地副本），在 `SKILL.md` frontmatter 加 `junction_disabled: true` 后重新同步。
- 怀疑本地技能与仓库不一致，需要核对指向、清理失效链接。
- 仓库换了盘符或路径（如从 D 盘工作目录搬进 OneDrive），需要批量改指向。

不适用：只想复制技能、需要离线分发（应打包 zip）；处理非技能目录（工具包、CI 配置、文档站不参与链接）。

## 前提

- 仓库位于 `%USERPROFILE%\OneDrive\workbuddy-extensions` 或 `D:\OneDrive\workbuddy-extensions`，且目录下**直接**有 `.git` **子文件夹**（worktree 的 `.git` 是文件，不算）。
- 仓库根目录下每个技能一个文件夹，技能文件夹内**直接**放 `SKILL.md`（大小写不敏感）。
- 技能目录与技能名同名；frontmatter 的 `name` 建议与目录名一致（不一致时告警但继续，仍按目录名链接）。
- 仅 NTFS 卷支持 Junction；网络盘、FAT32/exFAT、部分虚拟磁盘会创建失败。非 Windows 平台自动退化为符号链接。
- 单技能开关写在 `SKILL.md` frontmatter 顶层：`junction_disabled: true` 即禁用该技能的 junction；不写或 `false` 为启用。

## 工作流

### 1. 定位仓库

按固定规则两步走，不做模糊猜测：

**第一步：确定候选父文件夹（只有两处）**

1. `%USERPROFILE%\OneDrive`（即 `C:\Users\<用户>\OneDrive`）
2. `D:\OneDrive`

**第二步：在父文件夹下判定仓库**

`<父文件夹>\workbuddy-extensions` 同时满足两条才算仓库根目录：

- 名称就是 `workbuddy-extensions`（不认改名、不认 `workbuddy-extensions-old` 之类变体）；
- 该目录下**直接**有 `.git` **子文件夹**。

两处都找不到 → **直接中断执行**（退出码 2），提示「未找到仓库文件夹」，不做任何链接改动，并逐条列出已检查的路径与失败原因（父文件夹不存在 / `workbuddy-extensions` 不存在 / `.git` 是文件不是子文件夹 / 缺少 `.git` 子文件夹）。

- 不扫家目录、不匹配 `OneDrive - 组织名`、不看 `OneDriveTemp` 一类缓存目录：只认上面两条固定路径。
- `.git` 必须是**子文件夹**；git worktree 的 `.git` 是文件，自动定位不认，需 `--repo`（或环境变量）显式指定。
- 优先级：`--repo` → 环境变量（`WORKBUDDY_SKILLS_REPO` / `WORKBUDDY_EXTENSIONS_REPO`，指向的目录名必须就是 `workbuddy-extensions`，不认 `-old` 等变体，且直接有 `.git` 子文件夹）→ 固定两处父文件夹，取第一个命中的值。`--repo` 显式指定时目录不存在或不是目录 → 退出 2；缺少 `.git` 子文件夹仅告警、仍按指定路径使用（便于 worktree）。

不确定规则命中了哪里时，先确认再执行：

```powershell
# 两处父文件夹是否存在（True / False）
Test-Path "$env:USERPROFILE\OneDrive", "D:\OneDrive"
# 父文件夹下的仓库是否满足「名称 + .git 子文件夹」
Test-Path "$env:USERPROFILE\OneDrive\workbuddy-extensions\.git", "D:\OneDrive\workbuddy-extensions\.git"
```

### 2. 识别技能与启用条件

只把**顶层**且**直接包含 `SKILL.md`**（大小写不敏感）的目录视为技能。`git-commitlint`、`.codebuddy` 这类没有 `SKILL.md` 的目录会被统计为「忽略的非技能目录」，不参与链接。

一个技能**启用 junction** 需同时满足：

1. 它是仓库顶层含 `SKILL.md` 的技能目录；
2. 它的 `SKILL.md` frontmatter **没有**设置 `junction_disabled: true`。

#### 2.1 `junction_disabled: true`：禁用单个技能的 junction

在仓库中该技能的 `SKILL.md` 开头 frontmatter 顶层加一行：

```yaml
---
name: my-skill
junction_disabled: true
---
```

规则：

- 不写或写 `false` → 正常启用；只认顶层键、布尔值 `true`/`false`（大小写不敏感，可带引号或行内 `#` 注释）。值无法识别时打印 WARN，按**未禁用**处理。
- 禁用后**不创建**链接；如果本地 `skills` 目录下已有该技能、且它是指向**本仓库**的 Junction，则同步时**移除该链接**（只删链接本身，仓库里的技能文件原样保留），输出 `DROP`，计入汇总「禁用 N（移除链接 M）」。
- 本地是实体目录、或本地链接指向仓库外时一律不动（输出 `OFF` / `SKIP`）。
- 禁用不等于在本地另存一份：链接被移除后该技能不再出现在本地 `skills`。若仍需要它本地可读，把该行改回 `false` 重新同步，或自行在本地保留实体副本。
- 收尾校验对禁用项要求「本地没有指向本仓库的链接」，满足即 PASS。

#### 2.2 指定目标技能（可选）

用户只点名某几个技能时，用 `--only` 收窄范围，别顺手全量：

```powershell
# 只挂这两个
python "$SKILL_DIR\scripts\link_skills.py" --only business-finance-brief taleb-mind-map

# 逗号写法等价；先预演确认
python "$SKILL_DIR\scripts\link_skills.py" --only "business-finance-brief,taleb-mind-map" --dry-run

# 通配：按名称前缀匹配（当前命中 sync-model-config）
python "$SKILL_DIR\scripts\link_skills.py" --only "sync-*"
```

执行前会打印「指定目标技能 N 个：…」，先核对这一行再看下面的 NEW / OK / MOVE / REPL / OFF / DROP 明细。名字全没命中时脚本直接退出 2，`skills` 目录不会有任何变化。

### 3. 预演

先跑 `--dry-run` 看计划（只读，不修改任何文件）。输出会列出每个技能将走哪条分支、失效链接清理计划与禁用项。预演汇总里的数字都是**计划数量**（包括「阻止」与「移除链接」），退出码不会因「阻止」变为 3（只有执行模式才返回 3）。

```powershell
python "$SKILL_DIR\scripts\link_skills.py" --dry-run
```

### 4. 执行

```powershell
python "$SKILL_DIR\scripts\link_skills.py"
```

脚本按现状分别处理：

| 现状 | 动作 | 标签 |
|---|---|---|
| 目录不存在（且技能已启用） | 直接创建 Junction | `NEW` |
| 已是链接且指向正确 | 跳过（幂等） | `OK` |
| 启用技能，本地是链接但指向别处（含仓库外的手工链接） | 删除旧链接、重建为新目标（不动原目标内容；失败自动回滚到原链接） | `MOVE` |
| 是实体目录且内容与仓库一致 | 备份 → 移走 → 建 Junction | `REPL` |
| 是实体目录但内容不一致 | 列出差异并**拒绝覆盖**（`--force` 才替换） | `WARN` / `HELD` |
| frontmatter `junction_disabled: true`，本地无链接 | 不创建，跳过 | `OFF` |
| frontmatter `junction_disabled: true`，本地是实体目录 | 保留本地目录，不动 | `OFF` |
| frontmatter `junction_disabled: true`，本地是指向本仓库的链接 | 移除该链接（仓库内容不受影响） | `DROP` |
| frontmatter `junction_disabled: true`，本地链接指向仓库外 | 不改动，仅提示 | `OFF` / `SKIP` |

**实体目录的安全闸门**：与仓库逐文件比对（真实内容，不看 mtime）；发现「内容不同」或「仅本地有」的文件时，列出前 5 个差异文件并拒绝覆盖，执行模式下退出码 3。确认这些本地改动可丢弃后，才加 `--force` 重跑。备份默认落在 `~/.workbuddy/.skills-backup-<时间戳>/`，是移走而非销毁，可随时取回；备份位置已有同名目录时自动改用 `技能名-1`、`技能名-2` 等后缀，不覆盖旧备份、也不会嵌套移动。

### 5. 校验

执行结束自动复检并逐行打印 PASS/FAIL：

- 启用项：必须是重解析点、指向正确、且能透过链接读到 `SKILL.md`；
- 禁用项：本地必须不存在指向本仓库的链接（无链接或保留实体目录均通过）。

有 FAIL 时退出码为 1。指定 `--only` 时只校验这几项。任意时刻可重跑 `--dry-run` 核对本地与仓库是否漂移（不改动已正确的项）。

### 6. 失效链接自动清理

仓库里删掉某个技能后（或链接目标被手动删除后），本地可能留下目标不存在的悬空 Junction。**每次同步（含 `--dry-run`）都会自动扫描并清理**，无需额外参数：

```powershell
python "$SKILL_DIR\scripts\link_skills.py"            # 同步并自动清理
python "$SKILL_DIR\scripts\link_skills.py" --dry-run  # 只报告，不动文件
python "$SKILL_DIR\scripts\link_skills.py" --prune    # 兼容写法，效果相同
```

- 清理范围仅限**指向本仓库**的悬空链接（`PRUNE` 标签）；指向其它位置的链接一律不动。
- 只删除链接本身，不触碰任何文件内容。
- 同时带 `--only` 时，只清理名字命中这些模式的悬空链接。
- 清理数量计入汇总「清理失效链接 N」；没有可清理项时显示「（无）」。

## 常用命令

```powershell
# 预演（只读，推荐先跑）
python "$SKILL_DIR\scripts\link_skills.py" --dry-run

# 按 OneDrive 规则自动定位仓库并全量同步
python "$SKILL_DIR\scripts\link_skills.py"

# 指定仓库与技能目录
python "$SKILL_DIR\scripts\link_skills.py" --repo "D:\OneDrive\workbuddy-extensions" --skills-dir "$env:USERPROFILE\.workbuddy\skills"

# 指定目标技能：只处理某几个
python "$SKILL_DIR\scripts\link_skills.py" --only business-finance-brief taleb-mind-map

# 指定目标技能：通配 + 先预演
python "$SKILL_DIR\scripts\link_skills.py" --only "sync-*" --dry-run

# 确认本地改动可丢弃后强制覆盖
python "$SKILL_DIR\scripts\link_skills.py" --force --only business-finance-brief

# 兼容写法：显式清理失效链接（默认已自动清理）
python "$SKILL_DIR\scripts\link_skills.py" --prune --dry-run
```

## 参数

| 参数 | 说明 |
|---|---|
| `--repo PATH` | 仓库根目录；缺省只查 `%USERPROFILE%\OneDrive` 与 `D:\OneDrive`，取其下名称就是 `workbuddy-extensions` 且含 `.git` 子文件夹的目录；显式指定时不存在 / 不是目录退出 2，缺 `.git` 仅告警仍使用 |
| `--skills-dir PATH` | 本地技能目录，默认 `~/.workbuddy/skills` |
| `--backup-dir PATH` | 实体目录备份位置，默认 `~/.workbuddy/.skills-backup-<时间戳>`；同名备份已存在时自动加 `-1`、`-2` 后缀 |
| `--only NAME...` / `-o` | 指定目标技能，只处理这些；支持多个、逗号分隔、`*` `?` 通配，大小写不敏感；没命中任何技能或只给了空串 / 逗号则退出 2，不做任何改动；同时限定失效链接清理范围 |
| `--dry-run` | 只打印计划，不修改文件 |
| `--force` | 实体目录与仓库不一致时仍覆盖（默认拒绝） |
| `--no-backup` | 不备份直接删除实体目录（不推荐） |
| `--prune` | 显式清理指向本仓库但目标已消失的失效链接；现为默认自动行为，参数保留兼容 |
| `--version` | 打印版本号（`1.4.1`）并退出，不改动任何文件 |

**退出码**：`0` 全部成功；`1` 有失败项；`2` 仓库或技能目录不合法、`--only` 未命中任何技能；`3` 有技能因内容不一致被阻止（仅执行模式；`--dry-run` 只报告计划，不会因阻止返回 3）。

## 安全规则

- **不要用 `rm -rf` 处理 skills 目录**：Junction 被递归删除时，部分工具会穿透链接删掉仓库里的真实文件。删链接用 `rmdir <link>`（对 Junction 有效且不进入目标），或交给脚本自动清理。
- 在资源管理器里删除 Junction 是安全的（只删链接），但**进入**链接目录后删除会删到仓库内容。
- 用 `--only` 缩小范围时先 `--dry-run` 核对「指定目标技能 N 个」，别把通配写得过宽。
- 备份目录确认无误后再清理，不要建完链接立刻删除。
- 仓库路径变更后不要手工搬链接，重跑脚本即可得到 `MOVE` 结果。
- 失效链接清理、禁用移除只删链接本身，且仅限指向本仓库的条目；仓库之外的链接不动。
- 启用技能在本地若已有指向别处的手工链接，同步会按 `MOVE` 改指向本仓库（只替换链接本身，不动原目标内容）；不想被改指向就先加 `junction_disabled: true` 或确认后再跑。
- `junction_disabled: true` 会移除该技能已有的本地链接，执行前先 `--dry-run` 确认 `DROP` 清单。

## 故障排查

| 现象 | 原因与处理 |
|---|---|
| 提示「未找到仓库文件夹」并列出「父文件夹不存在」 | 只查 `%USERPROFILE%\OneDrive` 与 `D:\OneDrive`，两处都没有该父文件夹：OneDrive 未登录同步，或数据目录不在固定位置。完成同步后重跑，或 `--repo` 直接指向仓库 |
| 提示「未找到仓库文件夹」，注明 `workbuddy-extensions（不存在）` | 父文件夹在，但仓库没克隆在里面或改过名。把仓库放到 `<父文件夹>/workbuddy-extensions/`，或 `--repo` 指定 |
| 提示「未找到仓库文件夹」，注明「缺少 .git 子文件夹」 | 目录名对了但里面不是仓库根：`git clone` 到了下一层，或缺完整克隆。确认 `workbuddy-extensions` 下**直接**有 `.git` 子文件夹 |
| 提示「未找到仓库文件夹」，注明「.git 是文件不是子文件夹」 | 该目录是 git worktree（`.git` 为文件）。自动定位不认这种形态，用 `--repo` 显式指定，或换一份普通克隆 |
| 技能没挂上，或本地原链接被清掉了 | 检查该技能 `SKILL.md` frontmatter 是否写了 `junction_disabled: true`（可能被自动改写）。它会让脚本跳过联接并移除已有链接；改回 `false` 后重跑 |
| 输出 WARN「junction_disabled 值无法识别」 | 该字段仅认布尔值 `true` / `false`。改成标准写法；当前已按未禁用处理并继续联接 |
| `--only` 报「没能匹配到任何技能」并退出 2 | 名字拼错、大小写或连字符不一致，或仓库里确实没有。照提示的候选名改写；通配记得加引号，别让 shell 提前展开 |
| 报「--only 未提供有效的技能名」并退出 2 | 只写了逗号、空格或空串，没有任何有效名字。补上技能名或通配后重跑；脚本不会创建目录或链接，也不会退化成全量同步 |
| 输出「下没有 .git 子文件夹」警告 | `--repo` 指向的目录缺 `.git`（例如 git worktree 的 `.git` 是文件）。脚本仍按该路径使用；若是误指，换回仓库根目录或去掉 `--repo` |
| 只挂了一部分，另一些提示未命中 | 多条名字里有个别写错。命中的已处理，把未命中的名字改正后补跑一次 |
| 仓库里删掉了技能，本地还留着一个失效链接 | 正常同步会自动移除（`PRUNE`）；先 `--dry-run` 看计划即可 |
| 创建失败，提示「拒绝访问」 | 脚本恒用 `mklink /J`（Junction 不需要管理员特权），「客户端没有所需的特权」只适用于符号链接、对本脚本不适用；通常是 `~/.workbuddy\skills` 无写权限，或目标被编辑器/杀软/OneDrive 占用。检查权限并关闭占用后重跑 |
| 创建失败，提示不是 NTFS | 目标盘为网络盘或 FAT32/exFAT，Junction 不支持，换本地 NTFS 盘 |
| 链接建好了但技能不生效 | 重启会话或等待技能扫描刷新；确认链接下 `SKILL.md` 可读、frontmatter `name` 与目录名一致 |
| 报「与仓库不一致」并退出 3 | 本地有未同步改动。先看列出的差异文件，需要保留就回填到仓库，再 `--force` 重跑 |
| 链接指向旧盘符 | 仓库搬过位置。重跑脚本会把现有技能自动 `MOVE` 到新路径；若旧仓库已不存在，指向旧路径的残留失效链接不在自动清理范围（只认当前仓库路径），确认无用后手动 `rmdir` 该链接 |
| 技能能链接但读不到 `SKILL.md` | OneDrive「按需下载」把文件留成云端占位。对仓库目录执行「始终保留在此设备上」，等同步完成再重跑 |
| git 操作偶发失败或 `.git` 冲突 | OneDrive 同步与 git 写入抢同一批文件。执行 git 前先暂停同步，结束后恢复 |
| 删除时提示文件被占用 | 关闭正在索引或编辑该目录的编辑器、杀软扫描、OneDrive 同步，再重试 |

## 已知边界

- 脚本只处理仓库**顶层**技能目录；嵌套多层的技能集合需先在仓库里展平。
- 自动定位只认两处固定父文件夹与一种仓库形态：`OneDrive - 组织名`、`OneDriveTemp`、改名后的仓库目录、git worktree（`.git` 为文件）都不会被自动识别，只能靠 `--repo`（或环境变量 `WORKBUDDY_SKILLS_REPO` / `WORKBUDDY_EXTENSIONS_REPO`）显式指定。
- `--only` 只影响本次处理与校验范围：名字不命中任何模式的范围外悬空链接不会顺带清理，需要清理时请用通配覆盖它们，或去掉 `--only` 再跑一次。
- `junction_disabled: true` 只移除本地链接，不会在本地另存一份副本；需要本地可用时请自行保留实体目录或关闭该开关。
- 悬空链接清理只处理指向**当前本仓库路径**的链接；指向其它位置（包括已不存在的旧仓库路径）的链接即使失效也不动。
- 预演与执行共用同一套判断逻辑，汇总数字在预演中是计划量；预演不会创建目录、链接或备份。
- 链接是单向的：仓库删除文件会立刻反映到 skills，无版本回退能力，依赖 git 保证可恢复。
- 备份是移动而非压缩，占用空间与技能总体积相同。
- 仓库放在 OneDrive 内：云端占位文件会让读取/git 状态判断失真，建议把该目录设为「始终保留在此设备上」，并避免在同步进行中做 git 提交。
