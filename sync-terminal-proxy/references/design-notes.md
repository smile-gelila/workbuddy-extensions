# sync-terminal-proxy 设计说明

## 目标

让 Windows 上六个常用开发入口共享同一份系统代理真相源（`HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings`）：

- Git Bash
- MSYS2
- PowerShell 7
- VS Code（编辑器网络 + 集成终端）
- Git（`~/.gitconfig` 的全局 `http.proxy`）
- GitHub（`~/.ssh/config` 中 `github.com` 的 `ProxyCommand`）

核心约束：**Shell / PowerShell 不把代理地址固化进脚本**，每次启动读取当前注册表，用户切换系统代理（开关或换端口）后新开的会话自动跟随，关闭系统代理时旧变量被清理。Git 与 SSH 不会执行 Shell 启动脚本，也无法在运行时读取注册表，因此它们在同步时把当前注册表值写入受管配置块，系统代理变化后重新运行同步即可刷新；`-Status` 将这种不一致报告为漂移。

## 为什么是「启动时读注册表」而不是计划任务写环境变量

| 方案 | 结论 |
| --- | --- |
| 定时把注册表写进用户级环境变量（`setx` / 注册表 `HKCU\Environment`） | 已打开的进程不更新；关闭系统代理后若任务未跑会残留；污染全局环境变量；PAC 仍无解 |
| 各 Shell / PowerShell 启动时读取注册表 | 无需常驻任务；新会话天然最新；幂等、可预测；仅依赖各工具自身启动流程 |

因此本技能不注册计划任务、不写用户级环境变量，只维护各入口的启动加载代码。

## 数据流

```
Windows 系统代理设置
  └─ HKCU\...\Internet Settings
       ProxyEnable / ProxyServer / ProxyOverride / AutoConfigURL
         │
         ├─ Git Bash  : ~/.system-proxy.sh  ← ~/.bash_profile / ~/.bashrc
         │                通过 /proc/registry 读取（reg.exe 仅回退）
         ├─ MSYS2     : /etc/profile.d/zz-system-proxy.sh ← /etc/profile、/etc/bash.bashrc
         │                同一份模板 system-proxy.sh
         ├─ PowerShell 7 : <Documents>/PowerShell/profile.ps1 受管代码块
         │                通过 Get-ItemProperty 读取；& { } 子作用域不泄漏辅助函数
         ├─ VS Code   : 清理 settings.json / profiles/*/settings.json 中
         │                terminal.integrated.env.windows 的代理键
         ├─ Git       : ~/.gitconfig 的 git 受管块（[http] proxy）
         │                同步时按当前注册表写入；系统代理关闭时移除
         └─ GitHub    : ~/.ssh/config 的 github 受管块（Host github.com
                         → ProxyCommand "<connect.exe>" -H/-S host:port %h %p）
                         同步时按当前注册表写入；系统代理关闭时移除
```

## 环境变量语义

- 导出 `http_proxy`、`https_proxy`、`ftp_proxy`、`all_proxy`、`no_proxy` 的大小写两份（Windows PowerShell 环境变量名大小写不敏感，实际只存一份名字，但读取任一种大小写均可）。
- `ProxyEnable` 仅 `1 / 0x1` 视为开启；关闭时忽略 `ProxyServer`。
- `ProxyServer` 支持分协议形式（`http=...;https=...;ftp=...;socks=...`，键名大小写不敏感）和旧式纯 `host:port`（适用于全部协议）。
- `socks=` 仅在不存在 http/https 代理时作为回退，导出为 `all_proxy=socks5://host:port`。
- `ProxyOverride` 以 `;` 分隔；合并进 `no_proxy` 前固定加上 `localhost,127.0.0.1,::1`，去重（不区分大小写）并跳过 `<local>`（无通用 no_proxy 语义）。
- 非空 `AutoConfigURL` 仅保留为 `SYSTEM_PROXY_PAC`（Shell）或环境变量 `SYSTEM_PROXY_PAC`（PowerShell）；PAC 求值不在本技能范围内。

### 刷新、显式覆盖与 `SYSTEM_PROXY_SYNC`

Shell 模板与 PowerShell 模板共用一套状态机：

