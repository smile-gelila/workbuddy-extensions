---
name: sync-terminal-proxy
version: 1.0.0
display_name: 同步终端代理
display_name_en: Sync Terminal Proxy
description: "把 Windows 系统代理（WinINET 用户级设置）同步到 Git Bash、MSYS2、PowerShell 7 与 VS Code：安装后各终端每次启动自动读取注册表，导出 http_proxy / https_proxy / ftp_proxy / all_proxy / no_proxy 并标记 SYSTEM_PROXY_SYNC，子会话自动刷新，系统代理关闭时清理陈旧变量；同时清理 VS Code settings.json（含 profiles）里硬编码的 terminal.integrated.env.windows 代理键，让 VS Code 与其集成终端都跟随系统代理。支持预演（-DryRun）、只读状态检查（-Status）、卸载（-Uninstall）与修改前自动备份。当用户提到同步系统代理到终端、让 Git Bash / MSYS2 走系统代理、PowerShell 7 的 Invoke-WebRequest 或 git/curl 不走代理、切换代理端口后终端环境变量还是旧的、VS Code 终端代理被 terminal.integrated.env.windows 写死、清理环境里的 HTTP_PROXY/HTTPS_PROXY/NO_PROXY 等时使用。"
description_en: "Synchronize the Windows per-user system proxy (WinINET Internet Settings) into Git Bash, MSYS2, PowerShell 7 and VS Code. Installed shells read the registry on every start, export http_proxy/https_proxy/ftp_proxy/all_proxy/no_proxy marked with SYSTEM_PROXY_SYNC so child sessions refresh automatically and stale values are cleared when the proxy is disabled; VS Code settings.json and profile settings have hardcoded terminal.integrated.env.windows proxy keys removed so the editor and its integrated terminals follow the system proxy. Supports dry-run, read-only status check, uninstall and automatic backups before modifying files. Use when the user asks to sync the system proxy into terminals, fix Git Bash/MSYS2/PowerShell 7 proxy variables or stale proxy ports, or clean hardcoded VS Code terminal proxy settings."
examples_zh:
  - "把 Windows 系统代理同步到 Git Bash、MSYS2、PowerShell 7 和 VS Code"
  - "先预演一下，看看同步终端代理会改哪些文件"
  - "检查一下这四个工具的代理同步状态，切换代理端口后新开的终端有没有跟上"
  - "卸载终端代理同步，保留我原来 PowerShell profile 里的其他内容"
examples_en:
  - "Sync the Windows system proxy into Git Bash, MSYS2, PowerShell 7 and VS Code"
  - "Dry-run the terminal proxy sync and show me which files would change"
  - "Check whether the four tools follow the system proxy after I switched ports"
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
- VS Code 的 `terminal.integrated.env.windows` 常被写成硬编码的 `socks5://127.0.0.1:11000`，系统代理换端口后集成终端仍停在旧值。

本技能把这四个目标统一到同一份系统代理真相源，并在每次新会话启动时重新读取注册表。

## 覆盖范围

| 目标 | 写入位置 | 生效方式 |
| --- | --- | --- |
| Git Bash | `~/.system-proxy.sh`；`~/.bash_profile`、`~/.bashrc` 中的受管加载块 | 登录 Shell 与非登录交互 Shell 启动时读取注册表 |
| MSYS2 | `<Msys2Root>/etc/profile.d/zz-system-proxy.sh`；`<Msys2Root>/etc/bash.bashrc` 中的受管加载块 | `/etc/profile`（登录）与 `/etc/bash.bashrc`（交互式非登录 / 子 Shell 刷新） |
| PowerShell 7 | `<Documents>/PowerShell/profile.ps1`（`$PROFILE.CurrentUserAllHosts`） | 每个 `pwsh` 进程加载 profile 时同步环境变量 |
| VS Code | `%APPDATA%\Code\User\settings.json` 及 `profiles\*\settings.json` | 清理硬编码的终端代理键；VS Code 自身网络走 Chromium 系统代理设置 |

导出的变量：`http_proxy`、`https_proxy`、`ftp_proxy`、`all_proxy`、`no_proxy` 及其大写形式（Windows 环境变量大小写不敏感，PowerShell 7 中实际只存一份名字，读取任一大小写都能取到）。

## 何时使用

- 要求把 Windows 系统代理同步到 Git Bash、MSYS2、PowerShell 7、VS Code 的一个或多个。
- 切换代理软件 / 端口后，新开的终端仍沿用旧代理，或关闭系统代理后终端仍然走旧代理。
- VS Code 的 `settings.json` 存在 `terminal.integrated.env.windows` 代理键覆盖项，想安全清理又不想破坏注释与其它配置。
- 需要预演（`-DryRun`）、只读状态检查（`-Status`）或可回滚的卸载（`-Uninstall`）。

