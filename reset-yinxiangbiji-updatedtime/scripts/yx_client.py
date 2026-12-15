# -*- coding: utf-8 -*-
"""印象笔记 (Yinxiang Biji) EDAM 客户端封装。

刻意不依赖 evernote.api.client —— 它会 import 已废弃的 oauth2 包，
而本工具只需要开发者 Token，不需要 OAuth 流程。
"""
import http.client
import json
import os
import sys
import time
from datetime import datetime, timezone

from thrift.protocol import TBinaryProtocol
from thrift.transport import THttpClient, TTransport


# 依赖版本范围见 scripts/requirements.txt：thrift>=0.9.3,<0.17、evernote3>=1.25,<1.26。
# 版本上界很重要：新版 thrift 的协议栈行为变化可能打破下面的兼容垫片；
# 这里锁到 <0.17（PyPI 上实际可用最高为 0.16.0）。


class AuthError(RuntimeError):
    """鉴权类错误（Token 无效/过期/权限不足）。遇到即应全局中止，不做逐条重试。"""


# EDAMErrorCode：3=PERMISSION_DENIED, 8=INVALID_AUTH, 9=AUTH_EXPIRED
AUTH_ERROR_CODES = (3, 8, 9)


class _CompatBinaryProtocol(TBinaryProtocol.TBinaryProtocol):
    """同时兼容两套 thrift 后端：

    1. 官方 thrift 0.10–0.16：TBinaryProtocol 只实现 writeBinary/readBinary
       （writeString/readString 在基类里走 str↔bytes 转换），而 evernote3 SDK
       仍按旧协议把字符串 encode 成 bytes 传给 writeString、并对 readString 的
       返回值再 .decode('utf-8') → 需要垫片把字节原样透传。
    2. evernote3 wheel 自带的旧版 thrift（会覆盖/顶替官方 thrift 的同名模块）：
       writeString 本身就接受 bytes、readString 直接返回 bytes，没有
       writeBinary/readBinary → 原样委托给父类即可。

    只按方法是否存在做能力探测，不依赖具体版本号。
    """

    def writeString(self, value):
        if isinstance(value, bytes) and hasattr(self, "writeBinary"):
            self.writeBinary(value)
        else:
            super().writeString(value)

    def readString(self):
        # 官方 thrift 用 readBinary 取原始字节；旧版 thrift 的 readString 本身返回 bytes。
        if hasattr(self, "readBinary"):
            return self.readBinary()
        return super().readString()


class _CompatTHttpClient(THttpClient.THttpClient):
    """适配官方 thrift 0.16 与 evernote3 自带旧版 thrift 两种 THttpClient。

    - 官方 thrift 0.16 的 open() 在 Python 3.12+ 会因 key_file/cert_file 参数被移除而报错；
    - 旧版 thrift 的 open() 不接受 timeout，也没有 self.context / using_proxy()。

    注意：thrift 的 THttpClient 没有公开的连接对象访问器，下面不得不使用
    name-mangled 私有成员（_THttpClient__http / _THttpClient__timeout）。
    这些成员属于 thrift 内部实现，升级 thrift 时必须重新验证；已将版本
    锁定在 <0.17 以降低漂移风险。其余配置（setTimeout / setCustomHeaders /
    using_proxy）均走公开 API 或能力探测。
    """

    def open(self):
        if self.scheme != "https":
            return super().open()
        kwargs = {}
        timeout = getattr(self, "_THttpClient__timeout", None)
        if timeout is not None:
            kwargs["timeout"] = timeout
        context = getattr(self, "context", None)
        if context is not None:
            kwargs["context"] = context
        self._THttpClient__http = http.client.HTTPSConnection(self.host, self.port, **kwargs)
        using_proxy = getattr(self, "using_proxy", None)
        if callable(using_proxy) and using_proxy():
            headers = {}
            if getattr(self, "proxy_auth", None):
                headers["Proxy-Authorization"] = self.proxy_auth
            self._THttpClient__http.set_tunnel(self.realhost, self.realport, headers)


from evernote.edam.error.ttypes import EDAMErrorCode, EDAMSystemException, EDAMUserException
from evernote.edam.notestore import NoteStore
from evernote.edam.notestore.ttypes import NoteFilter, NotesMetadataResultSpec
from evernote.edam.userstore import UserStore


