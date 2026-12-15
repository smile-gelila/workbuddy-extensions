---
description: Git 提交惯例，当执行命令 git commit 时。
alwaysApply: false
enabled: true
---

# Git 提交惯例

满足仓库 commitlint 或 conventional commits 规范的同时，本文档作为 `git commit` 惯例的补充。

## 提交消息的文字语言

- 使用用户指定语言。
- 参考最近三次提交消息的主要语言。
- 默认使用英文。

## 修改点拆分的粒度

- 拆分修改点：将相关的更改分组到一个提交中，理想情况下是单个逻辑单元更改，而不是不相关编辑的混合。比如新增了一个业务功能。
- 分批提交分组：根据拆分分组的依赖关系，依次提交每一个分组。比如新增了两个业务功能 A 与 B ，其中 B 逻辑依赖于 A ，则依次提交 A 和 B。

