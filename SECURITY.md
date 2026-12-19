# 安全策略

本仓库是个人维护的 WorkBuddy / CodeBuddy 扩展集合，只维护最新代码，不提供按版本号划分的长期支持分支。安全问题的报告方式与处理边界如下。

## 支持范围

| 范围 | 是否提供安全修复 |
| --- | --- |
| `main` 分支最新提交 | ✅ |
| 历史提交、fork 或二次分发版本 | ❌（请先在最新提交上复测） |
| 第三方依赖（如 `evernote3`、`thrift`）及 WorkBuddy / CodeBuddy 客户端本身 | 由各自上游维护方负责 |

各技能在 `SKILL.md` frontmatter 中用 `version` 标注自身版本；旧版本号不代表仍在接受安全更新。

## 报告漏洞

- 首选渠道：在本仓库的 GitHub 页面进入 **Security → Advisories → Report a vulnerability** 私密提交（需仓库已开启 Private vulnerability reporting）。若看不到入口，可在公开 issue 中仅说明「需要私密联系渠道」，不要公开细节。
- 报告中请包含：受影响的文件或技能、问题影响与威胁模型、最小化复现步骤、你的修复建议（可选）。
- 请勿在公开 issue、PR、讨论或截图中包含真实的 `apiKey`、印象笔记 Developer Token、账号信息，或含密钥的配置文件全文。
- 若不慎提交了密钥：立即轮换或吊销对应凭据，再清理 Git 历史；只删除当前文件无法消除泄漏。

本仓库由个人利用业余时间维护，不承诺 SLA。安全问题确认后会在 `main` 的最新提交中修复，并在征得报告者同意后致谢。

## 安全边界

以下位置会接触敏感数据或执行本地操作，排查与报告时请重点关注：

- **模型配置与密钥**：`sync-model-config` 会把含明文 `apiKey` 的 `wordbuddy-models.json` 放在 OneDrive，并在 `%USERPROFILE%\.workbuddy\sync\backup\` 下保留同内容备份。这些文件与备份都不应提交到仓库，也不应出现在报告中。将配置放进云盘、由 S4U 计划任务定时自愈属于文档写明的预期设计。
- **印象笔记 Token**：`reset-yinxiangbiji-updatedtime` 使用的 Developer Token 是账户全权限凭据，保存在本机配置中，不得打印、写入日志或提交。
- **本地链接与计划任务**：`junction-skill-repository` 会创建和移除本机的目录联接，`sync-model-config` 会注册和注销计划任务。涉及误删、越权或提权的问题属于本仓库范围。
- **提交钩子加载配置**：`git-commitlint` 会把仓库根 `.commitlintrc` 当作 shell 文件加载。处理不受信任的仓库时，可在 `~/.commitlintrc` 中设置 `CL_ALLOW_REPO_CONFIG=0` 关闭仓库级配置加载。
- **报告类技能的产物与同步**：报告脚本在本地把数据与模板生成为单文件 HTML；「同步资料库」由显式调用的脚本借助 WorkBuddy 自带的 `import_html.py` 上传或覆盖同名节点，请只同步确认可存入资料库的内容。
- **平台登录态与本地浏览器**：`ai-model-balance` 用 `playwright-core` 驱动本机 Edge / Chrome，登录态（Cookie、localStorage）保存在本机 `~/.ai-model-balance/browser-profile`（可用 `AI_MODEL_BALANCE_HOME` 更改），唯一依赖 `playwright-core` 在缺失时自动装到 `~/.ai-model-balance/deps`；技能只做只读查询与 `logout` 时的 Cookie 清理，不上传登录态、不代填账号密码。把技能目录的 `scripts/` 替换成不可信版本等于交出对已登录平台账户的读取权限，只应从本仓库运行。

## 不在范围内

- WorkBuddy / CodeBuddy 客户端、OneDrive 同步服务或第三方依赖自身的漏洞，请报告给对应维护方。
- 文档已说明的预期行为（例如 `models.json` 以明文存放、应用改写配置后守护任务在 3 分钟内自愈）。
- 需要本机已具备管理员权限或同账号权限才能触发、且未给出具体威胁模型的问题。
