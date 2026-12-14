---
name: reset-yinxiangbiji-updatedtime
version: 1.0.0
display_name: 重置印象笔记更新时间
display_name_en: Reset Yinxiang Biji Updated Time
description: "扫描印象笔记账户，找出「更新时间 ≠ 创建时间」的笔记并生成清单，经用户确认后可批量把 updated 改写为 created，逐条记录改前值支持一键回滚。用于批量导入/迁移/多端同步把笔记修改时间刷成导入时刻、导致列表排序与时间线失真的场景。当用户提到重置印象笔记更新时间、印象笔记更新时间不等于创建时间、批量修改印象笔记的更新时间、把 updated 改成 created、修正笔记时间戳、笔记按时间排序乱了、回滚时间戳修改时使用。"
description_en: "Scan a Yinxiang Biji (Chinese Evernote) account for notes whose updated timestamp differs from their created timestamp, produce an inventory, and after explicit confirmation rewrite updated to created in batch, logging every previous value for one-command rollback. Use when imports, migrations or multi-device sync have overwritten note modification times and broken list ordering or timelines."
agent_created: true
---

# 重置印象笔记更新时间

## 用途

把账户里「更新时间 ≠ 创建时间」的笔记找出来，并按需把 `updated` 改写为 `created`。典型诱因：批量导入、迁移、多端同步把一批笔记的修改时间统一刷成了导入那一刻，导致笔记列表排序混乱、时间线失真。

## 何时使用

- 用户要求「找出印象笔记里更新时间不等于创建时间的笔记」
- 用户要求「批量修改这些笔记的更新时间 / 把 updated 改成 created / 修正笔记时间戳」
- 用户抱怨「印象笔记列表按时间排序乱了」「导入后时间全变成今天了」
- 用户要求回滚上一次的时间戳修改

不适用：改正文、标题、标签、笔记本归属、附件。这些都不属于本技能范围。

## 核心机制（必读，否则会改错）

`Note.updated` 在数据模型里是**客户端可写**字段（官方定义："the user-modifiable modification time on the note"），但 `NoteStore.updateNote` 只在提交的 `Note` 对象里**显式带上 `updated`** 时才会保留该值；未显式带上就会被刷成当前时间。

要真正写入指定值，必须满足三条：

1. 在提交的 `Note` 对象里**显式带上 `updated`**（毫秒时间戳），服务端才会保留它
2. `guid` 与 `title` 必填
3. `content`、`resources` 必须**留空（unset）**——留空表示"不修改"，正文与附件一个字节都不会动，也不会触发图片重压

改完 `updateSequenceNum` 会 +1，笔记会正常重新同步到各客户端；`created` 不受影响。

## 环境准备

1. 依赖：`python -m pip install -r scripts/requirements.txt`（装 `evernote3` 与 `thrift`）
2. 取 Token：打开 `https://app.yinxiang.com/api/DeveloperToken.action` → Create a developer token → 复制 `S=sX:U=...` 那串
3. 存 Token：`python scripts/notes_time.py token --set "<TOKEN>"`
   - 写入 `%APPDATA%\YinxiangTools\config.json`，之后免输入；也支持环境变量 `YX_TOKEN`
4. 自检：`python scripts/notes_time.py status`（连通性自检，打印账号、email、shard、笔记本数、笔记总数）
   - 默认连接生产域名 `app.yinxiang.com`；设 `YX_SANDBOX=1` 切换到 `sandbox.yinxiang.com`，或用 `YX_SERVICE_HOST=<域名>` 显式覆盖

## 标准流程

### 1. 只读扫描

```
python scripts/notes_time.py scan
```

产出 `out/summary.json`、`out/updated_ne_created.csv`、`out/notes_meta.jsonl`。

把统计报给用户：笔记总数、created=updated 的条数、updated>created 的条数、updated<created 的条数、两个方向的差值分布、两个方向各自的笔记本差异排名、创建时间范围。**此步绝不写库。**

### 2. 缩小范围（按需）

用 `--min-delta-days` 卡阈值（如只处理差 1 天以上的，避开"新建后顺手改了几个字"的正常笔记）、`--notebook` 限定笔记本、`--limit` 限量试水。

### 3. 预演

```
python scripts/notes_time.py apply --min-delta-days 1
```

逐条打印「标题：updated A → B」，不写库。把这段输出交给用户确认。

### 4. 写回

得到用户明确同意后追加 `--apply`。脚本逐条写 `out/rollback_<时间戳>.csv`，任何一条服务端返回值与目标不符就**立即中止**后续写入。

### 5. 复核

再跑一次 `scan`，确认目标笔记 `updated == created`、残留为 0。

### 6. 回滚（可选）

```
python scripts/notes_time.py rollback --log out/rollback_xxx.csv          # 预演
python scripts/notes_time.py rollback --log out/rollback_xxx.csv --apply  # 恢复
```

## 硬性规则

