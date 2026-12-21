---
name: reset-yinxiangbiji-updatedtime
version: 1.1.0
display_name: 重置印象笔记更新时间
display_name_en: Reset Yinxiang Biji Updated Time
description: "扫描印象笔记账户，找出「更新时间 ≠ 创建时间」的笔记并生成只读清单与统计；经用户确认后批量把 updated 改写为 created，逐条记录写回前实测值并支持一键回滚。用于批量导入、迁移、多端同步把笔记修改时间刷成导入时刻，导致列表排序混乱、时间线失真的场景。当用户提到重置印象笔记更新时间、印象笔记更新时间不等于创建时间、批量修改印象笔记的更新时间、把 updated 改成 created、修正笔记时间戳、笔记按时间排序乱了、印象笔记导入后时间全变成今天了、回滚时间戳修改时使用。"
description_en: "Scan a Yinxiang Biji (Chinese Evernote) account for notes whose updated timestamp differs from their created timestamp, produce a read-only inventory and statistics, and after explicit confirmation rewrite updated to created in batch, snapshotting each pre-write value for one-command rollback. Use when imports, migrations or multi-device sync have overwritten note modification times and broken list ordering or timelines."
examples_zh:
  - "扫描我的印象笔记，看看哪些笔记的更新时间不等于创建时间"
  - "把导入后被刷成今天的笔记更新时间改回创建时间，先给我看清单"
  - "回滚上一次的时间戳修改"
examples_en:
  - "Scan my Yinxiang Biji notes whose updated time differs from created time"
  - "Preview resetting the updated timestamp back to created for imported notes"
  - "Roll back the last timestamp change"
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

改完 `updateSequenceNum` 会 +1，笔记会正常重新同步到各客户端；`created` 不受影响。脚本以 50ms 容差核对服务端返回值：超过即视为未保留并**中止后续写入**。

## 环境准备

> 以下命令均在技能根目录（本文件所在目录）下执行。

1. 依赖：`python -m pip install -r scripts/requirements.txt`（装 `evernote3` 与 `thrift`）
2. 取 Token：打开 `https://app.yinxiang.com/api/DeveloperToken.action` → Create a developer token → 复制 `S=sX:U=...` 那串
3. 存 Token：`python scripts/notes_time.py token --set "<TOKEN>"`
   - 写入 `%APPDATA%\YinxiangTools\config.json`，之后免输入；也支持环境变量 `YX_TOKEN`
   - `token --set` 同时记住当时的服务域名；之后未显式指定时沿用配置里的 `service_host`
4. 自检：`python scripts/notes_time.py status`（连通性自检，打印账号、email、shard、笔记本数、笔记总数）
   - 域名优先级：`YX_SANDBOX=1`（切 `sandbox.yinxiang.com`）> `YX_SERVICE_HOST=<域名>` > 配置里保存的 `service_host` > 生产域名 `app.yinxiang.com`
5. 离线自测（可选，不需要 Token、不访问网络）：`python tests/test_offline.py`，应全部 `OK`

## 标准流程

### 1. 只读扫描

```
python scripts/notes_time.py scan
```

产出 `out/summary.json`、`out/updated_ne_created.csv`、`out/notes_meta.jsonl`。

把统计报给用户：笔记总数、created=updated 的条数、updated>created 的条数、updated<created 的条数、时间戳无效（`created<=0` 或 `updated<=0`，单列不计入差值分布）的条数、两个方向的差值分布、两个方向各自的笔记本差异排名、创建时间范围。**此步绝不写库。**

> 时区说明：`out/*.csv` 与 `summary.json` 里的可读时间固定为 UTC（计算与写回一律用 `*_ms` 毫秒列）；终端预览按本机时区显示并带 `UTC+08:00` 这类偏移，便于直接对照印象笔记客户端。

### 2. 缩小范围（按需）

`apply` 的筛选参数（预演与写回共用）：

- `--only gt|lt|any`：方向，默认 `gt`（只处理 updated>created）
- `--min-delta-days` / `--max-delta-days`：卡差值阈值（如 `--min-delta-days 1` 避开"新建后顺手改了几个字"的正常笔记）
- `--notebook`：限定笔记本名包含该子串的笔记（不区分大小写）
- `--limit`：最多处理 N 条（试水）
- `--from`：指定清单 CSV（默认 `out/updated_ne_created.csv`）
- `--out`：指定产物目录（默认技能目录下的 `out/`）

