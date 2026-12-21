# 印象笔记 EDAM API 关键细节

本文件是 `reset-yinxiangbiji-updatedtime` 的背景参考。只在需要排查协议、字段语义或错误码时阅读。

## 端点

| 用途 | URL |
|---|---|
| UserStore | `https://app.yinxiang.com/edam/user` |
| NoteStore | `https://app.yinxiang.com/shard/<shard>/edam/note` |
| 开发者 Token | `https://app.yinxiang.com/api/DeveloperToken.action` |
| 沙盒环境 | 设环境变量 `YX_SANDBOX=1` 后，客户端自动改用 `sandbox.yinxiang.com`（也可用 `YX_SERVICE_HOST` 显式覆盖域名） |

`shard` 由 `UserStore.getUser()` 返回的 `User.shardId` 决定（`User` 结构里字段名是 **shardId**，不是 shard）。Token 本身也带 `S=sX:` 前缀，可作兜底解析。

印象笔记（中国版）与国际版 Evernote 是两套独立服务，域名与账号不通用。

## 协议栈

服务端实现 Apache Thrift。Python 侧最小可用组合：

```python
from thrift.transport import THttpClient
from thrift.protocol import TBinaryProtocol
from evernote.edam.notestore import NoteStore

transport = THttpClient.THttpClient("https://app.yinxiang.com/shard/s5/edam/note")
transport.setTimeout(120000)
ns = NoteStore.Client(TBinaryProtocol.TBinaryProtocol(transport))
```

**不要** `from evernote.api.client import EvernoteClient`：该模块 `import oauth2`，而 `python-oauth2` 早已停止维护，在 Python 3.10+ 上无法安装。只用开发者 Token 时完全不需要 OAuth 流程，直接建 Thrift 客户端即可。

**thrift 双后端注意**：`evernote3` 1.25.x 的 wheel 顶层自带一份旧版 `thrift/`（只有 12 个文件，无 `writeBinary`/`readBinary`），与官方 `thrift` 包同名；两者都装时谁后安装谁覆盖同名模块。两份后端的字符串约定不同：

| 后端 | `writeString` | `readString` | `THttpClient` |
|---|---|---|---|
| 官方 thrift 0.10–0.16 | 基类 `TProtocol.writeString` 走 str 转换；`TBinaryProtocol` 只实现 `writeBinary`/`readBinary` | 基类返回 str | 有 `self.context`、`using_proxy()`；Python 3.12+ 的 `open()` 因 `key_file/cert_file` 参数被移除而报错 |
| evernote3 自带旧版 | 直接接受 bytes | 直接返回 bytes | 无 `context`/`using_proxy()`；`open()` 不接受 `timeout` |

而 evernote3 生成的 SDK 固定按旧约定调用（`writeString(x.encode('utf-8'))`、`readString().decode('utf-8')`）。所以 `yx_client.py` 的 `_CompatBinaryProtocol` 用 `hasattr(self, "writeBinary"/"readBinary")` 做能力探测，`_CompatTHttpClient.open` 用 `getattr(self, "context", None)` 兼容两套后端，不依赖安装顺序。

## Note 的时间字段

| 字段 | 语义 | 谁写 |
|---|---|---|
| `created` | 笔记在某个客户端被创建的时间 | 客户端可写；创建时若给出则采用 |
| `updated` | 笔记在某个客户端被最后修改的时间 | **客户端可写**，但 `updateNote` 默认会覆盖为当前时间 |
| `updateSequenceNum` | 服务端事务序号，账户内单调递增 | 服务端 |

官方对 `updated` 的表述：*"This is the user-modifiable modification time on the note, so it's not reliable for guaranteeing the order of various versions."*（见 `Note.updated` 字段说明）——即它是**用户可改**的，但这带来两个后果：

1. 客户端时钟不准时，`updated` 可能早于 `created`（`updated < created` 属于时钟偏差类问题，不要和"被导入时间刷平"混为一谈）
2. 排序若依赖 `updated`，一次误刷就会让整批笔记沉底或浮顶

