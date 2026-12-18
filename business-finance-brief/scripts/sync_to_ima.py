#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把商业财经简报（HTML 原文件）同步到 ima 个人知识库（默认知识库名：新闻资讯）。

设计要点：
  1. 直接上传报告 HTML 原文件：ima 支持 text/html（media_type=20）入库并在线预览，
     不再从 .json 数据副本生成 Markdown 快照。
  2. 同步标题与输出报告文件名完全一致（含 `.html` 扩展名）：默认取报告文件名原样，例如
     `商业财经 日报 20261217.html` -> 同步标题 `商业财经 日报 20261217.html`。
     create_media 的 file_name 与 add_knowledge 的 title 都传这个完整文件名；
     入库后回读校验，若平台给标题加了时间戳后缀或去掉了扩展名，立即 rename_knowledge 改回。
  3. 同名只更新内容：在目标知识库中按标题精确查找已有条目；
     存在则 add_knowledge 时带 duplicate_name_strategy=REPLACE 原地替换内容
     （ima 的重名匹配是标题逐字符相等，所以标题必须完全一致），
     不存在才首次创建。
  4. 旧标题兼容：历史条目若仍是旧规则标题（去掉 `.html` 的文件名主干），
     先 rename_knowledge 改成完整文件名再 REPLACE，原地更新、不新建重复条目。

凭证（二选一）：
  - 环境变量 IMA_OPENAPI_CLIENTID / IMA_OPENAPI_APIKEY
  - 文件 %USERPROFILE%/.config/ima/client_id 与 api_key（或 ~/.config/ima/）
  凭证仅发往 https://ima.qq.com 与 create_media 返回的腾讯云 COS 上传地址。

用法：
  python sync_to_ima.py "商业财经 日报 20261217.html" --if-changed
  python sync_to_ima.py "商业财经 日报 20261217.html" --dry-run
  python sync_to_ima.py "商业财经 日报 20261217.html" --kb-name 新闻资讯 --title "商业财经 日报 20261217.html"

成功时输出 `IMA_OK {json}`，失败时输出 `IMA_ERR ...` 并以非 0 退出。
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

BASE_URL = "https://ima.qq.com"
DEFAULT_KB_NAME = "新闻资讯"
MANIFEST_NAME = ".ima_sync.json"
CONTENT_TYPE_HTML = "text/html"
UPLOAD_EXT = ".html"
TIMEOUT = 30
UPLOAD_TIMEOUT = 300


class ImaError(RuntimeError):
    pass


def eprint(*args):
    print(*args, file=sys.stderr)


def ensure_utf8_stdio():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


# ─────────────────────────── 凭证 ───────────────────────────

def load_credentials():
    cid = (os.environ.get("IMA_OPENAPI_CLIENTID") or os.environ.get("IMA_CLIENT_ID") or "").strip()
    key = (os.environ.get("IMA_OPENAPI_APIKEY") or os.environ.get("IMA_API_KEY") or "").strip()
    if not cid or not key:
        cfg_dir = os.environ.get("IMA_CONFIG_DIR")
        candidates = []
        if cfg_dir:
            candidates.append(Path(cfg_dir))
        home = Path(os.environ.get("USERPROFILE") or Path.home())
        candidates.extend([home / ".config" / "ima", Path.home() / ".config" / "ima"])
        for d in candidates:
            try:
                if not cid:
                    f = d / "client_id"
                    if f.is_file():
                        cid = f.read_text(encoding="utf-8").strip()
                if not key:
                    f = d / "api_key"
                    if f.is_file():
                        key = f.read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if cid and key:
                break
    if not cid or not key:
        raise ImaError(
            "缺少 ima OpenAPI 凭证。请在 https://ima.qq.com/agent-interface 获取 Client ID / API Key，"
            "然后设置环境变量 IMA_OPENAPI_CLIENTID、IMA_OPENAPI_APIKEY，"
            "或写入 ~/.config/ima/client_id 与 ~/.config/ima/api_key"
        )
    return cid, key


# ─────────────────────────── HTTP / OpenAPI ───────────────────────────