CONFIG_PATH = os.path.join(
    os.environ.get("APPDATA") or os.path.expanduser("~"),
    "YinxiangTools",
    "config.json",
)


def _saved_service_host():
    """读取 token --set 时持久化的服务域名；配置文件损坏或内容异常时忽略。"""
    if not os.path.exists(CONFIG_PATH):
        return ""
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            host = (json.load(f) or {}).get("service_host") or ""
    except Exception:
        return ""
    host = host.strip()
    if host and not any(c in host for c in "/\\") and not any(c.isspace() for c in host):
        return host
    return ""


def _service_host():
    """优先级：YX_SANDBOX=1 > YX_SERVICE_HOST > 配置里保存的 service_host > 生产域名。"""
    if (os.environ.get("YX_SANDBOX") or "").strip().lower() in ("1", "true", "yes"):
        return "sandbox.yinxiang.com"
    return (
        (os.environ.get("YX_SERVICE_HOST") or "").strip()
        or _saved_service_host()
        or "app.yinxiang.com"
    )


SERVICE_HOST = _service_host()


# ------------------------------------------------------------------ token
def save_token(token: str) -> str:
    token = (token or "").strip()
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    cfg = {}
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f) or {}
        except Exception:
            cfg = {}
    cfg["token"] = token
    cfg["service_host"] = SERVICE_HOST
    cfg["saved_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    try:
        # Token 是账户全权限凭据：尽量收紧到仅当前用户可读写（Windows 上 chmod 作用有限）。
        os.chmod(CONFIG_PATH, 0o600)
    except OSError:
        pass
    return CONFIG_PATH


def load_token():
    env = (os.environ.get("YX_TOKEN") or "").strip()
    if env:
        return env
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                tok = (json.load(f) or {}).get("token")
            if tok:
                return tok.strip()
        except Exception:
            pass
    return None


def mask(token):
    if not token:
        return "(未配置)"
    # 只露极少位数，避免凭据片段被日志/截图拼接还原。
    return f"{token[:3]}…{token[-2:]}"


# -------------------------------------------------------------- transport
def _http(endpoint: str, timeout_ms: int):
    t = _CompatTHttpClient(endpoint)
    t.setTimeout(timeout_ms)
    try:
        t.setCustomHeaders({"User-Agent": "WorkBuddy-YX-Tool/1.0"})
    except Exception:
        pass
    return t


def connect(token=None, timeout_ms=120000):
    """返回 (token, user, shard, note_store)。"""
    token = (token or load_token() or "").strip()
    if not token:
        raise RuntimeError(
            "未找到 Token。先用 `notes_time.py token --set <TOKEN>` 保存，"
            "或设置环境变量 YX_TOKEN。"
        )
    us = UserStore.Client(
        _CompatBinaryProtocol(_http(f"https://{SERVICE_HOST}/edam/user", timeout_ms))
    )
    user = call(us.getUser, token)
    shard = getattr(user, "shardId", None)
    if not shard:
        for part in token.split(":"):
            if part.startswith("S="):
                shard = part[2:]
                break
    shard = shard or "s1"
    ns = NoteStore.Client(
        _CompatBinaryProtocol(
            _http(f"https://{SERVICE_HOST}/shard/{shard}/edam/note", timeout_ms)
        )
    )
    return token, user, shard, ns


# ------------------------------------------------------------------ retry
def call(fn, *args, tries=6, quiet=False, **kwargs):
    last = None
    for i in range(tries):
        try:
            return fn(*args, **kwargs)
        except EDAMUserException as e:
            # 鉴权/权限类错误属于请求本身的问题：重试无益，抛出专用异常让调用方全局中止。
            if getattr(e, "errorCode", None) in AUTH_ERROR_CODES:
                raise AuthError(f"鉴权失败(errorCode={e.errorCode})：{e}") from e
            raise
        except EDAMSystemException as e:
            code = getattr(e, "errorCode", None)
            last = e
            if code == EDAMErrorCode.RATE_LIMIT_REACHED:
                wait = getattr(e, "rateLimitDuration", None) or 60
                if not quiet:
                    print(f"  [限流] 等待 {wait}s 后重试 ...", file=sys.stderr, flush=True)
                time.sleep(wait + 2)
                continue
            if code in (
                EDAMErrorCode.SHARD_UNAVAILABLE,
                EDAMErrorCode.INTERNAL_ERROR,
                EDAMErrorCode.UNKNOWN,
            ):
                time.sleep(min(2 ** i, 30))
                continue
            raise
        except TTransport.TTransportException as e:
            last = e
            if not quiet:
                print(f"  [网络] {type(e).__name__}，重试 {i + 1}/{tries} ...", file=sys.stderr, flush=True)
            time.sleep(min(2 ** i, 20))
            continue
    raise last


def is_rate_limited(exc):
    """是否为服务端限流异常。限流请求不会被执行，无需回查提交状态。"""
    return isinstance(exc, EDAMSystemException) and (
        getattr(exc, "errorCode", None) == EDAMErrorCode.RATE_LIMIT_REACHED
    )


def is_retryable(exc):
    """只有传输异常与可退避的系统异常才允许重试；鉴权/参数错误一律不重试。"""
    if isinstance(exc, AuthError):
        return False
    if isinstance(exc, TTransport.TTransportException):
        return True
    if isinstance(exc, EDAMSystemException):
        return getattr(exc, "errorCode", None) in (
            EDAMErrorCode.RATE_LIMIT_REACHED,
            EDAMErrorCode.SHARD_UNAVAILABLE,
            EDAMErrorCode.INTERNAL_ERROR,
            EDAMErrorCode.UNKNOWN,
            EDAMErrorCode.DATA_CONFLICT,
        )
    return False


# ---------------------------------------------------------------- queries
def list_notebooks(ns, token):
    return call(ns.listNotebooks, token) or []


def count_notes(ns, token):
    """用 findNotesMetadata 的 totalNotes 统计笔记总数（只读，取 1 条元数据即可）。"""
    res = call(ns.findNotesMetadata, token, NoteFilter(), 0, 1, NotesMetadataResultSpec())
    return res.totalNotes or 0


def iter_note_meta(ns, token, page=100, on_page=None, max_restarts=3):
    """快照式分页遍历全账户笔记元数据（只读）。

    findNotesMetadata 只有 offset 游标；扫描期间笔记被增删改会造成 offset 漂移、
    静默漏扫。这里先收集整批并校验每页的 totalNotes 一致，不一致就丢弃本轮快照
    重来；多次仍不稳定则报错，绝不返回不完整结果。
    """
    flt = NoteFilter()
    flt.ascending = False
    spec = NotesMetadataResultSpec(
        includeTitle=True,
        includeCreated=True,
        includeUpdated=True,
        includeNotebookGuid=True,
        includeUpdateSequenceNum=True,
    )
    for _ in range(max_restarts):
        # 以 guid 去重：扫描期间有笔记被更新时，它会跳到列表头部，导致 offset 漂移、
        # 同一条笔记在两页里重复出现（totalNotes 不变也能被这里识破）。
        seen = {}
        offset = 0
        total = None
        stable = True
        while True:
            res = call(ns.findNotesMetadata, token, flt, offset, page, spec)
            cur_total = res.totalNotes or 0
            if total is None:
                total = cur_total
            elif cur_total != total:
                stable = False
                break
            notes = res.notes or []
            if on_page:
                on_page(offset, len(notes), total)
            for n in notes:
                if n.guid in seen:
                    stable = False
                    break
                seen[n.guid] = n
            if not stable:
                break
            offset += len(notes)
            if not notes or offset >= total:
                break
        if stable and len(seen) == total:
            for n in seen.values():
                yield n
            return
    raise RuntimeError("分页期间笔记集合持续变化，重试多次仍不稳定；请稍后重新 scan，避免漏扫。")


# ------------------------------------------------------------------ time
def ms_to_str(ms):
    if not ms:
        return ""
    # 显式 UTC：显示格式不随运行机器的本地时区漂移；主路径仍一律使用毫秒整数。
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def ms_to_local_str(ms):
    """本机时区可读时间（带 UTC 偏移），仅用于终端预览；CSV 仍用 ms_to_str 的 UTC。"""
    if not ms:
        return ""
    dt = datetime.fromtimestamp(ms / 1000, tz=timezone.utc).astimezone()
    off = dt.strftime("%z") or "+0000"
    return f"{dt.strftime('%Y-%m-%d %H:%M:%S')} UTC{off[:3]}:{off[3:]}"


def str_to_ms(s):
    """严格解析 UTC 格式的 'YYYY-MM-DD HH:MM:SS'，显式声明时区。"""
    return int(datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() * 1000)
