---
name: sync-terminal-proxy
version: 1.2.0
display_name: 同步终端代理
display_name_en: Sync Terminal Proxy
description: "把 Windows 系统代理（WinINET 用户级设置）同步到 Git Bash、MSYS2、PowerShell 7、VS Code、Git 与 GitHub：安装后各终端每次启动自动读取注册表，导出 http_proxy / https_proxy / ftp_proxy / all_proxy / no_proxy 并标记 SYSTEM_PROXY_SYNC，子会话自动刷新，系统代理关闭时清理陈旧变量；清理 VS Code settings.json（含 profiles）里硬编码的 terminal.integrated.env.windows 代理键；在 ~/.gitconfig 维护 [http] proxy 受管块，在 ~/.ssh/config 维护 github.com 的 ProxyCommand 受管块（调用 Git 自带的 connect.exe 经 HTTP/SOCKS 代理）。支持预演（-DryRun）、只读状态检查（-Status）、卸载（-Uninstall）与修改前自动备份。当用户提到同步系统代理到终端、让 Git Bash / MSYS2 / Git / GitHub 走系统代理、PowerShell 7 的 Invoke-WebRequest 或 git/curl 不走代理、切换代理端口后终端或 git / GitHub SSH 还是旧代理、VS Code 终端代理被 terminal.integrated.env.windows 写死、清理环境里的 HTTP_PROXY/HTTPS_PROXY/NO_PROXY 等时使用。"
description_en: "Synchronize the Windows per-user system proxy (WinINET Internet Settings) into Git Bash, MSYS2, PowerShell 7, VS Code, Git and GitHub. Installed shells read the registry on every start, export http_proxy/https_proxy/ftp_proxy/all_proxy/no_proxy marked with SYSTEM_PROXY_SYNC so child sessions refresh automatically and stale values are cleared when the proxy is disabled; VS Code settings.json and profile settings have hardcoded terminal.integrated.env.windows proxy keys removed; ~/.gitconfig gets a managed [http] proxy block and ~/.ssh/config a managed github.com ProxyCommand block using Git's bundled connect.exe over HTTP or SOCKS. Supports dry-run, read-only status check, uninstall and automatic backups before modifying files. Use when the user asks to sync the system proxy into terminals, Git or GitHub, fix Git Bash/MSYS2/PowerShell 7 proxy variables or stale proxy ports, fix git clone or GitHub SSH proxy issues, or clean hardcoded VS Code terminal proxy settings."
examples_zh:
  - "把 Windows 系统代理同步到 Git Bash、MSYS2、PowerShell 7 和 VS Code，顺便让 Git 和 GitHub 也走系统代理"
  - "先预演一下，看看同步终端代理会改哪些文件"
  - "检查一下这几个工具的代理同步状态，切换代理端口后新开的终端有没有跟上"
  - "git clone 不走系统代理、GitHub SSH 连不上，检查并同步一下"
  - "卸载终端代理同步，保留我原来 PowerShell profile 里的其他内容"
examples_en:
  - "Sync the Windows system proxy into Git Bash, MSYS2, PowerShell 7, VS Code, Git and GitHub"
  - "Dry-run the terminal proxy sync and show me which files would change"
  - "Check whether the tools follow the system proxy after I switched ports"
  - "Fix git clone and GitHub SSH not using the Windows system proxy"
  - "Uninstall the terminal proxy sync but keep the rest of my PowerShell profile"
agent_created: true
---

# 同步终端代理

> **路径约定**：下文 `$SKILL_DIR` 指本 skill 所在目录（即包含本 `SKILL.md` 的 `sync-terminal-proxy` 文件夹）。示例命令为 **PowerShell（Windows）**，执行前先设置：
>
> ```powershell
> $SKILL_DIR = "$env:USERPROFILE\.workbuddy\skills\sync-terminal-proxy"
> ```
>
> 在 Git Bash 下可写成 `powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR/scripts/sync_terminal_proxy.ps1"`，语义不变。

## 用途