## updateNote 的规则

签名：`Note updateNote(string authenticationToken, Note note)`

- `guid` 必填，`title` 必填
- 官方原文：*"With the exception of the note's title and guid, fields that are not being changed do not need to be set. If the content is not being modified, note.content should be left unset. If the list of resources is not being modified, note.resources should be left unset."*
- 对 `updated` 的推论：它不属于“可省略且不修改”的字段——**只有显式带上 `updated` 才会保留指定值，省略则服务端刷成当前时间**。这与上面的原文并不矛盾：原文说的是“不想改的字段留空”，而本技能恰恰想改 `updated`。
- 因此**只改时间戳**的正确姿势：

```python
n = Note()
n.guid = guid
n.title = title
n.updated = target_ms      # 关键：显式带上，否则被刷成 now
# content / resources / tagGuids / attributes 全部留空
ns.updateNote(token, n)
```

- 若把 `content` 一起回传，`contentHash` 会变、资源可能被重新上传（历史上出现过图片被压缩的情况），务必留空
- 返回值是更新后的**元数据**（不含 content），可直接用它校验 `updated` 是否等于目标值

## 常用调用

| 调用 | 说明 |
|---|---|
| `UserStore.getUser(token)` | 校验 Token、取 `shardId` |
| `NoteStore.listNotebooks(token)` | 笔记本列表（guid → name） |
| `NoteStore.findNotesMetadata(token, filter, offset, maxNotes, spec)` | 分页取元数据，`spec.includeCreated/includeUpdated` 必须置 True |
| `NoteStore.getNote(token, guid, withContent, withResourcesData, ...)` | 取单条完整笔记（补标题时用） |
| `NoteStore.updateNote(token, note)` | 更新，见上 |

`NoteFilter()` 各字段留空即匹配全部笔记；`ascending=False` 按更新时间倒序。

**分页一致性**：`findNotesMetadata` 只有 offset 游标。扫描期间有笔记被更新时，它会跳到按更新时间排序的头部，导致后续页 offset 漂移、同一 guid 在两页重复出现（此时 `totalNotes` 往往不变），从而静默漏掉另一条。`iter_note_meta` 先收集完整快照，同时校验每页 `totalNotes` 一致且 guid 无重复；任一不满足就丢弃本轮重来（最多 `max_restarts=3` 轮），仍不稳定则报错而不是返回不完整结果。

## 错误码（EDAMErrorCode）

| 值 | 名称 | 常见含义 |
|---|---|---|
| 1 | UNKNOWN | 未知，可重试 |
| 2 | BAD_DATA_FORMAT | 参数格式不对（Token 写错常报这个） |
| 3 | PERMISSION_DENIED | 权限不足 |
| 5 | DATA_REQUIRED | 缺必填字段（如 guid / title） |
| 8 | INVALID_AUTH | Token 无效 |
| 9 | AUTH_EXPIRED | Token 过期，需重新生成 |
| 10 | DATA_CONFLICT | 冲突，通常伴随重试即可 |
| 12 | SHARD_UNAVAILABLE | 分片不可用，退避重试 |
| 19 | RATE_LIMIT_REACHED | 限流，读取异常对象的 `rateLimitDuration`（秒）后等待 |

`EDAMUserException` 属于请求本身有问题（别重试），`EDAMSystemException` 多数可退避重试。

## 限流与批量策略

- 无公开的精确配额，实测连续调用会被 `RATE_LIMIT_REACHED` 打断
- 稳妥做法：每条写操作之间 sleep 0.3–1s；元数据分页 100 条/页
- 命中限流时按 `rateLimitDuration` 全额等待，不要指数退避硬撞

## 时间戳单位

`created` / `updated` 均为 **int64 毫秒** Unix 时间戳。CSV 里同时保留可读时间与毫秒值，写回时优先用毫秒值，避免时区/格式化引入偏差。