1. 若当前进程带有 `SYSTEM_PROXY_SYNC=1`，说明代理变量来自上一次同步：先清空 10 个代理变量，再按当前注册表重算（系统代理已关闭时就不残留）。
2. 若没有该标记，且用户已经显式设置了某个代理变量（例如 `http_proxy=... bash`），保留用户值并补齐缺失的另一大小写。
3. 结束时导出 `SYSTEM_PROXY_SYNC=1`，供后续子进程识别。

PowerShell 5.1 / 7 的 `Remove-Item Env:NAME` 才能真正删除进程环境变量；`[Environment]::SetEnvironmentVariable(name, $null, 'Process')` 会留下空值变量，因此模板统一用 `Remove-Item` 清理。

### Shell 模板的两个工程细节

- **`/proc/registry` 优先**：MSYS2/Git Bash 的 Cygwin 运行时提供 `/proc/registry`，读取无需启动 `reg.exe`（更快、无控制台窗口、不受 MSYS 路径转换影响）。REG_DWORD 是 4 字节小端，用 `/usr/bin/od -An -tu4` 转十进制；REG_SZ 末尾带 NUL，用 `IFS= read -r -d ''` 读取。
- **绝对路径工具**：调用 `/usr/bin/od`、`/usr/bin/tr`、`/usr/bin/awk`、`/usr/bin/sed`，保证非登录 Shell 在 PATH 尚未由 `/etc/profile` 配好时（例如编辑器直接拉起 `bash.exe -i`）脚本仍可执行；`reg.exe` 回退路径可用 `SYSTEM_PROXY_REG` 覆盖。

## 受管代码块

启动文件与 PowerShell profile 用标记包裹：

```
# >>> sync-terminal-proxy: <tag> >>>
...
# <<< sync-terminal-proxy: <tag> <<<
```

tag 取值：`git-bash`（`~/.bash_profile`、`~/.bashrc`）、`msys2`（`/etc/bash.bashrc`）、`powershell`（`profile.ps1`）、`git`（`~/.gitconfig`）、`github`（`~/.ssh/config`）。

- `Set-ManagedBlock`：已有块则原位替换；没有则追加到文件末尾（与原文之间空一行）；空文件直接写块；检测原文换行风格（CRLF/LF）并保持。
- `Remove-ManagedBlock`：移除块并整理尾部空行；文件只剩空白时由调用方删除文件。
- 旧式未托管兼容：
  - 文件只含注释/空行/加载 `.system-proxy.sh` 的行（旧版手写钩子）→ 迁移为受管块；
  - 文件还包含其它内容但已有加载行 → **不修改**，安装与状态检查都视为已加载，并提示「非托管加载行」；
  - PowerShell profile 若整体恰好等于旧版模板（不含标记）→ 迁移为受管块；若含用户自定义内容 → 在末尾追加受管块。
- 写入统一 UTF-8 无 BOM（`System.Text.UTF8Encoding($false)`），避免 Git Bash / MSYS2 启动文件开头的 BOM 造成 `command not found`。

## VS Code 清理策略

- VS Code 1.150 的 `http.proxySupport` 默认值为 `override`；`http.proxy` 未设置时，Chromium 网络栈自动采用系统代理，集成终端的 Shell 由自身启动脚本同步。
- 真正会破坏动态同步的是 `terminal.integrated.env.windows` 中硬编码的 `HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY` 等键：它们注入到终端进程环境，使 Shell 启动脚本把旧值当成「用户显式覆盖」而保留。因此只清理这些代理键。
- 使用自带的 JSONC 扫描器（`Skip-JsoncTrivia` / `Read-JsoncString` / `Skip-JsoncValue` / `Get-JsoncObjectMembers`）定位顶层 `terminal.integrated.env.windows` 对象：
  - 支持 `//`、`/* */` 注释、单双引号字符串与转义、尾随逗号；
  - 只读扫描，不把整份 settings.json 反序列化重写，对象外内容逐字节保持不变；
  - 对象内保留非代理环境变量；仅重建该对象（内部注释不保留）；
  - 若对象内全部是代理键：该顶层属性独占整行时整项删除；与其它内容同行时退化为保留空对象 `{}`，保证语法完整。
  - 非法 JSONC 或值不是对象时跳过并给出 `[WARN]`，不抛异常。
- 顶层 `http.proxy` 属于用户手动覆盖：脚本只告警「不会跟随系统代理」，不擅自修改或删除。