Windows 的系统代理（设置 → 网络和 Internet → 代理，或 Clash / v2ray 等客户端的「系统代理」开关）写入的是 WinINET 用户级注册表 `HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings`，但各类终端与编辑器对它的支持并不一致：

- Git Bash、MSYS2 不会自动把系统代理转成 `http_proxy` 等环境变量；
- PowerShell 7 的 profile 可能缺省，且从旧终端继承的环境变量可能是上一次同步的过期值；
- VS Code 的 `terminal.integrated.env.windows` 常被写成硬编码的 `socks5://127.0.0.1:11000`，系统代理换端口后集成终端仍停在旧值；
- Git 的 libcurl 不读取 Windows 系统代理，从 cmd、资源管理器、编辑器 SCM 等非同步终端启动 `git` 时默认直连；
- GitHub 的 SSH 连接（`git@github.com:...`）不认 `http_proxy` / `https_proxy` 环境变量，必须通过 `~/.ssh/config` 的 `ProxyCommand` 才能走代理。

本技能把这六个目标统一到同一份系统代理真相源：Shell / PowerShell 每次启动重新读取注册表，VS Code 交给自身系统代理支持，Git 与 GitHub 在同步时把当前注册表写入受管配置块（代理切换后重新运行同步，`-Status` 会提前报告漂移）。

## 覆盖范围

| 目标 | 写入位置 | 生效方式 |
| --- | --- | --- |
| Git Bash | `~/.system-proxy.sh`；`~/.bash_profile`、`~/.bashrc` 中的受管加载块 | 登录 Shell 与非登录交互 Shell 启动时读取注册表 |
| MSYS2 | `<Msys2Root>/etc/profile.d/zz-system-proxy.sh`；`<Msys2Root>/etc/bash.bashrc` 中的受管加载块 | `/etc/profile`（登录）与 `/etc/bash.bashrc`（交互式非登录 / 子 Shell 刷新） |
| PowerShell 7 | `<Documents>/PowerShell/profile.ps1`（`$PROFILE.CurrentUserAllHosts`） | 每个 `pwsh` 进程加载 profile 时同步环境变量 |
| VS Code | `%APPDATA%\Code\User\settings.json` 及 `profiles\*\settings.json` | 清理硬编码的终端代理键；VS Code 自身网络走 Chromium 系统代理设置 |
| Git | `~/.gitconfig` 中的受管块（`[http] proxy`） | 同步时写入当前系统代理；所有启动 `git` 的上下文（cmd、编辑器 SCM、GUI）都读取该全局配置；Shell 内仍由环境变量实时跟随 |
| GitHub | `~/.ssh/config` 中 `Host github.com` 的受管 `ProxyCommand` 块 | 调用 Git 自带的 `connect.exe -H/-S` 经系统代理建立 SSH 隧道；同步时按当前注册表生成，代理切换后重跑同步 |

导出的变量：`http_proxy`、`https_proxy`、`ftp_proxy`、`all_proxy`、`no_proxy` 及其大写形式（Windows 环境变量大小写不敏感，PowerShell 7 中实际只存一份名字，读取任一大小写都能取到）；Git 配置写成 `http.proxy`（Git 不识别 `https.proxy` 配置键，故只写全局 `[http] proxy`）。

## 何时使用

- 要求把 Windows 系统代理同步到 Git Bash、MSYS2、PowerShell 7、VS Code、Git、GitHub 的一个或多个。
- 切换代理软件 / 端口后，新开的终端仍沿用旧代理，或关闭系统代理后终端仍然走旧代理。
- 在 cmd、资源管理器或编辑器里执行 `git clone` / `git fetch` / `git push` 时直连超时或没走系统代理。
- GitHub SSH（`git@github.com:...`）连不上或仍直连，而 HTTPS / 浏览器能走代理。
- VS Code 的 `settings.json` 存在 `terminal.integrated.env.windows` 代理键覆盖项，想安全清理又不想破坏注释与其它配置。
- 需要预演（`-DryRun`）、只读状态检查（`-Status`）或可回滚的卸载（`-Uninstall`）。