### 3. 预演

```
python scripts/notes_time.py apply --min-delta-days 1
```

逐条打印「标题 + 笔记本：updated 原值 → 目标值（本地时间带偏移）」，不写库、不生成回滚日志。把这段输出和条数交给用户确认。

### 4. 写回

得到用户明确同意后追加 `--apply`：

```
python scripts/notes_time.py apply --min-delta-days 1 --apply
```

写回时逐条执行：

1. 先 `getNote` 读实测当前值，作为回滚快照 `updated_before_ms`（若与扫描时不同会打印提示）
2. 若服务端当前 `updated` 已在容差内等于目标值 → 记 `SKIP`，**不调用 `updateNote`**、不涨 USN（幂等，重复 apply 或补跑不会白写）
3. 否则提交只含 `guid`/`title`/`updated` 的 `Note`，按 50ms 容差校验返回值：
   - `OK` → 记入本次回滚日志 `out/rollback_<毫秒时间戳>.csv`
   - `MISMATCH` → 记录并**立即中止**后续写入，汇总会标明「已处理 i/N 条」
   - 单条业务异常 → 记 `ERROR: <异常类>`，不影响其余条目
   - 鉴权类错误（`INVALID_AUTH`/`AUTH_EXPIRED`/`PERMISSION_DENIED`）→ 记 `AUTH_ABORT`，全局中止并提示根因
4. 回滚日志独占创建（`x` 模式），同一秒内多次 apply 也不会覆盖旧日志；回复里必须给出日志路径

### 5. 复核

再跑一次 `scan`，确认目标笔记 `updated == created`、残留为 0。

### 6. 回滚（可选）

```
python scripts/notes_time.py rollback --log out/rollback_xxx.csv          # 预演
python scripts/notes_time.py rollback --log out/rollback_xxx.csv --apply  # 恢复
```

回滚前先逐条 `getNote` 核对服务端当前状态，再决定动作：

- 当前 `updated` 已在容差内等于 `updated_before_ms` → **已是原值**，只补记审计、不再写库（幂等）
- 当前值仍等于 apply 写回值 `target_ms` → 安全恢复为 `updated_before_ms`
- 当前值两者都不是（说明写回之后用户又编辑过这篇笔记）→ **拒绝覆盖**，打印「笔记在写回后又被修改」并计失败，继续处理其余条目
- `MISMATCH` 行无法用 `target_ms` 核对，直接按 `updated_before_ms` 尝试恢复；缺少 `target_ms` 的 `OK` 行拒绝恢复

已回滚条目记入 `out/rollback_applied.jsonl`，同一份日志重复执行不会重复写回。

## 硬性规则

- 写操作前必须先 `scan` + 预演，并把清单交用户确认；不允许直接 `--apply`
- 只改 `updated`，不得改动正文、附件、标签、笔记本归属
- 每次写回必须生成回滚 CSV，并在回复里给出路径
- 服务端返回的 `updated` 与目标值偏差超过容差 → 立即停止，不重试、不继续后续条目
- 回滚遇「当前值既不是原值也不是 apply 写回值」的条目 → 跳过并报告，不得强行覆盖用户的后续修改
- 遇 `RATE_LIMIT_REACHED` 按服务端返回的 `rateLimitDuration` 等待，不要连续猛打
- 未获用户同意不处理 `updated < created` 的条目（通常是客户端时钟偏差，属另一类问题）
- Token 是账户全权限凭据：不打印、不写进仓库、不提交

## 命令速查

| 命令 | 作用 |
|---|---|
| `status` | 连通性自检：账号、email、shard、笔记本数、笔记总数 |
| `scan [--page N] [--out DIR]` | 只读扫描，出清单与统计 |
| `apply [筛选参数] [--apply]` | 预演（默认）/ 写回（`--apply`） |
| `rollback --log CSV [--out DIR] [--apply]` | 按回滚日志恢复原值 |
| `token [--set VALUE]` | 查看或写入 Token 配置 |

通用参数：`--interval` 每条之间的间隔秒数（`apply`/`rollback` 默认 `0.5`）。

## 排错