## Git 配置策略

- Git for Windows 的 libcurl 不读取 WinINET 系统代理；从 cmd、资源管理器或编辑器 SCM 启动的 `git` 需要 `~/.gitconfig` 中的 `http.proxy`。Shell 内仍由同步的环境变量动态生效。
- 实测 Git 只识别 `[http] proxy`（以及 `http.<url>.proxy`），不识别 `[https] proxy`；受管块因此只写一项 `http.proxy`。取值优先级：系统 HTTPS 代理项 → HTTP 代理项 → 仅 SOCKS 时的 `all_proxy`（`socks5://...`）。系统代理关闭或无可用代理时移除受管块。
- 手动覆写保护：解析受管块之外的 gitconfig，若存在全局 `[http] proxy`，视为用户显式覆盖，不写受管块（已有则移除）并告警；若是 URL 级 `[http "<url>"] proxy`，仅告警其优先级更高，仍维护全局受管块。解析器只识别常见 section/key 形式，忽略注释行、`[https]` 与非 `http` 节。
- `ProxyOverride` 不写入 Git 配置（Git 无 `noProxy` 配置键；Shell 内由 `no_proxy` 覆盖本地地址）。

## GitHub SSH 代理策略

- SSH 不读取 `http_proxy` / `https_proxy`；GitHub 的 SSH 远程（`git@github.com:...`）必须通过 `~/.ssh/config` 的 `ProxyCommand` 走代理。
- 受管块追加在 `~/.ssh/config` 末尾，使用 `Host github.com` 单独声明代理命令，不修改用户已有的 `Host github.com`（OpenSSH 会把不同块的 User / IdentityFile / ProxyCommand 合并，首个取到的值生效）。`%h %p` 由 ssh 展开为目标主机与端口。
- 代理命令调用 Git for Windows 自带的 `connect.exe`：HTTP 代理用 `-H host:port`，仅 SOCKS 时用 `-S host:port`；路径自动在 `ucrt64\bin`、`mingw64\bin` 查找，可用 `-ConnectExe` 覆盖；写配置时统一转正斜杠并加双引号，兼容 `Program Files` 空格。找不到 `connect.exe` 时 GitHub 目标跳过。
- 手动覆写保护：解析受管块之外的 ssh_config，若存在作用于 `github.com` 的 `ProxyCommand` / `ProxyJump`（支持 `Host` 通配与 `!` 否定、`Host *`、全局前置选项；注释行与其他 Host 不算），则保留手动配置、不写入受管块（已有受管块会移除）并告警。
- 只处理 `github.com`；自定义 Host 别名（如 `Host gh`）与 GitHub Enterprise 不接管。GitHub HTTPS 远程由 Git 的 `http.proxy` 覆盖。

## 安装 / 状态 / 卸载

| 模式 | 行为 | 退出码 |
| --- | --- | --- |
| 默认（安装/同步） | 写入/更新所有适用目标；仅当内容变化时备份并写入；重复执行输出 `更新 0 项` | 成功 0，存在错误（如 MSYS2 默认探测失败）或异常 1 |
| `-DryRun` | 打印 `[DRY-RUN]` 动作，不写文件、不创建备份、不删除 | 同对应模式 |
| `-Status` | 只读比对模板/受管块/JSONC 代理键；`[OK]` / `[DRIFT]` / `[SKIP]` / `[WARN]` / `[ERROR]` | 无漂移且无错误 0，有漂移或错误 1 |
| `-Uninstall` | 移除受管块、本技能生成的同步脚本；剥空后的文件删除（保留 `.ssh` 目录）；不回滚 VS Code 设置 | 成功 0，存在错误或异常 1 |
| `-Status -Uninstall` | 参数冲突 | 2 |