不适用：修改系统代理本身；Windows PowerShell 5.1、cmd、WSL 的代理配置；把 PAC 自动翻译成环境变量（Shell 仅保留 `SYSTEM_PROXY_PAC` 供参考）；GitHub 自定义 SSH Host 别名 / GitHub Enterprise / GitHub CLI（`gh`，在已同步终端中会继承 `HTTPS_PROXY`）；修改用户在 PowerShell profile、`~/.gitconfig` 或 `~/.ssh/config` 里其它自定义逻辑。

## 核心机制（必读）

1. **读取注册表**
   - Shell（Git Bash / MSYS2）优先通过 `/proc/registry` 直接读取 `ProxyEnable`、`ProxyServer`、`ProxyOverride`、`AutoConfigURL`，不启动子进程、不受 PATH 影响；仅当 `/proc/registry` 不可用时回退到 `reg.exe`。
   - PowerShell 7 用 `Get-ItemProperty` 读取同一路径。
   - 解析规则：`ProxyEnable` 为 `1 / 0x1` 才启用；`ProxyServer` 支持 `http=host:port;https=host:port;ftp=...;socks=...` 与旧式纯 `host:port`；`socks` 只在没有 http/https 代理时作为 `all_proxy=socks5://...` 回退；`ProxyOverride` 的 `;` 分隔项去重后并入 `no_proxy`，`<local>` 无通用语义故跳过。
2. **会话刷新与显式覆盖**
   - 每次新开 Shell / 新启动 `pwsh` 都重新读取注册表，系统代理切换后新会话立即跟随。
   - 由同步写入的变量带 `SYSTEM_PROXY_SYNC=1` 标记；子 Shell 或从已同步终端启动的 `pwsh` 会识别标记，丢弃继承的旧值并按当前注册表重算；系统代理关闭时不再残留旧代理变量。
   - 首次同步前用户已显式设置的同名变量（如 `http_proxy=... bash`）优先保留，并自动补齐另一大小写。
   - 在已有会话中刷新：Git Bash 执行 `. ~/.system-proxy.sh`，MSYS2 执行 `. /etc/profile.d/zz-system-proxy.sh`，PowerShell 7 执行 `. $PROFILE.CurrentUserAllHosts`。
3. **PowerShell 7**
   - profile 代码块放在 `& { ... }` 子作用域内，不向会话泄漏辅助函数或变量；通过环境变量让外部命令（git、curl.exe、npm、pip 等）与 PowerShell 原生 `Invoke-WebRequest` / `Invoke-RestMethod`（.NET `HttpClient.DefaultProxy`）同时生效。
4. **VS Code**
   - VS Code 1.60+ 的 `http.proxySupport` 默认值为 `override`，`http.proxy` 未设置时编辑器网络栈（Chromium）自动使用系统代理。
   - 唯一需要清理的是 `terminal.integrated.env.windows` 里的代理键（`HTTP_PROXY`、`HTTPS_PROXY`、`FTP_PROXY`、`ALL_PROXY`、`NO_PROXY` 及小写），它们会在 Shell 启动前注入环境，覆盖系统的动态读取。
   - 脚本用内置的 JSONC 扫描器只改动该对象：保留其它环境变量与对象外全部内容（含注释、缩进、尾随逗号）；若清理后对象为空，则整项移除该顶层配置。用户显式写的顶层 `http.proxy` 不会被改动，只给出告警提示它会让 VS Code 不跟随系统代理。
5. **Git**
   - Git 读取 `http.proxy`（以及 `http.<url>.proxy`）与 `http_proxy` 等环境变量；实测不读取 `https.proxy` 配置键，因此受管块只写 `[http] proxy = <当前系统代理>`。
   - 取值顺序：系统 HTTPS 代理项 → HTTP 代理项 → 仅 SOCKS 时的 `all_proxy`（`socks5://...`）；系统代理关闭或没有可用代理时移除受管块、恢复直连。
   - 受管块使用 tag `git` 追加在 `~/.gitconfig` 末尾，保留用户原有配置。若用户在受管块之外显式配置了全局 `[http] proxy`，视为手动覆写：不改写用户配置、不写入受管块（已有受管块会在同步时移除），安装与状态检查给出 `[WARN]`；若配置的是 URL 级 `[http "<url>"] proxy`，只告警提示其优先级更高，仍维护全局受管块。
   - Shell 内 `git` 仍由同步出的环境变量动态跟随系统代理；`~/.gitconfig` 主要覆盖 cmd、资源管理器、编辑器 SCM 等没有代理变量的上下文。系统代理切换后重新运行本技能即可刷新该配置（`-Status` 会在漂移时返回 1）。
