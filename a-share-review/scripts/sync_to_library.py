# -*- coding: utf-8 -*-
"""把本地生成的简报 HTML 同步到资料库（ai-industry-trends / business-finance-brief / a-share-review 共用，修改需同步三份）。

同步规则（按用户要求）：
    1. 资料库中**不存在**与报告文件同名的节点 → 上传新文件；
    2. 资料库中**已存在**同名节点 → 直接覆盖该节点内容（生成新版本、链接不变），
       绝不再上传一条新条目；
    3. 同名判断以资料库实时列表为准（文件名 name / 标题 title），本地
       `.library_sync.json` 只作为加速缓存，丢失或过期都不会造成重复条目。

用法：
    python sync_to_library.py <文件.html>                 # 强制同步
    python sync_to_library.py <文件.html> --if-changed    # 内容与库内版本一致则跳过（推荐）
    python sync_to_library.py <文件.html> --space-id <id> # 指定资料库空间
    python sync_to_library.py <文件.html> --state-dir <dir>
    python sync_to_library.py <文件.html> --dry-run       # 只打印判定结果，不写入

覆盖机制：import_html.py --node-block-id <同名节点 id>，原地更新同一节点（生成新版本、
分享链接不变），不走“删除再创建”。

成功时打印 LIB_OK <json>，字段：action(created|updated|unchanged|would_create|would_update)、file、node、url、
matched_by(state|library|search|new)、duplicates(同名节点数量)。失败打印 LIB_ERR <msg> 并以非零码退出。
"""
import argparse
import glob
import hashlib
import json
import os
import subprocess
import sys

IMPORTER_REL = os.path.join("skills", "library", "page", "import_html.py")
# 同名节点判定：这些 kind 才视为“页面文件”，避免误覆盖同名文件夹
PAGE_KINDS = {"web", "page", "html", "htm"}


def find_importer():
    """定位 WorkBuddy 自带 library 技能的 import_html.py（跟随版本号变化）。"""
    env = os.environ.get("WB_LIBRARY_IMPORTER")
    if env and os.path.isfile(env):
        return env

    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
    patterns = [
        os.path.join(local, "Programs", "WorkBuddy", "versions", "*",
                     "resources", "app.asar.unpacked", "resources", "plugins",
                     "workbuddy-builtin", IMPORTER_REL),
        os.path.join(home, ".workbuddy", "plugins", "**", IMPORTER_REL),
        "/Applications/WorkBuddy.app/Contents/Resources/app.asar.unpacked/resources/plugins/workbuddy-builtin/" + IMPORTER_REL,
        os.path.join(home, "Library", "Application Support", "WorkBuddy", "versions", "*",
                     "resources", "app.asar.unpacked", "resources", "plugins",
                     "workbuddy-builtin", IMPORTER_REL),
        os.path.join(home, ".local", "share", "WorkBuddy", "versions", "*",
                     "resources", "app.asar.unpacked", "resources", "plugins",
                     "workbuddy-builtin", IMPORTER_REL),
    ]
    cands = []
    for pat in patterns:
        cands.extend(glob.glob(pat, recursive=True))
    cands = [c for c in cands if os.path.isfile(c)]
    if not cands:
        sys.exit("LIB_ERR 未找到资料库导入脚本 import_html.py，可用环境变量 "
                 "WB_LIBRARY_IMPORTER 指定完整路径")
    cands.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return cands[0]


def find_space_cli(importer):
    """space_api.py 与 page/ 同级，位于 library 技能根目录。"""
    cli = os.path.join(os.path.dirname(os.path.dirname(importer)), "space_api.py")
    return cli if os.path.isfile(cli) else None


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_state(path):
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {}
    if isinstance(data, dict) and "file" in data and "node" in data:
        return {os.path.basename(data["file"]): {"node": data["node"],
                                                 "sha256": data.get("sha256", "")}}
    return data if isinstance(data, dict) else {}


def save_state(path, state):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def _run_json(cmd):
    """执行 space_api.py，返回解析后的 data；失败返回 (None, err)。"""
    p = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = ((p.stdout or "") + (p.stderr or "")).strip()
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if payload.get("error"):
                return None, str(payload["error"])
            return payload.get("data") or {}, ""
    return None, out or "no json output"


