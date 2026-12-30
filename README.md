# WorkBuddy Extensions

简体中文 | [English](README_EN.md)

WorkBuddy / CodeBuddy 扩展合集（同时兼容遵循 SKILLS 规范的 AI Agent），目前包含 **3 个技能**。

所有技能源码统一保存在本 Git 仓库中，通过 NTFS 目录链接挂载到本地技能目录，使「开发与编辑」和「客户端加载使用」始终指向同一份文件，天然支持 diff、提交与版本回溯。

## 快速开始

### 1. 链接技能

将仓库中的技能挂载到本地技能目录（默认 `~/.workbuddy/skills`）：

```bash
# 先预演：仅打印变更计划，不修改任何文件
python link-skill-repository/scripts/link_skills.py --dry-run

# 确认无误后全量链接
python link-skill-repository/scripts/link_skills.py
```

### 2. 验证链接状态

```bash
# 预演技能链接状态，确认本地与仓库一致
python link-skill-repository/scripts/link_skills.py --dry-run
```

## 扩展合集

| 类型 | 名称 | 运行平台 | 文档 |
| --- | --- | --- | --- |
| 技能 | 链接技能仓库（Link Skill Repository） | Windows（NTFS）；其他平台回退符号链接 | [SKILL.md](link-skill-repository/SKILL.md) |
| 技能 | AI 模型用量（AI Model Usage） | 跨平台（需 Edge/Chrome，登录需桌面会话） | [SKILL.md](ai-model-usage/SKILL.md) |
| 技能 | 商业财经简报（Business & Finance Brief） | 跨平台 | [SKILL.md](business-finance-brief/SKILL.md) |

## 目录结构

```text
.
├── .gitignore                   # Git 忽略规则
├── README.md                    # 项目说明（简体中文，本文件）
├── README_EN.md                 # 项目说明（英文）
├── ai-model-usage/              # AI 模型用量与余额查询技能
├── business-finance-brief/      # 商业财经简报生成技能
└── link-skill-repository/       # 本地技能目录链接同步技能
```