6. **GitHub**
   - GitHub SSH 不读取 HTTP 代理环境变量。同步时在 `~/.ssh/config` 末尾追加 tag 为 `github` 的受管块：
     ```
     Host github.com
         ProxyCommand "<connect.exe>" -H <host:port> %h %p
     ```
   - `connect.exe` 默认自动在 Git for Windows 的 `ucrt64\bin` / `mingw64\bin` 中查找，也可用 `-ConnectExe` 指定；块内路径统一转正斜杠并加引号（兼容含空格的 `Program Files`）。系统代理为 HTTP 时用 `-H`，仅 SOCKS 时用 `-S`；系统代理关闭或找不到 `connect.exe` 时不使用/不写入代理块。
   - 若在受管块之外已有作用于 `github.com` 的有效 `ProxyCommand` 或 `ProxyJump`（含 `Host *` 通配块，注释行不算），视为手动覆写：不接管、不写入受管块并给出 `[WARN]`；没有手动配置时直接追加 `Host github.com` 块，不修改用户已有的 `Host github.com`（User / IdentityFile 等由 OpenSSH 合并生效）。
   - GitHub 的 HTTPS 远程（`https://github.com/...`）由上面的 Git `http.proxy` 覆盖；GitHub API / `gh` 在已同步终端中继承 `HTTPS_PROXY`。
7. **受管代码块**
   - 启动文件、PowerShell profile、`~/.gitconfig` 与 `~/.ssh/config` 使用 `# >>> sync-terminal-proxy: <tag> >>>` … `# <<< sync-terminal-proxy: <tag> <<<` 包裹（tag：`git-bash`、`msys2`、`powershell`、`git`、`github`），重复安装只原位替换该块；卸载只移除该块，保留用户原有内容。
   - 旧式未托管的加载行（如之前手写的一行 source）会被识别：文件只有代理内容时迁移为受管块；文件还含其它用户内容时保持原样并在状态中视为已加载。
8. **MSYS2 根目录探测**
   - 未指定 `-Msys2Root` 且未指定 `-SkipMsys2` 时，按 `C:\msys64` → `D:\msys64` 顺序取第一个存在的目录；也可用 `-Msys2SearchRoots` 自定义候选及顺序。
   - 候选都不存在时输出 `[ERROR] MSYS2: 未找到 MSYS2 安装目录（已依次检查 …）` 并计入错误：其它目标继续处理，但安装 / 状态检查 / 卸载最终退出码为 1。需用 `-Msys2Root <dir>` 指定安装位置，或用 `-SkipMsys2` 明确跳过。
   - 显式 `-Msys2Root` 指向不存在的目录时仍按跳过处理（`[SKIP] MSYS2 (未找到 …)`）。

## 标准流程

命令均在 PowerShell 中执行，建议先预演再安装：

```powershell
# 1) 预演：只打印将写入/跳过/告警的内容，不改任何文件
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\scripts\sync_terminal_proxy.ps1" -DryRun

# 2) 安装 / 同步（幂等，可反复执行；修改前自动备份）
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\scripts\sync_terminal_proxy.ps1"

# 3) 只读状态检查：全部同步退出 0，存在漂移退出 1
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\scripts\sync_terminal_proxy.ps1" -Status

# 4) 卸载受管内容（可先加 -DryRun 预演）
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\scripts\sync_terminal_proxy.ps1" -Uninstall
```

安装后再验证本机：

```powershell
# 技能自测（纯内存断言 + 临时沙箱，不改真实配置）
powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR\tests\run-tests.ps1"
# 期望输出：ALL TESTS PASSED
```

