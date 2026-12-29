# git-commitlint

简体中文 | [English](README_EN.md)

一款 **使用 POSIX sh 编写、无第三方运行时依赖的 git 提交信息检查工具**。仅依赖标准 POSIX 工具（`od`/`awk`/`wc`/`tr`/`mktemp`/`git`）。只需安装一次，任何项目只要设置一个 `core.hooksPath` 即可接入；此后每次 `git commit` 都会按 [Conventional Commits](https://www.conventionalcommits.org/) 规范进行校验。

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

## 特性

- **无第三方运行时**：只需要 `sh`、`git` 和标准 POSIX 工具（`od`、`awk`、`wc`、`tr`、`mktemp`）。不需要 Node、Python 或 npm，在 Windows（Git Bash）、macOS 和 Linux 上行为一致。
- **一次安装，处处生效**：执行 `git config --global core.hooksPath <本仓库路径>/hooks` 后，所有仓库立即纳入校验。
- **不破坏已有钩子**：内置透传机制，仓库 `.git/hooks/<name>` 中原有的钩子仍会执行。
- **规则可配置**：类型、scope 白名单、首行长度、大小写、是否强制 scope 等都可在 `.commitlintrc` 中覆盖，仓库配置随代码一起版本管理。
- **对中文友好**：首行长度按字符数（UTF-8 码点）而非字节数计算；遇到 `：`、`（）` 等全角输入会给出明确提示，而不是令人困惑的报错。
- **支持 CI**：`commitlint range origin/main..HEAD` 无需依赖本地钩子即可校验提交历史。
- **自动放行常规生成提交**：默认允许 `Merge`、`Revert`、`fixup!`、`squash!`、`amend!` 和 `Initial commit`；设置 `CL_ALLOW_WIP=1` 时允许 `WIP` 提交。

## 快速开始

### 1. 放到固定位置

路径会被写入 git 配置，因此**之后不要移动或删除该目录**（如已移动或删除，重新执行一次安装步骤即可）。

```bash
git clone <本仓库地址> ~/tools/git-commitlint
# 或者把目录复制到任意固定位置，例如 D:/tools/git-commitlint
```

### 2. 安装

```bash
# 方式 A：对当前用户的所有仓库生效（推荐）
~/tools/git-commitlint/install.sh --global

# 方式 B：仅对当前仓库生效
cd /path/to/your-project
/path/to/git-commitlint/install.sh
```

`install.sh` 只做两件事：写入 `core.hooksPath`（并让钩子具备可执行权限），因此也可以手动执行：

```bash
# 全局
git config --global core.hooksPath "D:/tools/git-commitlint/hooks"
# 当前仓库
git config --local  core.hooksPath "D:/tools/git-commitlint/hooks"
```

### 3. 验证

```bash
git commit --allow-empty -m 'update: whatever'
# 预期：被拦截，并输出问题说明报告

git commit --allow-empty -m 'chore: check commit message validation'
# 预期：提交成功

~/tools/git-commitlint/bin/commitlint status   # 检查是否已正确挂载
```

`install.sh` 会打印配置写入位置、是否覆盖了已有的 `core.hooksPath`，以及当前生效的钩子列表。

## 提交规范

```
<type>(<scope>)!: <subject>
 │      │      │  └─ 描述，必填，末尾不加句号
 │      │      └──── 可选，标记破坏性变更（BC）
 │      └──────────── 可选，影响范围
 └─────────────────── 必填，提交类型
```

| 类型 | 含义 |
| --- | --- |
| `feat` | 新功能 |
| `fix` | 缺陷修复 |
| `docs` | 仅文档变更 |
| `style` | 代码格式调整（不改变逻辑） |
| `refactor` | 重构（既非新功能也非修复） |
| `perf` | 性能优化 |
| `test` | 新增或更新测试 |
| `build` | 构建系统或依赖变更 |
| `ci` | CI 配置或脚本变更 |
| `chore` | 杂项（不涉及 src 或 test） |
| `revert` | 回滚之前的提交 |

```text
feat(auth): support login with an SMS code
fix(order): prevent stock from going negative on concurrent orders
docs: add deployment instructions
refactor(core)!: rewrite the config loader

BREAKING CHANGE: the CONFIG_PATH environment variable is gone, use --config.
```

## 配置

规则按以下优先级分层加载：**默认值 → `~/.commitlintrc` → `<repo>/.commitlintrc` → `$COMMITLINT_CONFIG`**，后面的覆盖前面的。仓库级配置随代码一起走；个人偏好放在 `~/.commitlintrc` 中。

生成一份带完整注释的模板：

```bash
cd your-project && <本仓库路径>/bin/commitlint init
```

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `CL_TYPES` | `feat fix docs style refactor perf test build ci chore revert` | 允许的提交类型 |
| `CL_SCOPES` | 空 | scope 白名单；留空表示不限制 |
| `CL_REQUIRE_SCOPE` | `0` | 是否强制每次提交都带 scope |
| `CL_MAX_HEADER` | `72` | 首行最大字符数；`0` 表示不限制 |
| `CL_SUBJECT_NO_PERIOD` | `1` | 禁止末尾带句号 |
| `CL_SUBJECT_CASE` | `any` | `any` / `lower`（不允许大写字母） |
| `CL_BODY_BLANK_LINE` | `1` | 要求首行与正文之间有空行 |
| `CL_REQUIRE_BREAKING_DESC` | `0` | 使用 `!` 时要求必须写 `BREAKING CHANGE:` |
| `CL_ALLOW_MERGE` | `1` | 允许 `Merge ...` |
| `CL_ALLOW_REVERT` | `1` | 允许 `Revert ...` |
| `CL_ALLOW_FIXUP` | `1` | 允许 `fixup!` / `squash!` / `amend!` |
| `CL_ALLOW_INITIAL` | `1` | 允许 `Initial commit` |
| `CL_ALLOW_WIP` | `0` | 允许以 `WIP` 开头的提交 |
| `CL_EXTRA_PATTERN` | 空 | 额外允许的首行正则（ERE），例如 gitmoji：`'^:[a-z0-9_+-]+: .+'` |
| `CL_TEMPLATE` | `1` | 将格式提示写入编辑器缓冲区 |
| `CL_CHAIN` | `1` | 链式调用仓库自身的同名钩子 |
| `CL_COLOR` | `auto` | `auto` / `always` / `never` |
| `CL_HELP` | `1` | 校验失败时打印帮助说明 |
| `CL_VERBOSE` | `0` | 校验通过时也打印一行提示 |
| `CL_ALLOW_REPO_CONFIG` | `1` | 在 `~/.commitlintrc` 中设为 `0` 可忽略 `<repo>/.commitlintrc` |
| `CL_COMMENT_CHAR` | 空（自动） | 编辑器提示的注释前缀，默认跟随 git `core.commentChar`（`#`） |

示例：

```sh
# .commitlintrc
CL_TYPES="feat fix docs chore"
CL_SCOPES="api web auth"
CL_MAX_HEADER=64
```

> `.commitlintrc` 是会被 source 执行的 shell 文件。对于不可信的仓库，在 `~/.commitlintrc` 中设置 `CL_ALLOW_REPO_CONFIG=0` 可禁止加载仓库内的配置。

## 跳过检查

```bash
git commit --no-verify -m 'update: emergency'   # 本次提交跳过所有钩子
COMMITLINT_SKIP=1 git commit -m '...'           # 仅跳过提交信息检查
```

## 在 CI 中校验

本地钩子可以被 `--no-verify` 绕过，因此在 CI 中再加一道防线：

```bash
# 校验当前分支相对主干的提交
/path/to/git-commitlint/bin/commitlint range origin/main..HEAD

# 校验最近 20 条提交
/path/to/git-commitlint/bin/commitlint range HEAD~20..HEAD
```

GitHub Actions：

```yaml
name: commitlint
on: [pull_request]
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0          # 需要完整历史才能解析 origin/main
      - run: git fetch origin main --depth=1
      - run: ~/tools/git-commitlint/bin/commitlint range origin/main..HEAD
```

GitLab CI：

```yaml
commitlint:
  image: alpine/git
  variables:
    GIT_DEPTH: 0                  # 禁用浅克隆
  script:
    - ~/tools/git-commitlint/bin/commitlint range "$CI_MERGE_REQUEST_DIFF_BASE_SHA..HEAD"
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
```

上述路径对应「快速开始」中的 `~/tools/git-commitlint` 位置。如果你是把工具内嵌到仓库子目录（例如 `./tools/git-commitlint`），请将命令路径改为相对于该仓库根目录的路径。

## 与已有钩子共存

一旦设置了 `core.hooksPath`，git 只会运行该目录下的钩子，仓库 `.git/hooks/` 里的钩子就不再触发。本工具的处理方式如下：

- `hooks/commit-msg` 和 `hooks/prepare-commit-msg` 由本工具实现；
- 其他常见钩子（`pre-commit`、`pre-push`、`post-commit`、`post-merge` 等）都是四行转发脚本，先运行仓库自己的 `.git/hooks/<name>` 再退出；
- 因此「共享钩子目录」和「项目自有钩子」可以同时工作；设置 `CL_CHAIN=0` 可关闭转发。

需要注意的两个例外：

1. 如果仓库设置了**仓库级** `core.hooksPath`（例如 husky 会把它设为 `.husky`），仓库级配置优先，本工具会被绕过。此时需要合并两套钩子，或在该仓库内运行 `install.sh`。
2. 被链式调用的仓库钩子必须具备可执行权限。Windows 上权限容易丢失，报错信息会提示你运行 `chmod +x`。

## Windows 注意事项

- 请在 Git Bash 中运行 `install.sh`；它会写入 git 能识别的 `D:/a/b` 形式路径。
- 钩子文件必须使用 **LF** 换行，否则会报 `bad interpreter: /bin/sh^M`。本仓库已在 `.gitattributes` 中固定 `eol=lf`；手工复制文件时请留意换行符。
- `chmod +x` 在 Git Bash 中有效，安装脚本也会自动执行。如果看到「not executable, skipped」提示，请手动运行 `chmod +x hooks/*`。
- 本工具只依赖 Git Bash / WSL / MSYS 环境。从普通 cmd 或 PowerShell 提交也没有问题（IDE 内置的 git 同样调用 git.exe），因为 git 会通过 sh 执行钩子。

## 命令参考

```text
commitlint <command> [options]

check [file|-]        校验单条提交信息（默认读取 .git/COMMIT_EDITMSG）
range <A..B|rev>      校验一段提交范围
install [--global]    安装钩子（设置 core.hooksPath）
uninstall [--global]  卸载钩子
status                显示安装状态
config                打印当前生效的全部规则
init [--force]        在当前仓库写入 .commitlintrc 模板
version               打印版本号
help                  打印帮助信息
```

`check` 也支持从标准输入（管道）读取，并接受 `-e <file>` 参数，方便接入其他工具链。

## 常见问题

**提交时没有任何反应？**

```bash
git config --get core.hooksPath    # 是否指向本项目的 hooks 目录？
ls -l "$(git config --get core.hooksPath)/commit-msg"   # 文件是否存在且可执行？
./bin/commitlint status            # 自检
```

**修改 `.commitlintrc` 后需要重启什么吗？** 不需要，每次提交都会重新读取。

**subject 里有冒号会让解析出错吗？** 只按第一个冒号切分，因此 `fix: handle http://x correctly` 可以正常通过。

**为什么中文首行没被报超长？** 长度按字符计算：一个汉字计为 1 个字符，`type: ` 前缀也计入长度。

**能不能只警告不拦截？** 设置 `CL_VERBOSE=1` 可以看到通过项的提示。只报告不拦截更适合放在 CI 里做；本地要实现的话，需要用忽略退出码的脚本包装一层 `commit-msg`。

**子模块怎么办？** `--global` 安装对子模块同样生效。如果子模块设置了仓库级 `core.hooksPath`，则以子模块的设置为准。

**提交信息语言如何选择？** 按顺序匹配条件：1）使用用户指定的语言；2）参考最近三条提交信息的主要语言；3）默认使用英文。

**提交应该按什么粒度拆分？** 按变更拆分：把相关的变更归为一个提交，理想情况下每个提交是一个逻辑变更单元，而不是混杂无关修改。例如新增一个功能。分批提交：按依赖顺序逐组提交。例如要新增两个功能 A 和 B，而 B 在逻辑上依赖 A，则先提交 A 再提交 B。

## 目录结构

```text
git-commitlint/
├── hooks/                    # core.hooksPath 指向此目录
│   ├── commit-msg            # 提交信息校验（核心）
│   ├── prepare-commit-msg    # 在编辑器内写入格式提示
│   └── pre-commit …          # 其余钩子：转发给仓库自身的钩子
├── lib/
│   ├── commitlint.sh         # 校验规则实现
│   └── chain.sh              # 钩子转发逻辑
├── bin/commitlint            # 命令行工具
├── config/commitlintrc.example  # `commitlint init` 复制的模板
├── tests/                    # 单元 / 规则 / 端到端测试
├── tools/gen-passthrough-hooks.sh
├── install.sh
├── README.md
└── README_EN.md
```

生效的 `.commitlintrc` **不在**本工具目录内：`commitlint init` 会把它写到被检查仓库的根目录。同时也会读取 `~/.commitlintrc` 和 `$COMMITLINT_CONFIG`（优先级见「配置」一节）。

## 开发与测试

```bash
sh tests/run-tests.sh   # 30 个样例 + 1 个标准输入用例：合法与非法提交信息
sh tests/rules.sh       # 43 项检查：配置开关与钩子行为
sh tests/e2e.sh         # 35 项检查：真实仓库 + core.hooksPath（含全局安装）
sh tests/all.sh         # 一次运行全部测试
```

端到端测试会在隔离 `HOME` 和 `GIT_CONFIG_GLOBAL` 的临时仓库中运行，不会改动你的 git 配置。

部分用例刻意使用了中文：样例文件 `long-cjk.txt`、`cjk-72.txt`、`cjk-73.txt`、`fullwidth-colon.txt`、`fullwidth-paren.txt` 和 `fullwidth-period.txt`，以及 `tests/rules.sh` 中的中文 subject。它们覆盖字符计数和全角输入处理，修改测试套件时请保留。

## 许可证

[MIT](../LICENSE) 许可证。
