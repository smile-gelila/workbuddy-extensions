# -*- coding: utf-8 -*-
"""印象笔记「更新时间同步」命令行工具。

子命令：
    status                            连通性自检（账号 / shard / 笔记本数 / 笔记总数）
    scan   [--page N] [--out DIR]     只读扫描，产出清单与统计
    apply  [...] [--apply]            预演 / 写回 updated = created
    rollback --log CSV [--apply]      按回滚日志恢复原值
    token  [--set VALUE]              查看 / 保存 Token
"""
import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import yx_client as yx  # noqa: E402
from evernote.edam.type.ttypes import Note  # noqa: E402

DEFAULT_OUT = os.path.join(os.path.dirname(HERE), "out")

BUCKETS = [
    ("≤1分钟", 60),
    ("1分钟–1小时", 3600),
    ("1小时–1天", 86400),
    ("1–7天", 7 * 86400),
    ("7–30天", 30 * 86400),
    ("30天–1年", 365 * 86400),
    ("1年以上", float("inf")),
]

CSV_FIELDS = [
    "guid", "title", "notebook",
    "created", "created_ms", "updated", "updated_ms",
    "delta_seconds", "direction", "usn",
]

ROLLBACK_FIELDS = [
    "guid", "title",
    "updated_before", "updated_before_ms", "target", "target_ms",
    "status", "updated_returned", "usn_after", "error",
]

# 服务端返回的 updated 与目标值的容差：只抵消毫秒取整/传输误差，超过即视为不一致并停。
RETURN_TOLERANCE_MS = 50


def bucket_of(sec):
    for name, limit in BUCKETS:
        if sec <= limit:
            return name
    return BUCKETS[-1][0]


def row_created_ms(r):
    if r.get("created_ms"):
        return int(r["created_ms"])
    return yx.str_to_ms(r["created"]) if r.get("created") else 0


def row_updated_ms(r):
    if r.get("updated_ms"):
        return int(r["updated_ms"])
    return yx.str_to_ms(r["updated"]) if r.get("updated") else 0


def write_csv(path, fields, rows):
    parent = os.path.dirname(path)
    if parent:  # 裸文件名时 dirname 为空，直接 makedirs('') 会报错
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def error_rec(guid, title, old_ms, new_ms, message, status="ERROR"):
    """ERROR 行：错误信息只写 error 列，绝不污染 updated_returned 时间戳列。"""
    return {
        "guid": guid, "title": title or "",
        "updated_before": yx.ms_to_str(old_ms) if old_ms > 0 else "",
        "updated_before_ms": old_ms if old_ms > 0 else "",
        "target": yx.ms_to_str(new_ms) if new_ms > 0 else "",
        "target_ms": new_ms if new_ms > 0 else "",
        "status": status, "updated_returned": "", "usn_after": "", "error": message,
    }


def write_updated(ns, token, guid, title, target_ms, tries=3):
    """带提交确认的写回。

    传输异常重试前先用 getNote 确认上一次是否已提交：若服务端 updated 已是目标值
    （按 RETURN_TOLERANCE_MS 容差判定），就不再重复提交（否则会白白把
    updateSequenceNum 再推高一次）。限流请求确定未被执行，无需回查，直接退避重试。
    返回值不一致由调用方按 RETURN_TOLERANCE_MS 判定并立即停止。鉴权类错误直接上抛。
    """
    note = Note()
    note.guid = guid
    note.title = title
    note.updated = target_ms
    last = None
    for attempt in range(tries):
        try:
            # tries=1：禁止 yx.call 内部盲目重试，提交确认由本函数统一负责。
            return yx.call(ns.updateNote, token, note, quiet=True, tries=1)
        except Exception as e:
            last = e
            if not yx.is_retryable(e):
                raise
            if not yx.is_rate_limited(e):
                cur = yx.call(ns.getNote, token, guid, False, False, False, False, quiet=True)
                if abs((cur.updated or 0) - target_ms) <= RETURN_TOLERANCE_MS:
                    return cur  # 上一次已提交，无需重试
            time.sleep(min(2 ** attempt, 5))
    raise last


# ------------------------------------------------------------ rollback 审计
def rollback_key(log_path, row):
    """幂等键：同一份日志里的同一条 GUID 只回滚一次。"""
    return f"{os.path.basename(log_path)}::{row.get('guid', '')}"