新开终端后，可分别检查：

```powershell
pwsh -NoProfile -Command '$env:http_proxy; $env:https_proxy; $env:SYSTEM_PROXY_SYNC'
```

Git Bash / MSYS2 中执行 `env | grep -i proxy`；PowerShell 7 中 `Invoke-WebRequest https://www.gstatic.com/generate_204` 返回 204；VS Code 集成终端里 `env | grep -i proxy`（PowerShell 为 `Get-ChildItem Env: | ? Name -match proxy`）应显示当前系统代理。

Git / GitHub 验证（新开终端或直接执行）：

```powershell
git config --global --get http.proxy              # 应等于当前系统代理
ssh -G github.com | Select-String -Pattern '^proxycommand '   # 应显示 connect.exe ... %h %p
```

## 参数

| 参数 | 说明 |
| --- | --- |
| `-DryRun` | 只打印动作，不写文件、不备份、不删除；可与安装/卸载组合 |
| `-Status` | 只读检查，输出 `[OK]` / `[DRIFT]` / `[SKIP]` / `[WARN]`；全同步退出 0，有漂移退出 1 |
| `-Uninstall` | 移除受管代码块、本技能写入的 Shell 同步脚本与 PowerShell 受管块，并移除 `~/.gitconfig`、`~/.ssh/config` 受管块 |
| `-UserHome <dir>` | 覆盖用户主目录（默认 `$env:USERPROFILE`），同时影响 `~/.bashrc`、`~/.gitconfig`、`~/.ssh/config` |
| `-Msys2Root <dir>` | 覆盖 MSYS2 根目录；未指定时按 `C:\msys64` → `D:\msys64` 顺序自动探测，都找不到时输出 `[ERROR]` 并以退出码 1 结束（可用 `-SkipMsys2` 跳过）；显式指定的目录不存在时自动跳过 |
| `-Msys2SearchRoots <dir[]>` | 自动探测的候选根目录列表，默认 `C:\msys64`、`D:\msys64`，按顺序取第一个存在的目录 |
| `-PowerShellProfile <file>` | 覆盖 PowerShell 7 profile 路径（默认 `<Documents>\PowerShell\profile.ps1`） |
| `-VsCodeUserDir <dir>` | 覆盖 VS Code 用户配置目录（默认 `%APPDATA%\Code\User`） |
| `-ConnectExe <file>` | 覆盖 GitHub SSH 代理使用的 `connect.exe` 路径（默认自动查找 Git for Windows） |
| `-SkipMsys2` / `-SkipVsCode` / `-SkipGit` / `-SkipGitHub` | 显式跳过对应目标 |

`-Status` 与 `-Uninstall` 互斥，同时给出退出 2。

## 输出约定与退出码

- 行前缀：`[OK]`（已最新）、`[UPDATE]`（已写入）、`[DRY-RUN]`（预演）、`[DRIFT]`（状态检查发现需同步）、`[REMOVE]` / `[RESTORE]`（卸载）、`[SKIP]`（目标不适用或被跳过）、`[WARN]`（如显式 `http.proxy` 或不认识的旧文件）、`[ERROR]`（如未指定 `-Msys2Root` 时默认探测不到 MSYS2，其它目标继续处理）、`[FATAL]`（异常）。
- 退出码：安装成功 `0`、存在错误或异常 `1`；状态检查全同步 `0`、存在漂移或错误 `1`、参数冲突 `2`；卸载成功 `0`、存在错误或异常 `1`。
- 结尾汇总行固定包含 `更新 N 项，已是最新 M 项，跳过 K 项，警告 W 项，错误 E 项`（安装）、`状态: A 项已同步，B 项需要同步，C 项跳过，D 项警告，E 项错误`（状态检查）或 `移除/还原 …，无需改动 …，跳过 …，警告 …，错误 …`（卸载），便于脚本解析与幂等断言（二次安装输出 `更新 0 项`）。

## 备份与回滚