def list_nodes(cli, space_id=None, max_pages=20, limit=100):
    """分页拉取目标空间根目录的全部节点；返回 (nodes, err)。"""
    nodes, offset = [], 0
    for _ in range(max_pages):
        cmd = [sys.executable, cli, "space.workspace.list-nodes",
               "--limit", str(limit), "--offset", str(offset)]
        if space_id:
            cmd += ["--space-id", space_id]
        data, err = _run_json(cmd)
        if data is None:
            return None, err
        nodes.extend(data.get("nodes") or [])
        if not data.get("hasMore"):
            return nodes, ""
        offset = int(data.get("offset") or offset) + int(data.get("limit") or limit)
    return nodes, ""


def node_info(cli, node_id):
    data, err = _run_json([sys.executable, cli, "space.workspace.node-info",
                           "--node-id", node_id])
    if data is None:
        return None, err
    return data.get("node") or {}, ""


def search_nodes(cli, filename, space_id=None, page_size=20):
    """按文件名在资料库搜索（覆盖子目录/跨空间），只保留精确同名结果。"""
    stem = os.path.splitext(filename)[0]
    cmd = [sys.executable, cli, "space.searcher.search-objects",
           "--query", stem, "--pageSize", str(page_size)]
    if space_id:
        cmd += ["--spaceIds", json.dumps([space_id], ensure_ascii=False)]
    data, err = _run_json(cmd)
    if data is None:
        return [], err
    out = []
    for item in data.get("items") or []:
        title = (item.get("nodeTitle") or "").strip()
        if title not in (filename, stem):
            continue
        out.append({"id": item.get("nodeId"), "name": title,
                    "title": os.path.splitext(title)[0] if title.lower().endswith((".html", ".htm")) else title,
                    "kind": item.get("nodeKind"), "url": item.get("url") or "",
                    "updatedAt": item.get("updatedAt") or 0})
    return out, ""


def is_same_file(node, filename):
    """同名判断：优先精确文件名（name），其次标题（带或不带扩展名）。"""
    name = (node.get("name") or "").strip()
    title = (node.get("title") or "").strip()
    stem = os.path.splitext(filename)[0]
    if name and name == filename:
        return True
    return title in (filename, stem)


def pick_candidate(nodes, filename):
    """在同名节点中选最近更新的页面节点；返回 (node, same_name_count)。"""
    same = [n for n in nodes if is_same_file(n, filename)]
    if not same:
        return None, 0
    pages = [n for n in same if (n.get("kind") or "").lower() in PAGE_KINDS]
    if not pages:
        # 只有同名文件夹等非页面节点 → 不覆盖，按新建处理
        if all((n.get("kind") or "").lower() == "folder" for n in same):
            return None, len(same)
        pages = same
    pages.sort(key=lambda n: int(n.get("updatedAt") or 0), reverse=True)
    return pages[0], len(same)


def run_import(importer, path, node=None, space_id=None):
    cmd = [sys.executable, importer, path, "--file-name", os.path.basename(path)]
    if node:
        cmd += ["--node-block-id", node]
    elif space_id:
        cmd += ["--space-id", space_id]
    p = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    for line in out.splitlines():
        if line.startswith("KS_IMPORT_OK"):
            return json.loads(line[len("KS_IMPORT_OK"):].strip()), ""
    for line in out.splitlines():
        if line.startswith("{") and "error" in line:
            return None, line.strip()
    return None, out.strip() or "no KS_IMPORT_OK output"