def load_applied(audit_path):
    keys = set()
    if os.path.exists(audit_path):
        with open(audit_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    keys.add(json.loads(line)["key"])
                except (ValueError, KeyError):
                    continue
    return keys


def mark_applied(audit_path, key, guid, log_path):
    """独立审计文件记录「已回滚」标记，避免重复回滚。"""
    parent = os.path.dirname(audit_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(audit_path, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "key": key, "guid": guid, "log": os.path.basename(log_path),
            "status": "已回滚", "rolled_back_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }, ensure_ascii=False) + "\n")
        f.flush()


# ------------------------------------------------------------------ status
def cmd_status(args):
    token, user, shard, ns = yx.connect()
    print(f"Token      : {yx.mask(token)}")
    print(f"配置文件   : {yx.CONFIG_PATH}")
    print(f"账号       : {user.username}")
    print(f"email      : {user.email or '-'}")
    print(f"shard      : {shard}")
    print(f"privilege  : {user.privilege}")
    nbs = yx.list_notebooks(ns, token)
    print(f"笔记本数   : {len(nbs)}")
    print(f"笔记总数   : {yx.count_notes(ns, token)}")


# -------------------------------------------------------------------- scan
def cmd_scan(args):
    out_dir = args.out or DEFAULT_OUT
    token, user, shard, ns = yx.connect()
    print(f"账号 {user.username}  shard={shard}")

    nb = {n.guid: n.name for n in yx.list_notebooks(ns, token)}
    print(f"笔记本 {len(nb)} 个，开始只读扫描 ...")

    meta_path = os.path.join(out_dir, "notes_meta.jsonl")
    diff_path = os.path.join(out_dir, "updated_ne_created.csv")
    summary_path = os.path.join(out_dir, "summary.json")
    os.makedirs(out_dir, exist_ok=True)

    stats = {
        "total": 0, "equal": 0, "gt": 0, "lt": 0, "invalid": 0,
        "gt_buckets": {b[0]: 0 for b in BUCKETS},
        "lt_buckets": {b[0]: 0 for b in BUCKETS},
        "nb_diff_gt": {}, "nb_diff_lt": {}, "min_created": None, "max_created": None,
    }
    rows = []

    def on_page(offset, got, total):
        print(f"  扫描 {offset + got}/{total} ...", flush=True)

    with open(meta_path, "w", encoding="utf-8") as mf:
        for n in yx.iter_note_meta(ns, token, page=args.page, on_page=on_page):
            stats["total"] += 1
            created = n.created or 0
            updated = n.updated or 0
            nb_name = nb.get(n.notebookGuid, "(未知)")

            mf.write(json.dumps({
                "guid": n.guid, "title": n.title or "", "notebook": nb_name,
                "created": created, "updated": updated, "usn": n.updateSequenceNum,
            }, ensure_ascii=False) + "\n")

            if created > 0:
                stats["min_created"] = created if stats["min_created"] is None else min(stats["min_created"], created)
                stats["max_created"] = created if stats["max_created"] is None else max(stats["max_created"], created)

            if created <= 0 or updated <= 0:
                # 时间戳缺失/非法无法判断方向，单独计数，不混进 updated>created 的差值分布。
                stats["invalid"] += 1
                continue

            delta = updated - created
            if delta == 0:
                stats["equal"] += 1
                continue

            sec = abs(delta) / 1000.0
            if delta > 0:
                stats["gt"] += 1
                stats["gt_buckets"][bucket_of(sec)] += 1
            else:
                stats["lt"] += 1
                stats["lt_buckets"][bucket_of(sec)] += 1
            nb_key = "nb_diff_gt" if delta > 0 else "nb_diff_lt"
            stats[nb_key][nb_name] = stats[nb_key].get(nb_name, 0) + 1

            rows.append({
                "guid": n.guid,
                "title": n.title or "",
                "notebook": nb_name,
                "created": yx.ms_to_str(created),
                "created_ms": created,
                "updated": yx.ms_to_str(updated),
                "updated_ms": updated,
                "delta_seconds": int(delta / 1000),
                "direction": "updated>created" if delta > 0 else "updated<created",
                "usn": n.updateSequenceNum,
            })

    rows.sort(key=lambda r: r["created"], reverse=True)
    write_csv(diff_path, CSV_FIELDS, rows)

    summary = {
        "account": user.username, "shard": shard,
        "total_notes": stats["total"], "equal": stats["equal"],
        "updated_gt_created": stats["gt"], "updated_lt_created": stats["lt"],
        "invalid_time": stats["invalid"],
        "diff_total": len(rows),
        "gt_buckets": stats["gt_buckets"], "lt_buckets": stats["lt_buckets"],
        "top_notebooks": {
            "updated>created": sorted(stats["nb_diff_gt"].items(), key=lambda x: -x[1])[:15],
            "updated<created": sorted(stats["nb_diff_lt"].items(), key=lambda x: -x[1])[:15],
        },
        "created_range": [yx.ms_to_str(stats["min_created"]), yx.ms_to_str(stats["max_created"])],
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 46)
    print(f"笔记总数        : {stats['total']}")
    print(f"created=updated : {stats['equal']}")
    print(f"updated>created : {stats['gt']}")
    print(f"updated<created : {stats['lt']}")
    if stats["invalid"]:
        print(f"时间戳无效      : {stats['invalid']}（created/updated<=0，已排除，不进入清单）")
    print(f"需要处理合计    : {len(rows)}")
    for label, key in (("updated>created", "gt_buckets"), ("updated<created", "lt_buckets")):
        if any(stats[key].values()):
            print(f"\n[{label} 差值分布]")
            for name, _ in BUCKETS:
                if stats[key][name]:
                    print(f"  {name:<12}: {stats[key][name]}")
    for label, key in (("updated>created", "nb_diff_gt"), ("updated<created", "nb_diff_lt")):
        if stats[key]:
            print(f"\n[{label} 差异最多的笔记本]")
            for name, c in summary["top_notebooks"][label]:
                print(f"  {c:>5}  {name}")
    print(f"\n创建时间范围: {summary['created_range'][0]} ~ {summary['created_range'][1]}")
    print(f"清单      : {diff_path}")
    print(f"统计      : {summary_path}")
    print(f"元数据    : {meta_path}")


# ------------------------------------------------------------------- apply
def cmd_apply(args):
    out_dir = args.out or DEFAULT_OUT
    src = args.src or os.path.join(out_dir, "updated_ne_created.csv")
    if not os.path.exists(src):
        print(f"找不到清单 {src}，请先运行 `scan`。")
        return 1
    rows = read_csv(src)

    picked = []
    invalid = []
    for r in rows:
        created_ms = row_created_ms(r)
        updated_ms = row_updated_ms(r)
        delta = updated_ms - created_ms
        if args.only == "gt" and delta <= 0:
            continue
        if args.only == "lt" and delta >= 0:
            continue
        if args.notebook and args.notebook.lower() not in (r.get("notebook") or "").lower():
            continue
        if created_ms <= 0 or updated_ms <= 0:
            # 时间戳异常条目同样受 --only / --notebook 约束，不会越过筛选条件被记进日志。
            invalid.append(r)
            continue
        days = abs(delta) / 86400000.0
        if args.min_delta_days is not None and days < args.min_delta_days:
            continue
        if args.max_delta_days is not None and days > args.max_delta_days:
            continue
        picked.append(r)
    if args.limit:
        picked = picked[: args.limit]

    for r in invalid:
        print(f"[ERROR] {r.get('title') or r['guid']}：created/updated 时间戳无效（<=0），跳过该条。")
    msg = f"清单 {len(rows)} 条，筛选后 {len(picked)} 条"
    if invalid:
        msg += f"（另有 {len(invalid)} 条时间戳无效）"
    print(msg)
    if not picked:
        print("没有符合条件的笔记。")
        return 0

    token, user, shard, ns = yx.connect()
    print(f"账号 {user.username}  shard={shard}  模式：{'写回' if args.apply else '预演（不写库）'}\n")

    ok = skipped = fail = 0
    processed = 0
    aborted = None
    # 毫秒级时间戳 + 'x' 独占创建：同一秒内多次 apply 也不会覆盖既有回滚日志。
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    log_path = os.path.join(out_dir, f"rollback_{stamp}.csv")
    log = None
    w = None
    if args.apply:
        os.makedirs(out_dir, exist_ok=True)
        log = open(log_path, "x", encoding="utf-8-sig", newline="")
        w = csv.DictWriter(log, fieldnames=ROLLBACK_FIELDS)
        w.writeheader()
        for r in invalid:
            fail += 1
            w.writerow(error_rec(
                r["guid"], (r.get("title") or "").strip(),
                row_updated_ms(r), row_created_ms(r),
                "created/updated 时间戳无效（<=0），拒绝写回 epoch 0",
            ))
        log.flush()

    auth_error = None
    for i, r in enumerate(picked, 1):
        processed = i
        guid = r["guid"]
        old_ms = row_updated_ms(r)
        new_ms = row_created_ms(r)
        title = (r.get("title") or "").strip()

        print(f"[{i}/{len(picked)}] {title or '(无标题)'}  「{r.get('notebook','-')}」")
        # 终端预览按本机时区显示并带 UTC 偏移，便于直接对照印象笔记客户端；CSV 仍存 UTC。
        print(f"    updated: {yx.ms_to_local_str(old_ms)}  ->  {yx.ms_to_local_str(new_ms)}")

        if not args.apply:
            continue

        if new_ms <= 0:
            fail += 1
            w.writerow(error_rec(guid, title, old_ms, new_ms, "created 时间戳无效（<=0），拒绝写回 epoch 0"))
            log.flush()
            print("    ERROR: created 时间戳无效（<=0），跳过。")
            continue

        rec = error_rec(guid, title, old_ms, new_ms, "")
        rec["status"] = ""
        try:
            # 回滚快照取写回前的实测值：扫描与 apply 之间笔记可能已被改动。
            full = yx.call(ns.getNote, token, guid, False, False, False, False, quiet=True)
            current_ms = full.updated or 0
            full_title = (full.title or "").strip()
            if full_title:
                title = full_title
                rec["title"] = title
            if not title:
                raise ValueError("标题为空，无法安全写回")
            if current_ms <= 0:
                raise ValueError("getNote 返回的当前 updated 无效（<=0），无法生成回滚快照")
            rec["updated_before"] = yx.ms_to_str(current_ms)
            rec["updated_before_ms"] = current_ms

            if abs(current_ms - new_ms) <= RETURN_TOLERANCE_MS:
                # 幂等：服务端已是目标值（上次已写入/已修复），不再 updateNote，避免白涨 USN。
                rec.update({
                    "status": "SKIP",
                    "updated_returned": yx.ms_to_str(current_ms),
                    "usn_after": full.updateSequenceNum,
                    "error": "",
                })
                w.writerow(rec)
                log.flush()
                skipped += 1
                print("    跳过：服务端 updated 已是目标值，无需写回。")
                continue

            if abs(current_ms - old_ms) > RETURN_TOLERANCE_MS:
                print(f"    提示：扫描后 updated 已变化，实测当前值为 {yx.ms_to_local_str(current_ms)}，"
                      f"将以此生成回滚快照。")

            ret = write_updated(ns, token, guid, title, new_ms)
            got = ret.updated or 0
            good = abs(got - new_ms) <= RETURN_TOLERANCE_MS
            rec.update({
                "status": "OK" if good else "MISMATCH",
                "updated_returned": yx.ms_to_str(got),
                "usn_after": ret.updateSequenceNum,
                "error": "" if good else (
                    f"服务端返回 {got} 与目标 {new_ms} 偏差超过 {RETURN_TOLERANCE_MS}ms"),
            })
            w.writerow(rec)
            log.flush()

            if good:
                ok += 1
                print(f"    OK  服务端返回 {yx.ms_to_local_str(got)}")
            else:
                fail += 1
                aborted = "服务端返回的 updated 与目标值不一致"
                print(f"    失败：服务端返回 {yx.ms_to_local_str(got)}，未保留指定值。中止后续写入。")
                break
        except yx.AuthError as e:
            # 鉴权类错误全局中止：不逐条遍历、不 sleep。
            auth_error = str(e)
            fail += 1
            rec["status"] = "AUTH_ABORT"
            rec["error"] = auth_error
            w.writerow(rec)
            log.flush()
            print(f"    鉴权失败，全局中止：{auth_error}")
            break
        except Exception as e:
            fail += 1
            rec["status"] = f"ERROR: {type(e).__name__}"
            rec["error"] = str(e)[:160]
            w.writerow(rec)
            log.flush()
            print(f"    异常：{type(e).__name__} {e}")
        if i < len(picked):
            time.sleep(args.interval)

    if log:
        log.close()
    print("\n" + "=" * 46)
    if auth_error:
        print(f"[中止] 鉴权失败：{auth_error}")
        print("根因：Token 无效/过期或权限不足；请重新生成 Token 并执行 `token --set`。")
        print(f"中止前已成功写回 {ok} 条；回滚日志：{log_path}")
        return 1
    if args.apply:
        if aborted:
            print(f"[中止] {aborted}；已处理 {processed}/{len(picked)} 条，后续未写入。")
        print(f"成功 {ok} / 跳过 {skipped} / 失败 {fail} / 选中 {len(picked)}")
        print(f"回滚日志：{log_path}")
    else:
        print(f"预演完成，共 {len(picked)} 条待改。确认后加 --apply 执行。")
    return 0


# ---------------------------------------------------------------- rollback
def cmd_rollback(args):
    log_path = args.log
    if not os.path.exists(log_path):
        print(f"找不到回滚日志 {log_path}")
        return 1
    rows = read_csv(log_path)
    rows = [r for r in rows if (r.get("status") or "").startswith(("OK", "MISMATCH"))]
    if not rows:
        print("日志里没有可回滚的成功记录。")
        return 0

    out_dir = args.out or DEFAULT_OUT
    audit_path = os.path.join(out_dir, "rollback_applied.jsonl")
    applied = load_applied(audit_path) if args.apply else set()
    todo = [r for r in rows if rollback_key(log_path, r) not in applied]
    print(f"日志 {len(rows)} 条，已回滚跳过 {len(rows) - len(todo)} 条，本次待处理 {len(todo)} 条")
    if not todo:
        print("没有需要回滚的记录（幂等保护）。")
        return 0

    token, user, shard, ns = yx.connect()
    print(f"账号 {user.username}  回滚 {len(todo)} 条  模式：{'写回' if args.apply else '预演'}\n")

    ok = skipped = fail = 0
    processed = 0
    aborted = None
    auth_error = None
    for i, r in enumerate(todo, 1):
        processed = i
        guid = r["guid"]
        # 缺毫秒原值时直接跳过并报错，不再用字符串回退猜测时区。
        if not (r.get("updated_before_ms") or "").strip():
            fail += 1
            print(f"[{i}/{len(todo)}] {guid}  ERROR: 缺少 updated_before_ms，跳过（无法安全恢复）")
            continue
        try:
            back = int(r["updated_before_ms"])
        except ValueError:
            fail += 1
            print(f"[{i}/{len(todo)}] {guid}  ERROR: updated_before_ms 非法，跳过")
            continue
        if back <= 0:
            fail += 1
            print(f"[{i}/{len(todo)}] {guid}  ERROR: updated_before_ms<=0，跳过")
            continue
        title = (r.get("title") or "").strip()
        print(f"[{i}/{len(todo)}] {title or '(无标题)'}  ->  {yx.ms_to_local_str(back)}")
        if not args.apply:
            continue
        key = rollback_key(log_path, r)
        try:
            # 回滚前先核对服务端当前状态：只恢复「仍处于 apply 写回值」的笔记，
            # 避免把写回之后用户又编辑过的新修改时间覆盖成旧值。
            full = yx.call(ns.getNote, token, guid, False, False, False, False, quiet=True)
            cur_ms = full.updated or 0
            if not title:
                title = (full.title or "").strip()
            if not title:
                raise ValueError("标题为空，无法安全回滚")
            if cur_ms <= 0:
                raise ValueError("getNote 返回的当前 updated 无效（<=0），无法核对当前状态")
            if abs(cur_ms - back) <= RETURN_TOLERANCE_MS:
                # 已是原值（例如上一次回滚已成功但审计未落盘）：只补审计，不再写库涨 USN。
                skipped += 1
                mark_applied(audit_path, key, guid, log_path)
                print(f"    已是原值 {yx.ms_to_local_str(cur_ms)}，无需写回（已记审计）")
                continue
            if (r.get("status") or "").strip() == "OK":
                raw_target = (r.get("target_ms") or "").strip()
                try:
                    target_ms = int(raw_target) if raw_target else 0
                except ValueError:
                    target_ms = 0
                if target_ms <= 0:
                    raise ValueError("回滚日志缺少 target_ms，无法确认笔记未被后续修改，拒绝覆盖")
                if abs(cur_ms - target_ms) > RETURN_TOLERANCE_MS:
                    fail += 1
                    print(f"    跳过：当前 updated {yx.ms_to_local_str(cur_ms)} 与 apply 写回值 "
                          f"{yx.ms_to_local_str(target_ms)} 不一致，笔记在写回后又被修改，拒绝覆盖。")
                    continue
            ret = write_updated(ns, token, guid, title, back)
            got = ret.updated or 0
            if abs(got - back) <= RETURN_TOLERANCE_MS:
                ok += 1
                mark_applied(audit_path, key, guid, log_path)
                print(f"    OK  {yx.ms_to_local_str(got)}")
            else:
                fail += 1
                aborted = "服务端未保留回滚目标值"
                print(f"    未保留：{yx.ms_to_local_str(got)}（偏差超过 {RETURN_TOLERANCE_MS}ms），中止后续回滚。")
                break
        except yx.AuthError as e:
            auth_error = str(e)
            fail += 1
            print(f"    鉴权失败，全局中止：{auth_error}")
            break
        except Exception as e:
            fail += 1
            print(f"    异常：{type(e).__name__} {e}")
        if i < len(todo):
            time.sleep(args.interval)

    print("\n" + "=" * 46)
    if auth_error:
        print(f"[中止] 鉴权失败：{auth_error}")
        print("根因：Token 无效/过期或权限不足；请重新生成 Token 并执行 `token --set`。")
        return 1
    if args.apply:
        if aborted:
            print(f"[中止] {aborted}；已处理 {processed}/{len(todo)} 条，后续未写入。")
        print(f"成功 {ok} / 跳过 {skipped} / 失败 {fail} / 本次 {len(todo)}（审计文件：{audit_path}）")
    else:
        print(f"预演完成，共 {len(todo)} 条。确认后加 --apply。")
    return 0


# ------------------------------------------------------------------- token
def cmd_token(args):
    if args.set:
        path = yx.save_token(args.set)
        print(f"Token 已保存到 {path}（{yx.mask(args.set)}）")
        return 0
    tok = yx.load_token()
    print(f"配置文件 : {yx.CONFIG_PATH}")
    print(f"已配置   : {'是' if tok else '否'}  {yx.mask(tok)}")
    if not tok:
        print("\n获取地址 : https://app.yinxiang.com/api/DeveloperToken.action")
        print("保存方式 : python scripts/notes_time.py token --set \"S=sX:U=...\"")
    return 0


def build_parser():
    p = argparse.ArgumentParser(
        prog="notes_time.py",
        description="印象笔记：找出 updated != created 的笔记，并批量把 updated 同步为 created",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="连通性自检").set_defaults(func=cmd_status)

    sp = sub.add_parser("scan", help="只读扫描，出清单与统计")
    sp.add_argument("--page", type=int, default=100, help="每页条数（默认 100）")
    sp.add_argument("--out", default=None, help="输出目录（默认 <skill>/out）")
    sp.set_defaults(func=cmd_scan)

    ap = sub.add_parser("apply", help="预演 / 写回 updated = created")
    ap.add_argument("--out", default=None, help="产物目录（默认 <skill>/out；回滚日志写到这里）")
    ap.add_argument("--from", dest="src", default=None, help="清单 CSV（默认上一次 scan 的结果）")
    ap.add_argument("--only", choices=["gt", "lt", "any"], default="gt",
                    help="只处理 updated>created(gt，默认) / updated<created(lt) / 全部(any)")
    ap.add_argument("--min-delta-days", type=float, default=None, help="最小差值（天），小于此值跳过")
    ap.add_argument("--max-delta-days", type=float, default=None, help="最大差值（天）")
    ap.add_argument("--notebook", default=None, help="只处理笔记本名包含该字符串的笔记")
    ap.add_argument("--limit", type=int, default=None, help="最多处理 N 条")
    ap.add_argument("--interval", type=float, default=0.5, help="每条之间的间隔秒数（默认 0.5）")
    ap.add_argument("--apply", action="store_true", help="真正写回（不加则只预演）")
    ap.set_defaults(func=cmd_apply)

    rp = sub.add_parser("rollback", help="按回滚日志恢复原值")
    rp.add_argument("--log", required=True, help="rollback_*.csv 路径")
    rp.add_argument("--out", default=None, help="审计文件目录（默认 <skill>/out）")
    rp.add_argument("--interval", type=float, default=0.5)
    rp.add_argument("--apply", action="store_true", help="真正写回（不加则只预演）")
    rp.set_defaults(func=cmd_rollback)

    tp = sub.add_parser("token", help="查看 / 保存 Token")
    tp.add_argument("--set", default=None, help="保存新的 Token")
    tp.set_defaults(func=cmd_token)

    return p


def main():
    args = build_parser().parse_args()
    try:
        return args.func(args) or 0
    except Exception as e:
        print(f"\n[错误] {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