- 安装/同步真正改动已有文件前，会先备份到 `%USERPROFILE%\.sync-terminal-proxy\backup\<yyyyMMdd-HHmmss>\<路径扁平化文件名>`；未修改文件或预演时不创建备份目录。输出末尾会打印 `备份目录: ...`。
- `-Uninstall` 会删除本技能生成的 `~/.system-proxy.sh`、MSYS2 `zz-system-proxy.sh`，并从启动文件/profile 中剥离受管块；随后剥离 `~/.gitconfig` 的 `git` 受管块与 `~/.ssh/config` 的 `github` 受管块；剥离后为空的文件一并删除（保留 `.ssh` 目录），其余内容保留。
- `-Uninstall` **不会**自动把被清理的 VS Code `terminal.integrated.env.windows` 代理键写回（旧值往往是过期硬编码）；如需恢复，从备份目录复制对应 `settings.json` 即可。

## 边界与限制

- 仅支持 Windows。Git Bash / MSYS2 脚本依赖其自带的 `/proc/registry` 与 `/usr/bin/{od,tr,awk,sed}`；极端环境下回退到 `/c/WINDOWS/system32/reg.exe`（可用 `SYSTEM_PROXY_REG` 覆盖路径）。
- PAC（`AutoConfigURL`）无法直接翻译成环境变量，Shell 与 PowerShell 仅导出 `SYSTEM_PROXY_PAC` 供参考；Git / GitHub 受管块只取显式 `ProxyServer`，配置 PAC 时不会生成代理块（需手动配置或使用支持 PAC 的客户端）；需要 PAC 解析的工具请使用支持 PAC 的代理客户端或手动配置。
- 已经打开的旧终端、旧 `pwsh` 会话不会自动改变环境变量，需新开或按上文手动重新 source；VS Code 中已打开的旧集成终端需重开。
- **Git / GitHub 的受管块是同步时的快照**：与 Shell 每次启动读注册表不同，Git 与 SSH 不会执行启动脚本，因此切换系统代理端口或关闭系统代理后，需要重新运行一次本技能来刷新（`-Status` 会报告 `[DRIFT]`）；重新同步也会在关闭系统代理时移除受管块。已打开的 SSH 连接不受影响。
- Git 全局 `http.proxy` 只写一份代理：系统分别配置 HTTP 与 HTTPS 代理时优先使用 HTTPS 项（Git 远程绝大多数是 HTTPS），Shell 内仍分别保留 `http_proxy` / `https_proxy`。系统代理的 `ProxyOverride` 不写入 Git 配置（Git 无对应配置键，Shell 内由 `no_proxy` 处理）。
- `~/.ssh/config` 只管理 `Host github.com` 的代理，不处理自定义 Host 别名（如 `Host gh`）或 GitHub Enterprise；若用户已手动配置作用于 `github.com` 的 `ProxyCommand` / `ProxyJump`，本技能保留手动配置并告警，不接管。`connect.exe` 依赖 Git for Windows 自带版本，找不到时 GitHub 目标记为跳过。
- PowerShell 7 在 Windows 上环境变量名大小写不敏感，同一变量只保留一份存储名；`$env:HTTP_PROXY` 与 `$env:http_proxy` 读取结果一致，子进程通过 Win32 大小写不敏感查找或由 Shell 启动脚本再次导出两份。
- VS Code 的 JSONC 清理范围仅限顶层 `terminal.integrated.env.windows` 对象内的代理键；该对象内部若有注释会在重建时被移除（对象外内容保持不变）。若用户显式配置了 `http.proxy`，脚本只告警不修改，需用户自行清空后才能完全跟随系统代理。
- MSYS2 位于受保护目录时写入 `etc\` 可能需要管理员权限；默认候选 `C:\msys64`、`D:\msys64` 普通用户通常可写。MSYS2 装在其它盘符或自定义目录时用 `-Msys2Root` 指定，否则默认探测失败会报 `[ERROR]`（不会静默跳过）。
- 本技能不修改系统级 WinHTTP 代理（`netsh winhttp`），只跟随用户级 WinINET 系统代理设置。