def resolve_target(cli, filename, state_node, space_id=None):
    """按“本地登记 → 资料库同名”的顺序确定覆盖目标。

    返回 (node_id, matched_by, same_name_count, note, url)。node_id 为 None 表示需要新建。
    """
    # 1) 本地登记仍有效且确实是同名节点 → 直接用
    if state_node:
        info, err = node_info(cli, state_node)
        if info and is_same_file(info, filename):
            nodes, _ = list_nodes(cli, space_id)
            count = 1  # 本地登记节点本身即同名，查询失败时至少算 1
            if nodes is not None:
                _, found = pick_candidate(nodes, filename)
                count = max(1, found)
            return state_node, "state", count, "", (info.get("url") or "")
        note = "本地登记节点已失效，改按资料库同名节点判定" if err else ""
    else:
        note = ""

    # 2) 资料库实时列表里找同名节点
    nodes, err = list_nodes(cli, space_id)
    if nodes is None:
        return None, "", 0, note + ("；资料库列表失败：%s" % err if err else ""), ""
    cand, count = pick_candidate(nodes, filename)
    if cand:
        return cand.get("id"), "library", count, note, (cand.get("url") or "")

    # 3) 根目录没有 → 搜索兜底（子目录或其它空间里的同名文件）
    found, _ = search_nodes(cli, filename, space_id)
    if found:
        found.sort(key=lambda n: int(n.get("updatedAt") or 0), reverse=True)
        best = found[0]
        info, _ = node_info(cli, best["id"])
        if info and is_same_file(info, filename):
            return best["id"], "search", len(found), note, (info.get("url") or best.get("url") or "")
    return None, "new", 0, note, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path", help="本地 HTML 文件")
    ap.add_argument("--state-dir", default=None, help="同步登记文件目录，缺省为 HTML 所在目录")
    ap.add_argument("--space-id", default=None, help="目标空间，缺省为“我的资料”")
    ap.add_argument("--if-changed", action="store_true", help="内容与库内版本一致则跳过")
    ap.add_argument("--dry-run", action="store_true", help="只打印判定结果，不写入")
    args = ap.parse_args()

    path = os.path.abspath(args.path)
    if not os.path.isfile(path):
        print("LIB_ERR 文件不存在", path)
        return 1

    state_dir = args.state_dir or os.path.dirname(path)
    state_path = os.path.join(state_dir, ".library_sync.json")
    name = os.path.basename(path)
    digest = sha256(path)
    state = load_state(state_path)
    rec = state.get(name) or {}
    state_node = rec.get("node")

    importer = find_importer()
    cli = find_space_cli(importer)
    if not cli:
        print("LIB_ERR 未找到资料库查询脚本 space_api.py，无法判定同名文件")
        return 1

    target, matched_by, dup_count, note, target_url = resolve_target(cli, name, state_node, args.space_id)

    # 内容未变 + 节点仍在 → 直接跳过
    if args.if_changed and target and rec.get("sha256") == digest:
        print("LIB_OK", json.dumps({"action": "unchanged", "file": name,
                                    "node": target, "url": target_url or rec.get("url", ""),
                                    "matched_by": matched_by,
                                    "duplicates": dup_count},
                                   ensure_ascii=False))
        return 0

    if args.dry_run:
        print("LIB_OK", json.dumps({"action": "would_update" if target else "would_create",
                                    "file": name, "node": target or "",
                                    "url": target_url if target else "",
                                    "matched_by": matched_by or "new",
                                    "duplicates": dup_count, "note": note},
                                   ensure_ascii=False))
        return 0

    if target:
        result, err = run_import(importer, path, target, None)
        # 节点在判定后被删除 → 重新按同名节点解析一次，仍无才新建，避免误建重复条目
        if result is None and ("11510" in err or "not found" in err.lower()):
            retry, retry_by, retry_dup, _, retry_url = resolve_target(cli, name, None, args.space_id)
            if retry:
                target, matched_by, dup_count, target_url = retry, retry_by, retry_dup, retry_url
                result, err = run_import(importer, path, target, None)
            else:
                target, matched_by = None, "new"
                result, err = run_import(importer, path, None, args.space_id)
        if result is None and "56161" in err:
            print("LIB_ERR 同名文件存在但当前账号无管理员权限，无法覆盖；"
                  "未新建文件，避免产生重复条目。", err.splitlines()[0])
            return 1
    else:
        result, err = run_import(importer, path, None, args.space_id)

    if result is None:
        print("LIB_ERR", name, err.splitlines()[0] if err else "unknown")
        return 1

    node_id = result["node_block_id"]

    # 覆盖后复核：同名节点数量不应增加（除非库内原本就有重复）
    verify_nodes, _ = list_nodes(cli, args.space_id)
    found_nodes, _ = search_nodes(cli, name, args.space_id)
    final_dup = dup_count
    if verify_nodes is not None:
        # 与 --dry-run 的判定同口径：根目录列表 + 全库搜索合并，按节点 id 去重后计数
        merged, seen_ids = [], set()
        for n in list(verify_nodes) + list(found_nodes):
            nid = n.get("id")
            if nid and nid in seen_ids:
                continue
            if nid:
                seen_ids.add(nid)
            merged.append(n)
        final_dup = len([n for n in merged if is_same_file(n, name)])
        if dup_count and final_dup > dup_count and matched_by != "new":
            note = (note + "；" if note else "") + "检测到同名节点数量增加，请在资料库手动清理"

    state[name] = {"node": node_id, "sha256": digest,
                   "url": result.get("url", "")}
    save_state(state_path, state)
    print("LIB_OK", json.dumps({"action": "updated" if target else "created",
                                "file": name, "node": node_id,
                                "url": result.get("url", ""),
                                "matched_by": matched_by or "new",
                                "duplicates": final_dup,
                                "note": note}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