- 写操作前必须先 `scan` + 预演，并把清单交用户确认；不允许直接 `--apply`
- 只改 `updated`，不得改动正文、附件、标签、笔记本归属
- 每次写回必须生成回滚 CSV，并在回复里给出路径
- 服务端返回的 `updated` 与目标值不一致 → 立即停止，不重试、不继续后续条目
- 遇 `RATE_LIMIT_REACHED` 按服务端返回的 `rateLimitDuration` 等待，不要连续猛打
- 未获用户同意不处理 `updated < created` 的条目（通常是客户端时钟偏差，属另一类问题）
- Token 是账户全权限凭据：不打印、不写进仓库、不提交

## 命令速查

| 命令 | 作用 |
|---|---|
| `status` | 连通性自检：账号、email、shard、笔记本数、笔记总数 |
| `scan` | 只读扫描，出清单与统计 |
| `apply` | 预演（默认）/ 写回（`--apply`） |
| `rollback` | 按回滚日志恢复原值 |
| `token` | 查看或写入 Token 配置 |

## 排错

| 现象 | 处理 |
|---|---|
| `INVALID_AUTH` / `AUTH_EXPIRED` | Token 失效，重新生成并 `token --set` |
| `PERMISSION_DENIED` | Token 权限不足，需完整访问权限 |
| 连不上 `app.yinxiang.com` | 检查网络/代理；确认是**印象笔记**账号，国际版 Evernote 的域名不同 |
| `ModuleNotFoundError: oauth2` | 不要导入 `evernote.api.client`，本技能直接用 Thrift 存根 |
| 标题为空导致 updateNote 失败 | 脚本会回查完整标题；仍为空则记 ERROR 跳过，不影响其余条目 |

## 文件

- `scripts/yx_client.py` — EDAM 连接、重试、快照式分页、鉴权异常封装
- `scripts/notes_time.py` — CLI 入口
- `scripts/requirements.txt` — 依赖及上界（`evernote3>=1.25,<1.26`、`thrift>=0.9.3,<0.17`）
- `references/edam-api.md` — 端点、字段语义、错误码、限流细节

### `out/` 运行产物（敏感，勿分发）

`out/` 下的文件由 `scan` / `apply` / `rollback` 在本地生成，已被 `.gitignore` 忽略；其中含有笔记标题、GUID、笔记本名、时间戳和账户名等敏感信息，**仅保存在本地，不要随技能目录分发或提交**。本目录随附的 `out/` 文件均为脱敏样例，仅用于演示字段结构。

| 产物 | 说明 |
|---|---|
| `out/notes_meta.jsonl` | 全量笔记元数据快照：guid / title / notebook / created / updated / usn |
| `out/updated_ne_created.csv` | 差异清单（`updated != created`），apply 的输入 |
| `out/summary.json` | 统计：总数、两方向计数与差值分布、分方向笔记本排名、创建时间范围 |
| `out/rollback_<毫秒时间戳>.csv` | 每次写回的逐条回滚快照，独占创建、不覆盖旧日志 |
| `out/rollback_applied.jsonl` | 回滚审计文件，含 `已回滚` 标记，保证回滚幂等 |

### CSV 字段字典

`updated_ne_created.csv`（差异清单）：

| 列 | 含义 |
|---|---|
| `guid` | 笔记唯一标识，updateNote 的必填主键 |
| `title` | 笔记标题，updateNote 必填 |
| `notebook` | 笔记本名（来自 listNotebooks 的 guid → name 映射） |
| `created` / `updated` | 可读时间（UTC，`YYYY-MM-DD HH:MM:SS`），仅供人看 |
| `created_ms` / `updated_ms` | 对应的 int64 毫秒时间戳，写回与计算一律以此为准 |
| `delta_seconds` | `updated - created`，单位秒；正为 updated>created，负为反向 |
| `direction` | `updated>created` 或 `updated<created` |
| `usn` | 扫描时的 `updateSequenceNum`（服务端事务序号） |

`rollback_*.csv`（回滚快照）：

| 列 | 含义 |
|---|---|
| `guid` / `title` | 笔记标识与标题；标题为空时脚本会用 getNote 回查补全 |
| `updated_before` / `updated_before_ms` | **写回前实测**的 updated（getNote 读取），回滚要恢复的目标原值；毫秒列优先 |
| `target` / `target_ms` | 本次写回的目标值（通常等于 created），用于核对 |
| `status` | `OK` / `MISMATCH` / `ERROR` / `AUTH_ABORT`；只有 OK/MISMATCH 可回滚 |
| `updated_returned` | 服务端 updateNote 返回的 updated（可读时间）；ERROR 行留空 |
| `usn_after` | 写回后服务端返回的 `updateSequenceNum` |
| `error` | 错误信息（仅 ERROR/AUTH_ABORT 行填写），不污染时间戳列 |

> 回滚可靠性：`updated_before_ms` 来自写回瞬间的 getNote 实测值，而不是扫描时的 `updated_ms`；因此扫描与写回之间若有他人改动笔记，回滚恢复的是 apply 前的真实值，不会覆盖更新的修改。`created_ms <= 0` 的条目一律跳过，绝不把 updated 写成 epoch 0。写回或回滚遇鉴权类错误（INVALID_AUTH/AUTH_EXPIRED/PERMISSION_DENIED）立即全局中止并提示根因。