不适用：修改系统代理本身；Windows PowerShell 5.1、cmd、WSL 的代理配置；把 PAC 自动翻译成环境变量（Shell 仅保留 `SYSTEM_PROXY_PAC` 供参考）；修改用户在 PowerShell profile 里的其它自定义逻辑。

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
5. **受管代码块**
   - 启动文件与 PowerShell profile 使用 `# >>> sync-terminal-proxy: <tag> >>>` … `# <<< sync-terminal-proxy: <tag> <<<` 包裹，重复安装只原位替换该块；卸载只移除该块，保留用户原有内容。
   - 旧式未托管的加载行（如之前手写的一行 source）会被识别：文件只有代理内容时迁移为受管块；文件还含其它用户内容时保持原样并在状态中视为已加载。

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

## 参数

| 参数 | 说明 |
| --- | --- |
| `-DryRun` | 只打印动作，不写文件、不备份、不删除；可与安装/卸载组合 |
| `-Status` | 只读检查，输出 `[OK]` / `[DRIFT]` / `[SKIP]` / `[WARN]`；全同步退出 0，有漂移退出 1 |
| `-Uninstall` | 移除受管代码块、本技能写入的 Shell 同步脚本与 PowerShell 受管块 |
| `-UserHome <dir>` | 覆盖用户主目录（默认 `$env:USERPROFILE`） |
| `-Msys2Root <dir>` | 覆盖 MSYS2 根目录（默认 `C:\msys64`）；目录不存在时自动跳过 |
| `-PowerShellProfile <file>` | 覆盖 PowerShell 7 profile 路径（默认 `<Documents>\PowerShell\profile.ps1`） |
| `-VsCodeUserDir <dir>` | 覆盖 VS Code 用户配置目录（默认 `%APPDATA%\Code\User`） |
| `-SkipMsys2` / `-SkipVsCode` | 显式跳过对应目标 |

`-Status` 与 `-Uninstall` 互斥，同时给出退出 2。

## 输出约定与退出码

- 行前缀：`[OK]`（已最新）、`[UPDATE]`（已写入）、`[DRY-RUN]`（预演）、`[DRIFT]`（状态检查发现需同步）、`[REMOVE]` / `[RESTORE]`（卸载）、`[SKIP]`（目标不适用或被跳过）、`[WARN]`（如显式 `http.proxy` 或不认识的旧文件）、`[FATAL]`（异常）。
- 退出码：安装成功 `0`、异常 `1`；状态检查全同步 `0`、存在漂移 `1`、参数冲突 `2`；卸载成功 `0`。
- 结尾汇总行固定包含 `更新 N 项，已是最新 M 项，跳过 K 项，警告 W 项`（安装）或 `状态: A 项已同步，B 项需要同步…`（状态检查），便于脚本解析与幂等断言（二次安装输出 `更新 0 项`）。

## 备份与回滚

- 安装/同步真正改动已有文件前，会先备份到 `%USERPROFILE%\.sync-terminal-proxy\backup\<yyyyMMdd-HHmmss>\<路径扁平化文件名>`；未修改文件或预演时不创建备份目录。输出末尾会打印 `备份目录: ...`。
- `-Uninstall` 会删除本技能生成的 `~/.system-proxy.sh`、MSYS2 `zz-system-proxy.sh`，并从启动文件/profile 中剥离受管块；剥离后为空的文件一并删除，其余内容保留。
- `-Uninstall` **不会**自动把被清理的 VS Code `terminal.integrated.env.windows` 代理键写回（旧值往往是过期硬编码）；如需恢复，从备份目录复制对应 `settings.json` 即可。

## 边界与限制

- 仅支持 Windows。Git Bash / MSYS2 脚本依赖其自带的 `/proc/registry` 与 `/usr/bin/{od,tr,awk,sed}`；极端环境下回退到 `/c/WINDOWS/system32/reg.exe`（可用 `SYSTEM_PROXY_REG` 覆盖路径）。
- PAC（`AutoConfigURL`）无法直接翻译成环境变量，Shell 与 PowerShell 仅导出 `SYSTEM_PROXY_PAC` 供参考；需要 PAC 解析的工具请使用支持 PAC 的代理客户端或手动配置。
- 已经打开的旧终端、旧 `pwsh` 会话不会自动改变环境变量，需新开或按上文手动重新 source；VS Code 中已打开的旧集成终端需重开。
- PowerShell 7 在 Windows 上环境变量名大小写不敏感，同一变量只保留一份存储名；`$env:HTTP_PROXY` 与 `$env:http_proxy` 读取结果一致，子进程通过 Win32 大小写不敏感查找或由 Shell 启动脚本再次导出两份。
- VS Code 的 JSONC 清理范围仅限顶层 `terminal.integrated.env.windows` 对象内的代理键；该对象内部若有注释会在重建时被移除（对象外内容保持不变）。若用户显式配置了 `http.proxy`，脚本只告警不修改，需用户自行清空后才能完全跟随系统代理。
- MSYS2 位于受保护目录时写入 `etc\` 可能需要管理员权限；默认 `C:\msys64` 普通用户可写。
- 本技能不修改系统级 WinHTTP 代理（`netsh winhttp`），只跟随用户级 WinINET 系统代理设置。