| 现象 | 处理 |
|---|---|
| `INVALID_AUTH` / `AUTH_EXPIRED` | Token 失效，重新生成并 `token --set` |
| `PERMISSION_DENIED` | Token 权限不足，需完整访问权限 |
| 连不上 `app.yinxiang.com` | 检查网络/代理；确认是**印象笔记**账号，国际版 Evernote 的域名不同 |
| `ModuleNotFoundError: oauth2` | 不要导入 `evernote.api.client`，本技能直接用 Thrift 存根 |
| 标题为空导致 updateNote 失败 | 脚本会回查完整标题；仍为空则记 ERROR 跳过，不影响其余条目 |
| 提示「服务端 updated 已是目标值」 | 幂等跳过：上次已写入成功，日志记 `SKIP`，不重复写不涨 USN |
| 回滚提示「笔记在写回后又被修改，拒绝覆盖」 | 写回后该笔记被重新编辑过，保留新的修改时间；人工确认后再单独处理该条 |
| 分页期间笔记集合持续变化 | 扫描期间账户在同步，稍后重跑 `scan`；脚本已按 guid 去重并在不稳定时自动重扫 |
| 终端时间与印象笔记客户端差 8 小时 | 终端带 `UTC+08:00` 偏移为本机时间；CSV 的 created/updated 列固定 UTC，以 `*_ms` 列为准 |
| thrift 相关 `AttributeError`（如 `writeBinary`） | `evernote3` wheel 自带旧版 thrift，可能与官方 thrift 同名目录互相覆盖；脚本已按能力探测兼容两套后端，重新安装依赖后跑 `python tests/test_offline.py` 验证 |

## 文件

- `scripts/yx_client.py` — EDAM 连接、双 thrift 后端适配、重试、快照式分页（guid 去重防漂移）、鉴权异常封装
- `scripts/notes_time.py` — CLI 入口
- `scripts/requirements.txt` — 依赖及上界（`evernote3>=1.25,<1.26`、`thrift>=0.9.3,<0.17`）
- `references/edam-api.md` — 端点、字段语义、错误码、限流细节
- `tests/test_offline.py` — 离线自测（内存假 NoteStore，覆盖协议往返、分页漂移、筛选、幂等跳过、中止、回滚保护）

### `out/` 运行产物（敏感，勿分发）

`out/` 下的文件由 `scan` / `apply` / `rollback` 在本地生成，已被 `.gitignore` 忽略；其中含有笔记标题、GUID、笔记本名、时间戳和账户名等敏感信息，**仅保存在本地，不要随技能目录分发或提交**。本目录随附的 `out/` 文件均为脱敏样例，仅用于演示字段结构。

| 产物 | 说明 |
|---|---|
| `out/notes_meta.jsonl` | 全量笔记元数据快照：guid / title / notebook / created / updated / usn |
| `out/updated_ne_created.csv` | 差异清单（`updated != created` 且时间戳有效），apply 的输入 |
| `out/summary.json` | 统计：总数、两方向计数与差值分布、`invalid_time`（无效时间戳条数）、分方向笔记本排名、创建时间范围 |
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
| `target` / `target_ms` | 本次写回的目标值（通常等于 created），回滚时用于核对笔记是否又被修改 |
| `status` | `OK` / `SKIP` / `MISMATCH` / `ERROR: <异常类>` / `AUTH_ABORT`；只有 `OK`/`MISMATCH` 可回滚，`SKIP` 表示本次实测已是目标值、未发生写入 |
| `updated_returned` | 服务端返回值（可读时间，UTC）；ERROR/AUTH_ABORT 行留空 |
| `usn_after` | 写回后服务端返回的 `updateSequenceNum`；SKIP 行为 getNote 返回的当前 USN |
| `error` | 错误或说明信息（仅 MISMATCH/ERROR/AUTH_ABORT 行填写），不污染时间戳列 |

> 回滚可靠性：`updated_before_ms` 来自写回瞬间的 getNote 实测值，而不是扫描时的 `updated_ms`；因此扫描与写回之间若有他人改动笔记，回滚恢复的是 apply 前的真实值，不会覆盖更新的修改。`created_ms <= 0` 的条目一律跳过，绝不把 updated 写成 epoch 0。写回或回滚遇鉴权类错误（INVALID_AUTH/AUTH_EXPIRED/PERMISSION_DENIED）立即全局中止并提示根因。