def _api_post(path, body, cid, key):
    url = BASE_URL + path
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "ima-openapi-clientid": cid,
            "ima-openapi-apikey": key,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:500]
        raise ImaError(f"{path} HTTP {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise ImaError(f"{path} 网络错误: {e.reason}") from e
    try:
        payload = json.loads(raw)
    except ValueError as e:
        raise ImaError(f"{path} 返回非 JSON: {raw[:200]}") from e
    if isinstance(payload, dict):
        code = payload.get("code")
        if code not in (None, 0, "0"):
            msg = payload.get("msg") or payload.get("message") or ""
            raise ImaError(f"{path} 业务错误 code={code}: {msg}")
        data_obj = payload.get("data")
        if isinstance(data_obj, dict):
            return data_obj
    return payload


def _pick(d, *keys, default=None):
    if not isinstance(d, dict):
        return default
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default


def resolve_knowledge_base(kb_name, cid, key):
    """按名称精确匹配个人知识库，返回 {id, name}。"""
    cursor = ""
    seen_names = []
    for _ in range(50):
        body = {"query": kb_name, "cursor": cursor, "limit": 20}
        data = _api_post("/openapi/wiki/v1/search_knowledge_base", body, cid, key)
        items = _pick(data, "info_list", "knowledge_base_list", "items", default=[]) or []
        for it in items:
            if not isinstance(it, dict):
                continue
            name = _pick(it, "name", "kb_name", "title", default="")
            kid = _pick(it, "id", "kb_id", "knowledge_base_id", default="")
            if name:
                seen_names.append(name)
            if name == kb_name and kid:
                return {"id": str(kid), "name": name}
        is_end = data.get("is_end") if isinstance(data, dict) else True
        next_cursor = _pick(data, "next_cursor", "cursor", default="") if isinstance(data, dict) else ""
        if is_end in (True, None) or not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
    uniq = "、".join(dict.fromkeys(seen_names)) or "无"
    raise ImaError(f"未找到名为「{kb_name}」的 ima 知识库；搜索到的知识库：{uniq}")


def list_kb_entries(kb_id, cid, key):
    """分页列出知识库根目录条目。"""
    cursor = ""
    out = []
    for _ in range(200):
        body = {"knowledge_base_id": kb_id, "cursor": cursor, "limit": 50}
        data = _api_post("/openapi/wiki/v1/get_knowledge_list", body, cid, key)
        items = _pick(data, "knowledge_list", "info_list", "items", default=[]) or []
        out.extend(it for it in items if isinstance(it, dict))
        is_end = data.get("is_end") if isinstance(data, dict) else True
        next_cursor = _pick(data, "next_cursor", "cursor", default="") if isinstance(data, dict) else ""
        if is_end in (True, None) or not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
    return out


def entry_title(entry):
    return str(_pick(entry, "title", "name", default="")).strip()


def entry_id(entry):
    return str(_pick(entry, "media_id", "id", default=""))


def find_same_title(entries, title):
    return [e for e in entries if entry_title(e) == title]


def rename_knowledge(kb_id, media_id, name, cid, key):
    """把条目标题改为指定名称（标题须与报告文件名一致；入库后回读不一致时用来纠正）。"""
    return _api_post(
        "/openapi/wiki/v1/rename_knowledge",
        {"knowledge_base_id": kb_id, "media_id": media_id, "name": name},
        cid,
        key,
    )


# ─────────────────────────── 文件上传（预签名直传 / COS 凭证） ───────────────────────────

def _hmac_sha1_hex(key, data):
    return hmac.new(key.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).hexdigest()


def _sha1_hex(data):
    return hashlib.sha1(data.encode("utf-8")).hexdigest()


def put_presigned(upload_url, content, timeout=UPLOAD_TIMEOUT):
    """upload_mode=1：按预签名地址直传，原样携带 auth_headers。"""
    url = str(upload_url.get("presigned_url") or "")
    if not url:
        raise ImaError("create_media 返回的 upload_url 缺少 presigned_url")
    headers = {str(k): str(v) for k, v in (upload_url.get("auth_headers") or {}).items()}
    req = urllib.request.Request(url, data=content, method="PUT", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if not (200 <= resp.status < 300):
                raise ImaError(f"直传上传失败 HTTP {resp.status}")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:300]
        raise ImaError(f"直传上传失败 HTTP {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise ImaError(f"直传上传网络错误: {e.reason}") from e


def cos_put(credential, content, content_type, timeout=UPLOAD_TIMEOUT):
    secret_id = str(_pick(credential, "secret_id", "secretId", default=""))
    secret_key = str(_pick(credential, "secret_key", "secretKey", default=""))
    token = str(_pick(credential, "token", default=""))
    bucket = str(_pick(credential, "bucket_name", "bucketName", "bucket", default=""))
    region = str(_pick(credential, "region", default=""))
    cos_key = str(_pick(credential, "cos_key", "cosKey", default="")).lstrip("/")
    if not all([secret_id, secret_key, bucket, region, cos_key]):
        raise ImaError("create_media 返回的 COS 凭证不完整")
    start_time = str(_pick(credential, "start_time", "startTime", default=int(time.time())))
    expired_time = str(_pick(credential, "expired_time", "expiredTime", default=int(time.time()) + 3600))
    host = f"{bucket}.cos.{region}.myqcloud.com"
    pathname = "/" + urllib.parse.quote(cos_key, safe="/-_.~")
    key_time = f"{start_time};{expired_time}"
    sign_key = _hmac_sha1_hex(secret_key, key_time)
    sign_headers = {"content-length": str(len(content)), "host": host}
    http_headers = "&".join(f"{k}={urllib.parse.quote(sign_headers[k], safe='-_.~')}" for k in sorted(sign_headers))
    http_string = f"put\n{pathname}\n\n{http_headers}\n"
    string_to_sign = f"sha1\n{key_time}\n{_sha1_hex(http_string)}\n"
    signature = _hmac_sha1_hex(sign_key, string_to_sign)
    authorization = "&".join([
        "q-sign-algorithm=sha1",
        f"q-ak={secret_id}",
        f"q-sign-time={key_time}",
        f"q-key-time={key_time}",
        "q-header-list=content-length;host",
        "q-url-param-list=",
        f"q-signature={signature}",
    ])
    req = urllib.request.Request(
        f"https://{host}{pathname}",
        data=content,
        method="PUT",
        headers={
            "Content-Type": content_type,
            "Content-Length": str(len(content)),
            "Authorization": authorization,
            "x-cos-security-token": token,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if not (200 <= resp.status < 300):
                raise ImaError(f"COS 上传失败 HTTP {resp.status}")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:300]
        raise ImaError(f"COS 上传失败 HTTP {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise ImaError(f"COS 上传网络错误: {e.reason}") from e


def upload_media(created, content, content_type):
    """按 create_media 的返回选择上传方式：预签名直传优先，其次 COS 临时凭证。"""
    upload_url = _pick(created, "upload_url", "uploadUrl", default=None)
    if isinstance(upload_url, dict) and upload_url.get("presigned_url"):
        put_presigned(upload_url, content)
        return
    credential = _pick(created, "cos_credential", "cosCredential", "credential", default=None)
    if isinstance(credential, dict):
        cos_put(credential, content, content_type)
        return
    raise ImaError("create_media 未返回可用的上传方式（既无 presigned_url 也无 cos_credential）")


# ─────────────────────────── 标题 ───────────────────────────

def derive_sync_title(report_path: Path):
    """同步标题：与输出报告文件名完全一致（含扩展名，如 商业财经 日报 20261217.html）。"""
    return report_path.name.strip()


def derive_legacy_title(report_path: Path):
    """旧规则的同步标题（去掉扩展名的文件名主干），仅用于识别历史遗留条目。"""
    return report_path.stem.strip()


# ─────────────────────────── 同步主流程 ───────────────────────────

def load_manifest(report_dir: Path):
    p = report_dir / MANIFEST_NAME
    if not p.is_file():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_manifest(report_dir: Path, manifest):
    p = report_dir / MANIFEST_NAME
    try:
        p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError as e:
        eprint(f"[ima-sync] 写本地同步登记失败（不影响已完成的同步）: {e}")


def sync(report_path: Path, kb_name=DEFAULT_KB_NAME, title=None,
         if_changed=False, dry_run=False):
    report_path = report_path.resolve()
    if not report_path.is_file():
        raise ImaError(f"报告文件不存在: {report_path}")
    if report_path.suffix.lower() not in (".html", ".htm"):
        raise ImaError(f"请传入报告 HTML 文件: {report_path}")
    explicit_title = bool((title or "").strip())
    sync_title = (title or "").strip() or derive_sync_title(report_path)
    # 旧规则标题（去掉 .html 的文件名主干）：仅在未显式指定 --title 时用于识别历史遗留条目
    legacy_titles = [] if explicit_title else [derive_legacy_title(report_path)]
    legacy_titles = [t for t in legacy_titles if t and t != sync_title]
    content = report_path.read_bytes()
    if not content:
        raise ImaError(f"报告文件为空: {report_path}")
    size = len(content)
    sha256 = hashlib.sha256(content).hexdigest()

    cid, key = load_credentials()
    kb = resolve_knowledge_base(kb_name, cid, key)
    entries = list_kb_entries(kb["id"], cid, key)

    same = find_same_title(entries, sync_title)
    if len(same) > 1:
        raise ImaError(
            f"知识库「{kb_name}」中已存在 {len(same)} 条同名条目「{sync_title}」；"
            "为避免继续产生重复，请先在 ima 中人工删到只剩 1 条再同步"
        )
    legacy = [e for e in entries if entry_title(e) in legacy_titles]
    if len(legacy) > 1:
        raise ImaError(
            f"知识库「{kb_name}」中存在 {len(legacy)} 条旧标题条目「{legacy_titles[0]}」；"
            "为避免继续产生重复，请先在 ima 中人工删到只剩 1 条再同步"
        )
    if same and legacy:
        raise ImaError(
            f"知识库「{kb_name}」中同时存在「{sync_title}」与旧标题条目「{entry_title(legacy[0])}」，"
            "疑似同一报告的两条重复；请先在 ima 中人工清理到只剩一条再同步"
        )
    existing = same[0] if same else None
    legacy_entry = legacy[0] if legacy else None

    manifest = load_manifest(report_path.parent)
    mkey = f"{kb['id']}|{sync_title}"
    legacy_mkey = f"{kb['id']}|{entry_title(legacy_entry)}" if legacy_entry else ""
    prev = manifest.get(mkey) if isinstance(manifest.get(mkey), dict) else {}
    if not prev and legacy_entry:
        prev = manifest.get(legacy_mkey) if isinstance(manifest.get(legacy_mkey), dict) else {}
    folder_id = str(_pick(existing, "parent_folder_id", "folder_id", default="") or "") if existing else ""
    base_ok = {
        "file": str(report_path),
        "title": sync_title,
        "kb_name": kb["name"],
        "kb_id": kb["id"],
        "size": size,
        "sha256": sha256[:16],
        "mode": "html",
    }

    if if_changed and existing and prev.get("sha256") == sha256 and prev.get("media_id", "") == entry_id(existing):
        return dict(base_ok, action="unchanged", media_id=entry_id(existing))

    if dry_run:
        target = existing or legacy_entry
        out = dict(
            base_ok,
            action="would_update" if target else "would_create",
            media_id=entry_id(target) if target else None,
        )
        if legacy_entry:
            out["legacy_title"] = entry_title(legacy_entry)
            out["renamed_from"] = entry_title(legacy_entry)
        return out

    # 旧标题遗留条目：先原地改名为报告文件名（标题与输出文件名一致），再走同名 REPLACE 更新，
    # 这样升级规则后的首次同步仍是同一条目，不会在库里多出一条。
    renamed_from = None
    if legacy_entry:
        legacy_id = entry_id(legacy_entry)
        if not legacy_id:
            raise ImaError(f"旧标题条目「{entry_title(legacy_entry)}」缺少 media_id，无法原地改名")
        renamed_from = entry_title(legacy_entry)
        rename_knowledge(kb["id"], legacy_id, sync_title, cid, key)
        existing = dict(legacy_entry, title=sync_title)
        folder_id = str(_pick(legacy_entry, "parent_folder_id", "folder_id", default="") or "")

    created = _api_post(
        "/openapi/wiki/v1/create_media",
        {
            "file_name": sync_title,
            "file_size": size,
            "content_type": CONTENT_TYPE_HTML,
            "knowledge_base_id": kb["id"],
            "file_ext": UPLOAD_EXT.lstrip("."),
        },
        cid,
        key,
    )
    media_id = str(_pick(created, "media_id", "mediaId", default=""))
    if not media_id:
        raise ImaError("create_media 未返回 media_id")
    upload_media(created, content, CONTENT_TYPE_HTML)

    add_body = {
        "media_id": media_id,
        "knowledge_base_id": kb["id"],
        # 条目标题显式传入：与报告文件名完全一致（含 .html），不依赖平台从 file_name 推断
        "title": sync_title,
    }
    if folder_id:
        add_body["folder_id"] = folder_id
    if existing:
        add_body["duplicate_name_strategy"] = "REPLACE"
    added = _api_post("/openapi/wiki/v1/add_knowledge", add_body, cid, key)
    result_media_id = str(_pick(added, "media_id", "mediaId", default="") or media_id)

    # 标题纠偏：入库后回读，若条目不在「与报告文件名完全一致」的标题下（平台加了时间戳后缀、
    # 去掉了 .html 扩展名、或沿用了旧标题等），立即 rename_knowledge 改回 sync_title
    try:
        listed = list_kb_entries(kb["id"], cid, key)
        landed = next((e for e in listed if entry_id(e) == result_media_id), None)
        if landed is not None and entry_title(landed) != sync_title:
            # 只有目标标题没被别的条目占用时才改名，避免把两条并成一条
            occupied = [e for e in find_same_title(listed, sync_title) if entry_id(e) != result_media_id]
            if not occupied:
                rename_knowledge(kb["id"], result_media_id, sync_title, cid, key)
            else:
                eprint(
                    f"[ima-sync] 未自动改名：标题「{sync_title}」已被另一条目占用"
                    f"（media_id={entry_id(occupied[0])}），当前写入条目为「{entry_title(landed)}」"
                )
    except Exception as e:  # noqa: BLE001
        eprint(f"[ima-sync] 入库后标题纠偏失败（写入已完成，如标题带时间戳后缀请手动改名）: {e}")

    # 复核：标题与报告文件名一致的条目必须恰好一条，且旧标题条目不再残留
    after, stale = [], []
    try:
        listed_after = list_kb_entries(kb["id"], cid, key)
        after = find_same_title(listed_after, sync_title)
        stale = [e for e in listed_after if entry_title(e) in legacy_titles]
    except Exception as e:  # noqa: BLE001
        eprint(f"[ima-sync] 同步后复核列表失败（写入已完成）: {e}")
    if len(after) > 1:
        raise ImaError(
            f"同步后检测到 {len(after)} 条同名条目「{sync_title}」，REPLACE 可能未生效；"
            "请在 ima 中人工清理多余条目后重试"
        )
    if stale:
        raise ImaError(
            f"同步后仍检测到旧标题条目「{entry_title(stale[0])}」，与「{sync_title}」并存；"
            "请在 ima 中人工清理到只剩一条后重试"
        )
    if len(after) == 1:
        result_media_id = entry_id(after[0]) or result_media_id

    manifest[mkey] = {
        "title": sync_title,
        "kb_id": kb["id"],
        "kb_name": kb["name"],
        "media_id": result_media_id,
        "sha256": sha256,
        "size": size,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if legacy_mkey and legacy_mkey != mkey:
        manifest.pop(legacy_mkey, None)
    save_manifest(report_path.parent, manifest)
    out = dict(base_ok, action="updated" if (existing or renamed_from) else "created",
               media_id=result_media_id)
    if renamed_from:
        out["renamed_from"] = renamed_from
    return out


def main(argv=None):
    ensure_utf8_stdio()
    parser = argparse.ArgumentParser(description="同步商业财经简报 HTML 原文件到 ima 个人知识库（同名只更新内容，不新建笔记）")
    parser.add_argument("report", help="报告 HTML 文件路径")
    parser.add_argument("--kb-name", default=DEFAULT_KB_NAME, help=f"目标 ima 知识库名称（默认：{DEFAULT_KB_NAME}）")
    parser.add_argument("--title", default=None, help="同步标题（默认与报告文件名完全一致，如 商业财经 日报 20261217.html）")
    parser.add_argument("--if-changed", action="store_true", help="文件哈希与上次同步一致且同名条目仍在时跳过")
    parser.add_argument("--dry-run", action="store_true", help="只判定 would_create / would_update，不写入")
    args = parser.parse_args(argv)
    try:
        result = sync(
            Path(args.report),
            kb_name=args.kb_name,
            title=args.title,
            if_changed=args.if_changed,
            dry_run=args.dry_run,
        )
    except ImaError as e:
        eprint(f"IMA_ERR {e}")
        return 1
    print("IMA_OK", json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
