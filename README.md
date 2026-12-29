# WorkBuddy Extensions

自用的 WorkBuddy / CodeBuddy 扩展合集（同时兼容遵循 SKILLS 规范的 AI Agent），目前包含 **1 个工具 · 3 个技能**。

所有技能源码统一保存在本 Git 仓库中，通过 NTFS 目录链接（非 Windows 平台为符号链接）挂载到本地技能目录，使「开发与编辑」和「客户端加载使用」始终指向同一份文件，天然支持 diff、提交与版本回溯。

**许可证**：[MIT](LICENSE) ｜ **导航**：[环境要求](#环境要求) · [快速开始](#快速开始) · [扩展列表](#扩展列表) · [开发约定](#开发约定) · [常见问题](#常见问题) · [目录结构](#目录结构)

## 环境要求

| 适用范围 | 依赖要求 |
| --- | --- |
| 通用 | Git；WorkBuddy 或 CodeBuddy 客户端；运行 `link_skills.py` 需 Python 3 |
| 提交信息检查（`git-commitlint`） | POSIX sh + Git（Windows 下使用 Git Bash、WSL 或 MSYS 均可），无需 Node.js |
| AI 模型用量（`ai-model-usage`） | Node.js 18+；本机已安装 Microsoft Edge 或 Google Chrome；执行 `login` 扫码登录需桌面会话。唯一第三方依赖 `playwright-core` 会在首次运行时自动安装至 `~/.ai-model-usage/deps` |

## 快速开始

### 1. 链接技能到本地

将仓库中的技能挂载到本地技能目录（默认 `~/.workbuddy/skills`）：

```bash
# 先预演：仅打印变更计划，不修改任何文件
python link-skill-repository/scripts/link_skills.py --dry-run

# 确认无误后全量链接
python link-skill-repository/scripts/link_skills.py
```

> **仓库路径约定**：脚本自动定位仓库时，仅检查 `%USERPROFILE%\OneDrive\workbuddy-extensions` 与 `D:\OneDrive\workbuddy-extensions`（须直接包含 `.git` 目录）。仓库位于其他路径时，必须通过 `--repo <仓库路径>` 显式指定。

常用选项与机制：

- `--repo <路径>`：指定源码仓库根目录；`--skills-dir <路径>`：指定本地技能目录（CodeBuddy 用户可设为 `~/.codebuddy/skills`）。
- `--only <名称...>`：仅处理指定技能，支持空格/逗号分隔及 `*`、`?` 通配符；未命中任何技能时报错退出且不改动文件。
- `--force`：当本地同名实体目录与仓库内容不一致时强制覆盖（覆盖前默认自动备份至 `~/.workbuddy/.skills-backup-<时间戳>`）。
- **按需排除与自动清理**：在技能 `SKILL.md` 的 frontmatter 中设置 `link_disabled: true`，重新同步时不会创建该技能链接，并会移除已存在的本地链接；指向本仓库但目标已消失的失效链接会在每次同步时自动清理。

详见 [link-skill-repository/SKILL.md](link-skill-repository/SKILL.md)。

### 2. 启用提交信息检查

在仓库根目录执行一次安装脚本（通过设置 `core.hooksPath` 生效）：

```bash
# 仅对当前仓库生效
./git-commitlint/install.sh

# 对当前用户所有仓库全局生效
./git-commitlint/install.sh --global
```

仓库根目录的 [`.commitlintrc`](.commitlintrc) 定义了本仓库的校验规则，核心约束如下：

- **格式**：遵循 Conventional Commits（`type(scope)!: subject`），允许的 `type` 为 `feat fix docs style refactor perf test build ci chore revert`。
- **首行**：长度不超过 72 个字符（按 UTF-8 字符计，非字节数），结尾不加 `.` 或 `。`。
- **正文**：标题与正文之间须保留空行；自动放行 `Merge`、`Revert`、`fixup!`、`squash!`、`Initial commit` 等系统生成提交。

规则加载优先级（后者覆盖前者）：内置默认值 → `~/.commitlintrc` → `<仓库>/.commitlintrc` → `$COMMITLINT_CONFIG` 指定的文件。

> **注意**：`install.sh` 写入的是绝对路径，移动或重命名本仓库后需重新运行 `install.sh`。

### 3. 验证安装

```bash
# 检查 commitlint 钩子挂载状态
./git-commitlint/bin/commitlint status

# 不提交直接校验一条提交信息格式
echo 'feat(link-skill-repository): support custom target dir' | ./git-commitlint/bin/commitlint check -

# 预演技能链接状态，确认本地与仓库一致
python link-skill-repository/scripts/link_skills.py --dry-run
```

## 扩展列表

| 类型 | 名称 | 功能简介 | 运行平台 | 文档 |
| --- | --- | --- | --- | --- |
| 工具 | Git 提交信息检查 | 纯 POSIX sh 实现的 Conventional Commits 校验钩子，零第三方运行时；支持全局或单仓库启用、`.commitlintrc` 自定义规则、透传已有仓库钩子及 CI 区间检查 | 跨平台（需 POSIX sh） | [README](git-commitlint/README.md) |
| 技能 | 链接技能仓库（Link Skill Repository） | 将仓库技能以 NTFS 目录链接挂载到本地技能目录，保证单一数据源；支持 `--only` 指定技能、`--dry-run` 预演、`link_disabled` 排除、失效链接自动清理与覆盖前备份 | Windows（NTFS）；其他平台回退符号链接 | [SKILL.md](link-skill-repository/SKILL.md) |
| 技能 | AI 模型用量（AI Model Usage） | 查询 WorkBuddy、DeepSeek、Kimi、MiniMax 的账户用量与余额，结果与网页控制台一致；复用本机浏览器登录态调用网页同款接口；支持周期筛选、`--json` 输出及登录态管理（`status` / `login` / `logout`） | 跨平台（需 Edge/Chrome，登录需桌面会话） | [SKILL.md](ai-model-usage/SKILL.md) |
| 技能 | 商业财经简报（Business & Finance Brief） | 生成日报、周报、月报、滚动近 N 日或自定义区间的商业财经简报；四维加权评分去重（最多 64 条），附中美市场行情图表，输出经机器校验的单文件响应式 HTML | 跨平台 | [SKILL.md](business-finance-brief/SKILL.md) |

> 各技能的具体触发条件、命令参数与边界以对应的 `SKILL.md` 为准，本表仅作索引。

## 开发约定

- **单一数据源**：模板、脚本与参考资料均在仓库内修改，不要直接编辑本地挂载目录中的副本（链接场景下二者本是同一文件）。生成的报告、截图与临时导出文件属于交付物，不应提交进仓库。
- **敏感信息不入库**：严禁提交 API Key、Cookie 或登录态数据。`ai-model-usage` 复用的浏览器配置独立保存在仓库之外的 `~/.ai-model-usage/browser-profile`，不要将其内容复制到仓库或对话中。
- **提交信息规范**：遵循 Conventional Commits。提交信息语言按以下顺序确定：用户明确指定 → 最近三条提交的主要语言 → 默认英文。临时跳过信息校验可用 `COMMITLINT_SKIP=1 git commit ...`（仅跳过信息检查）；`--no-verify` 会跳过全部 Git 钩子，仅限紧急情况使用。
- **技能版本号**：以 `SKILL.md` frontmatter 中的 `version` 字段为唯一版本来源（不随仓库 Tag 变化），按语义化版本递增：
  - `patch`：文案澄清、错别字、非执行性注释修改；
  - `minor`：新增能力、参数或分支逻辑；
  - `major`：输出结构、目录布局或调用方式发生不兼容变更。
- **新增技能流程**：
  1. 在仓库根目录创建 `<skill-name>/SKILL.md`，frontmatter 中 `name` 必须与目录名一致，并填写 `version`（首个版本为 `1.0.0`）、`display_name`、`description`（建议补充 `description_en` 及触发词）。
  2. 静态资源、参考资料与脚本分别放入 `assets/`、`references/`、`scripts/`，确保脚本可在技能目录内独立运行。
  3. 同步更新本文件中的技能总数、[扩展列表](#扩展列表)表格与[目录结构](#目录结构)。
  4. 先运行 `python link-skill-repository/scripts/link_skills.py --only <skill-name> --dry-run` 预演，确认无误后挂载并以 `feat(<skill-name>): ...` 提交。

## 常见问题

- **修改技能后客户端未生效**：确认本地技能是链接而非历史遗留的独立副本（`--dry-run` 会提示差异），必要时重启客户端以重新扫描技能目录。
- **某个技能未被链接**：检查其 `SKILL.md` frontmatter 是否设置了 `link_disabled: true`；改回 `false`（或删除该字段）后重新同步即可。
- **移动仓库后提交检查失效**：`core.hooksPath` 记录的是绝对路径，在新位置重跑 `./git-commitlint/install.sh` 即可恢复。
- **提交被提示 `type` 不在允许列表**：本仓库允许的 `type` 以 `.commitlintrc` 中的 `CL_TYPES` 为准（不含 `update`），可运行 `./git-commitlint/bin/commitlint config` 查看当前生效的全部规则。

## 目录结构

```text
.
├── .commitlintrc                # 本仓库提交信息校验规则
├── .gitignore                   # Git 忽略规则
├── LICENSE                      # MIT 许可证
├── README.md                    # 项目说明（本文件）
├── ai-model-usage/              # AI 模型用量与余额查询技能
├── business-finance-brief/      # 商业财经简报生成技能
├── git-commitlint/              # 提交信息检查工具（POSIX sh）
└── link-skill-repository/       # 本地技能目录链接同步技能
```

## 许可证

本项目采用 [MIT](LICENSE) 许可证。