- 备份目录：`%USERPROFILE%\.sync-terminal-proxy\backup\<yyyyMMdd-HHmmss>\<路径扁平化文件名>`，仅在真正修改已有文件时创建。
- MSYS2 根目录探测（`Find-Msys2Root`）：未指定 `-Msys2Root` 且未 `-SkipMsys2` 时，按默认候选 `C:\msys64` → `D:\msys64` 顺序取第一个存在的目录（可用 `-Msys2SearchRoots` 覆盖候选列表）。候选都不存在时 MSYS2 目标输出 `[ERROR]`（计入「错误」，其它目标继续处理，汇总行带「错误 E 项」，最终退出码 1）；`-SkipMsys2` 时按显式跳过输出 `[SKIP] MSYS2 (已指定 -SkipMsys2)`，不报错；显式 `-Msys2Root` 指向不存在的目录时仍按跳过处理（`[SKIP] MSYS2 (未找到 …)`）。
- 其它可选目标目录不存在时（如未安装 VS Code，或显式 `-Msys2Root` 不存在），自动跳过并计入「跳过」，不视为漂移；Git 与 GitHub 的目标文件不存在时会按需创建（仅在系统代理启用时），系统代理未启用时视为无代理配置。
- 测试参数 `-UserHome` / `-Msys2Root` / `-Msys2SearchRoots` / `-PowerShellProfile` / `-VsCodeUserDir` / `-ConnectExe` 允许把全部写入重定向到临时沙箱（`-ConnectExe` 在沙箱中指向一个桩文件，避免依赖真实 Git 安装路径；`-Msys2SearchRoots` 让默认探测逻辑也在沙箱目录上验证，不触碰真实 `C:\msys64` / `D:\msys64`）。

## 自测覆盖（tests/run-tests.ps1）

- 纯内存：版本一致性；注册表值归一（分协议、旧式、禁用、仅 SOCKS、PAC、`ProxyOverride` 去重）；受管块增删改、幂等、CRLF 保持；旧式加载行/纯代理文件识别；JSONC 部分清理、整项删除、单行对象、同行退化为 `{}`、嵌套同名键不误伤、转义字符串/注释/花括号、非法输入、`http.proxy` 检测；Git 受管块取值/禁用/仅 SOCKS、手动与 URL 级 `http.proxy` 解析；GitHub HTTP/SOCKS 代理规格、`connect.exe` 路径引号与斜杠转换、Host 通配/否定匹配、手动 `ProxyCommand` / `ProxyJump` 与注释/其他 Host 识别。
- 临时沙箱（`%TEMP%\sync-terminal-proxy-tests-*`，结束自动清理）：
  - 安装：Git Bash（自定义 `.bashrc` 保留 + 纯代理 `.bash_profile` 迁移）、MSYS2、PowerShell 自定义 profile 追加受管块、VS Code 主配置与 `profiles\*\settings.json` 清理、Git `~/.gitconfig` 与 GitHub `~/.ssh/config` 保留原内容并追加受管块、显式 `http.proxy` 仅告警、备份内容等于修改前原文（含 `.gitconfig` 与 `.ssh/config`）；
  - 幂等：二次安装 `更新 0 项` 且无 `[UPDATE]`；
  - 状态：同步后六个目标全 `[OK]` 且退出 0；注入漂移（VS Code env 加回 `HTTP_PROXY`、Shell 脚本被改、Git/GitHub 受管块被改）后退出 1 并报告 `[DRIFT]`，重装修复后恢复 0；
  - 卸载：受管块移除、用户内容保留、仅含受管块的文件删除（保留 `.ssh` 目录）、VS Code 设置不回滚、Git/SSH 原配置逐字节恢复；
  - 预演：不产生文件（含 `.gitconfig`、`.ssh/config`）/备份/改动；非托管加载行保持不变且状态视为已同步；手动全局 `http.proxy` 与作用于 `github.com` 的 `ProxyCommand` 保留原样并告警；URL 级代理配置仅告警且仍写入全局 Git 受管块；`-Status -Uninstall` 退出 2；缺少 MSYS2/VS Code 目录时跳过且状态退出 0；`-SkipGit` / `-SkipGitHub` 生效。
  - MSYS2 默认探测：`Find-Msys2Root` 候选顺序与空结果；未传 `-Msys2Root` 时第一个候选不存在自动落到第二个并写入其目标、多个候选存在优先第一个；候选都不存在时输出 `[ERROR] MSYS2`、计入错误计数、其它目标继续处理、安装/状态/卸载退出码 1、不出现 `[SKIP] MSYS2`；`-SkipMsys2` 抑制报错并退出 0。
- 兼容性：同一套测试在 Windows PowerShell 5.1 与 PowerShell 7 下均通过（脚本 UTF-8 BOM 以兼容 5.1 解析中文）。当前基线：207 条断言全部通过。
