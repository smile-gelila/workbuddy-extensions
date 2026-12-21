# -*- coding: utf-8 -*-
"""离线自测：用内存假 NoteStore 覆盖关键逻辑，不需要 Token、不访问网络。

运行：python tests/test_offline.py
依赖：scripts/requirements.txt 中的 evernote3 与 thrift（无需登录）。
"""
import contextlib
import csv
import io
import json
import os
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import notes_time as nt  # noqa: E402
import yx_client as yx  # noqa: E402
from evernote.edam.type.ttypes import Note  # noqa: E402
from thrift.transport import TTransport  # noqa: E402

BASE = 1_700_000_000_000  # 2023-11-14 22:13:20 UTC，整秒毫秒值
DAY = 86400_000


# ------------------------------------------------------------------ helpers
class BytesTransport(TTransport.TTransportBase):
    """thrift 0.16 的 TMemoryBuffer 在 Python 3 下用 StringIO，不能用 bytes，这里自备。"""

    def __init__(self, data=b""):
        self._buf = io.BytesIO(data)

    def read(self, sz):
        return self._buf.read(sz)

    def readAll(self, sz):
        data = self._buf.read(sz)
        if len(data) < sz:
            raise TTransport.TTransportException(TTransport.TTransportException.END_OF_FILE)
        return data

    def write(self, buf):
        self._buf.write(buf)

    def flush(self):
        pass

    def getvalue(self):
        return self._buf.getvalue()


def csv_row(guid, title, notebook, created_ms, updated_ms):
    delta = updated_ms - created_ms
    return {
        "guid": guid, "title": title, "notebook": notebook,
        "created": yx.ms_to_str(created_ms) if created_ms > 0 else "",
        "created_ms": created_ms if created_ms > 0 else "",
        "updated": yx.ms_to_str(updated_ms) if updated_ms > 0 else "",
        "updated_ms": updated_ms if updated_ms > 0 else "",
        "delta_seconds": int(delta / 1000),
        "direction": "updated>created" if delta > 0 else "updated<created",
        "usn": 1,
    }


def write_rows(out_dir, rows):
    nt.write_csv(os.path.join(out_dir, "updated_ne_created.csv"), nt.CSV_FIELDS, rows)


def run_cli(argv):
    buf = io.StringIO()
    args = nt.build_parser().parse_args(argv)
    if hasattr(args, "interval"):
        args.interval = 0
    with contextlib.redirect_stdout(buf):
        rc = args.func(args) or 0  # 与 main() 的 `args.func(args) or 0` 保持一致
    return rc, buf.getvalue()


def rollback_logs(out_dir):
    return sorted(
        os.path.join(out_dir, f) for f in os.listdir(out_dir)
        if f.startswith("rollback_") and f.endswith(".csv")
    )


def read_rows(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def fake_connect(store):
    return mock.patch.object(
        nt.yx, "connect",
        return_value=("tok", SimpleNamespace(username="tester"), "s1", store),
    )


class FakeStore:
    """可编程的 NoteStore 替身：只实现 getNote / updateNote。"""

    def __init__(self, records):
        self.notes = {
            r["guid"]: {"guid": r["guid"], "title": r["title"], "created": r["created"],
                        "updated": r["updated"], "usn": 100 + i}
            for i, r in enumerate(records)
        }
        self.usn = 100 + len(records)
        self.update_calls = []
        self.get_calls = []
        self.fail_mode = None       # None | "reject_once" | "commit_then_lost"
        self._failed_once = False
        self.round_ms = 0           # 模拟服务端返回值与目标的固定偏差
        self.auth_fail_guid = None

    def _view(self, rec):
        return SimpleNamespace(
            guid=rec["guid"], title=rec["title"], created=rec["created"],
            updated=rec["updated"], updateSequenceNum=rec["usn"], notebookGuid="nb1",
        )

    def getNote(self, token, guid, *flags):
        self.get_calls.append(guid)
        return self._view(self.notes[guid])

    def updateNote(self, token, note):
        self.update_calls.append((note.guid, note.title, note.updated))
        if self.auth_fail_guid == note.guid:
            raise yx.AuthError("鉴权失败(errorCode=9)：simulated")
        if self.fail_mode and not self._failed_once:
            self._failed_once = True
            if self.fail_mode == "reject_once":
                raise TTransport.TTransportException("simulated rejected")
            if self.fail_mode == "commit_then_lost":
                self._apply(note)  # 已提交但响应丢失
                raise TTransport.TTransportException("simulated lost response")
        return self._apply(note)

    def _apply(self, note):
        rec = self.notes[note.guid]
        if note.title:
            rec["title"] = note.title
        rec["updated"] = note.updated + self.round_ms
        self.usn += 1
        rec["usn"] = self.usn
        return self._view(rec)


class MetaStore:
    """findNotesMetadata 替身，可模拟扫描期间 offset 漂移。"""

    def __init__(self, records, drift=None):
        self.records = records  # 有序列表（模拟按 updated 倒序）
        self.drift = drift      # None | "once" | "forever"
        self.drift_done = False
        self.calls = 0

    def _meta(self, r):
        return SimpleNamespace(
            guid=r["guid"], title=r["title"], created=r["created"], updated=r["updated"],
            notebookGuid="nb1", updateSequenceNum=1,
        )

    def findNotesMetadata(self, token, flt, offset, page, spec):
        self.calls += 1
        total = len(self.records)
        if offset == 0:
            chunk = self.records[0:page]
        elif self.drift and (self.drift == "forever" or not self.drift_done):
            if self.drift == "once":
                self.drift_done = True
            # 第一条被更新后跳到列表头部：offset 位置重复出现第 2 条，真实第 3 条被挤掉
            chunk = [self.records[1]][:page]
        else:
            chunk = self.records[offset:offset + page]
        return SimpleNamespace(totalNotes=total, notes=[self._meta(r) for r in chunk])


class ScanStore(MetaStore):
    def listNotebooks(self, token):
        return [SimpleNamespace(guid="nb1", name="测试本")]


# ------------------------------------------------------------------- tests
class ProtocolTests(unittest.TestCase):
    def test_note_roundtrip_with_compat_protocol(self):
        n = Note()
        n.guid = "guid-1"
        n.title = "中文标题 / emoji"
        n.updated = BASE + 123
        w = yx._CompatBinaryProtocol(BytesTransport())
        n.write(w)
        raw = w.trans.getvalue()

        n2 = Note()
        r = yx._CompatBinaryProtocol(BytesTransport(raw))
        n2.read(r)
        self.assertEqual(n2.guid, "guid-1")
        self.assertEqual(n2.title, "中文标题 / emoji")
        self.assertEqual(n2.updated, BASE + 123)
        self.assertIsNone(n2.content)


class PaginationTests(unittest.TestCase):
    def _records(self):
        return [
            {"guid": f"g{i}", "title": f"n{i}", "created": BASE, "updated": BASE + i * 1000}
            for i in range(3)
        ]

    def test_detects_offset_drift_and_restarts(self):
        store = MetaStore(self._records(), drift="once")
        got = list(yx.iter_note_meta(store, "tok", page=2))
        self.assertEqual([n.guid for n in got], ["g0", "g1", "g2"])
        self.assertEqual(store.calls, 4)  # 漂移一轮（2 次调用）+ 重扫成功（2 次调用）

    def test_persistent_drift_raises(self):
        store = MetaStore(self._records(), drift="forever")
        with self.assertRaises(RuntimeError):
            list(yx.iter_note_meta(store, "tok", page=2, max_restarts=3))
        self.assertEqual(store.calls, 6)

    def test_empty_account(self):
        store = MetaStore([], drift=None)
        self.assertEqual(list(yx.iter_note_meta(store, "tok", page=2)), [])


class TimeHelperTests(unittest.TestCase):
    def test_bucket_boundaries(self):
        self.assertEqual(nt.bucket_of(0), "≤1分钟")
        self.assertEqual(nt.bucket_of(60), "≤1分钟")
        self.assertEqual(nt.bucket_of(61), "1分钟–1小时")
        self.assertEqual(nt.bucket_of(86400), "1小时–1天")
        self.assertEqual(nt.bucket_of(10 * 365 * 86400), "1年以上")

    def test_local_str_has_offset_and_utc_roundtrip(self):
        s = yx.ms_to_local_str(BASE)
        self.assertIn("UTC", s)
        self.assertTrue(s.startswith("20"))
        self.assertEqual(yx.str_to_ms(yx.ms_to_str(BASE)), BASE)
        self.assertEqual(yx.ms_to_local_str(0), "")
        self.assertEqual(yx.ms_to_str(0), "")


class ScanTests(unittest.TestCase):
    def test_scan_classifies_invalid_time_separately(self):
        records = [
            {"guid": "eq", "title": "相等", "created": BASE, "updated": BASE},
            {"guid": "gt", "title": "晚于", "created": BASE - DAY, "updated": BASE},
            {"guid": "lt", "title": "早于", "created": BASE, "updated": BASE - DAY},
            {"guid": "bad1", "title": "缺创建", "created": 0, "updated": BASE},
            {"guid": "bad2", "title": "缺更新", "created": BASE, "updated": 0},
        ]
        store = ScanStore(records)
        with tempfile.TemporaryDirectory() as tmp, fake_connect(store):
            rc, out = run_cli(["scan", "--out", tmp, "--page", "100"])
            self.assertEqual(rc, 0)
            with open(os.path.join(tmp, "summary.json"), "r", encoding="utf-8") as f:
                summary = json.load(f)
            rows = read_rows(os.path.join(tmp, "updated_ne_created.csv"))
            with open(os.path.join(tmp, "notes_meta.jsonl"), "r", encoding="utf-8") as f:
                meta = [json.loads(line) for line in f if line.strip()]
        self.assertEqual(summary["total_notes"], 5)
        self.assertEqual(summary["equal"], 1)
        self.assertEqual(summary["updated_gt_created"], 1)
        self.assertEqual(summary["updated_lt_created"], 1)
        self.assertEqual(summary["invalid_time"], 2)
        self.assertEqual(summary["diff_total"], 2)
        self.assertEqual({r["guid"] for r in rows}, {"gt", "lt"})
        self.assertEqual(len(meta), 5)
        self.assertIn("时间戳无效", out)


class ApplyTests(unittest.TestCase):
    def test_preview_and_filters_keep_invalid_rows_scoped(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_rows(tmp, [
                csv_row("g1", "工作笔记", "工作", BASE, BASE + 2 * DAY),
                csv_row("g2", "生活-缺创建", "生活", 0, BASE + DAY),
                csv_row("g3", "工作-缺更新", "工作", BASE, 0),
            ])
            store = FakeStore([])
            with fake_connect(store) as conn:
                rc, out = run_cli(["apply", "--out", tmp, "--notebook", "工作"])
                self.assertEqual(rc, 0)
                self.assertIn("筛选后 1 条", out)
                self.assertNotIn("时间戳无效", out)
                self.assertEqual(store.update_calls, [])
                self.assertEqual(rollback_logs(tmp), [])

                rc, out = run_cli(["apply", "--out", tmp, "--only", "any", "--notebook", "生活"])
                self.assertEqual(rc, 0)
                self.assertIn("时间戳无效", out)
                self.assertIn("筛选后 0 条", out)
                self.assertEqual(conn.call_count, 1)  # 第二次全是无效条目，不连接账号
            self.assertEqual(store.update_calls, [])

    def test_apply_writes_logs_and_second_run_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_rows(tmp, [
                csv_row("g1", "笔记一", "工作", BASE, BASE + 5 * DAY),
                csv_row("g2", "笔记二", "生活", BASE, BASE + 3 * DAY),
            ])
            store = FakeStore([
                {"guid": "g1", "title": "笔记一", "created": BASE, "updated": BASE + 5 * DAY},
                {"guid": "g2", "title": "笔记二", "created": BASE, "updated": BASE + 3 * DAY},
            ])
            with fake_connect(store), mock.patch("time.sleep"):
                rc, out = run_cli(["apply", "--out", tmp, "--apply"])
            self.assertEqual(rc, 0)
            self.assertEqual(len(store.update_calls), 2)
            self.assertEqual(store.notes["g1"]["updated"], BASE)
            self.assertEqual(store.notes["g2"]["updated"], BASE)
            self.assertIn("UTC", out)  # 终端预览使用带偏移的本地时间
            self.assertIn("成功 2 / 跳过 0 / 失败 0", out)

            logs = rollback_logs(tmp)
            self.assertEqual(len(logs), 1)
            log_rows = read_rows(logs[0])
            self.assertEqual([r["status"] for r in log_rows], ["OK", "OK"])
            self.assertEqual(int(log_rows[0]["updated_before_ms"]), BASE + 5 * DAY)
            self.assertEqual(int(log_rows[0]["target_ms"]), BASE)
            self.assertEqual(log_rows[0]["updated_returned"], yx.ms_to_str(BASE))

            time.sleep(0.01)  # 避免同一毫秒生成同名日志（脚本本身用 'x' 独占创建，不会覆盖）
            with fake_connect(store), mock.patch("time.sleep"):
                rc, out = run_cli(["apply", "--out", tmp, "--apply"])
            self.assertEqual(rc, 0)
            self.assertEqual(len(store.update_calls), 2)  # 幂等：已是目标值不再 updateNote
            self.assertIn("成功 0 / 跳过 2 / 失败 0", out)
            logs = rollback_logs(tmp)
            self.assertEqual(len(logs), 2)
            skip_rows = read_rows(logs[-1])
            self.assertEqual([r["status"] for r in skip_rows], ["SKIP", "SKIP"])

    def test_mismatch_aborts_remaining(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_rows(tmp, [
                csv_row("g1", "笔记一", "工作", BASE, BASE + DAY),
                csv_row("g2", "笔记二", "工作", BASE, BASE + 2 * DAY),
            ])
            store = FakeStore([
                {"guid": "g1", "title": "笔记一", "created": BASE, "updated": BASE + DAY},
                {"guid": "g2", "title": "笔记二", "created": BASE, "updated": BASE + 2 * DAY},
            ])
            store.round_ms = 5000  # 超过 50ms 容差 → MISMATCH
            with fake_connect(store), mock.patch("time.sleep"):
                rc, out = run_cli(["apply", "--out", tmp, "--apply"])
            self.assertEqual(rc, 0)
            self.assertEqual(len(store.update_calls), 1)  # 第二条不再写
            self.assertEqual(store.notes["g2"]["updated"], BASE + 2 * DAY)
            self.assertIn("已处理 1/2 条", out)
            rows = read_rows(rollback_logs(tmp)[0])
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["status"], "MISMATCH")
            self.assertEqual(yx.str_to_ms(rows[0]["updated_returned"]), BASE + 5000)

    def test_auth_error_aborts_globally(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_rows(tmp, [
                csv_row("g1", "笔记一", "工作", BASE, BASE + DAY),
                csv_row("g2", "笔记二", "工作", BASE, BASE + 2 * DAY),
            ])
            store = FakeStore([
                {"guid": "g1", "title": "笔记一", "created": BASE, "updated": BASE + DAY},
                {"guid": "g2", "title": "笔记二", "created": BASE, "updated": BASE + 2 * DAY},
            ])
            store.auth_fail_guid = "g1"
            with fake_connect(store), mock.patch("time.sleep"):
                rc, out = run_cli(["apply", "--out", tmp, "--apply"])
            self.assertEqual(rc, 1)
            self.assertEqual(len(store.update_calls), 1)
            rows = read_rows(rollback_logs(tmp)[0])
            self.assertEqual(rows[0]["status"], "AUTH_ABORT")
            self.assertIn("鉴权失败", out)

    def test_write_updated_confirms_commit_with_tolerance(self):
        store = FakeStore([{"guid": "g1", "title": "笔记一", "created": BASE, "updated": BASE + DAY}])
        store.fail_mode = "commit_then_lost"
        store.round_ms = 20  # 在 50ms 容差内的服务端取整
        with mock.patch("time.sleep"):
            ret = nt.write_updated(store, "tok", "g1", "笔记一", BASE)
        self.assertEqual(len(store.update_calls), 1)  # 识别出上一次已提交，不重复写
        self.assertEqual(ret.updated, BASE + 20)

    def test_write_updated_retries_when_not_committed(self):
        store = FakeStore([{"guid": "g1", "title": "笔记一", "created": BASE, "updated": BASE + DAY}])
        store.fail_mode = "reject_once"
        with mock.patch("time.sleep"):
            ret = nt.write_updated(store, "tok", "g1", "笔记一", BASE)
        self.assertEqual(len(store.update_calls), 2)
        self.assertEqual(ret.updated, BASE)


class RollbackTests(unittest.TestCase):
    def test_rollback_restores_skips_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [
                csv_row("g1", "正常", "工作", BASE, BASE + 2 * DAY),
                csv_row("g2", "写回后被编辑", "工作", BASE, BASE + 3 * DAY),
                csv_row("g3", "已是原值", "工作", BASE, BASE + 4 * DAY),
            ]
            records = [
                {"guid": "g1", "title": "正常", "created": BASE, "updated": BASE + 2 * DAY},
                {"guid": "g2", "title": "写回后被编辑", "created": BASE, "updated": BASE + 3 * DAY},
                {"guid": "g3", "title": "已是原值", "created": BASE, "updated": BASE + 4 * DAY},
            ]
            write_rows(tmp, rows)
            store = FakeStore(records)
            with fake_connect(store), mock.patch("time.sleep"):
                rc, out = run_cli(["apply", "--out", tmp, "--apply"])
            self.assertEqual(rc, 0)
            self.assertIn("成功 3", out)
            log = rollback_logs(tmp)[0]

            # 写回后：g2 被用户重新编辑；g3 已被恢复成原值（模拟审计未落盘或手工恢复）
            store.notes["g2"]["updated"] = BASE + DAY // 2
            store.notes["g3"]["updated"] = BASE + 4 * DAY
            store.update_calls.clear()
            store.get_calls.clear()

            with fake_connect(store), mock.patch("time.sleep"):
                rc, out = run_cli(["rollback", "--log", log, "--out", tmp, "--apply"])
            self.assertEqual(rc, 0)
            self.assertEqual(store.notes["g1"]["updated"], BASE + 2 * DAY)          # 正常恢复
            self.assertEqual(store.notes["g2"]["updated"], BASE + DAY // 2)        # 冲突：拒绝覆盖
            self.assertEqual(store.notes["g3"]["updated"], BASE + 4 * DAY)         # 已是原值：不再写
            self.assertEqual([c[0] for c in store.update_calls], ["g1"])
            self.assertIn("成功 1 / 跳过 1 / 失败 1", out)
            self.assertIn("拒绝覆盖", out)

            with open(os.path.join(tmp, "rollback_applied.jsonl"), "r", encoding="utf-8") as f:
                audited = {json.loads(line)["guid"] for line in f if line.strip()}
            self.assertEqual(audited, {"g1", "g3"})

            # 再跑一次：已审计的跳过，g2 仍冲突拒绝，不产生任何新写入
            store.update_calls.clear()
            with fake_connect(store), mock.patch("time.sleep"):
                rc, out = run_cli(["rollback", "--log", log, "--out", tmp, "--apply"])
            self.assertEqual(rc, 0)
            self.assertEqual(store.update_calls, [])
            self.assertIn("本次待处理 1 条", out)
            self.assertIn("成功 0 / 跳过 0 / 失败 1", out)

    def test_rollback_requires_target_ms_for_ok_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "rollback_manual.csv")
            nt.write_csv(log, nt.ROLLBACK_FIELDS, [{
                "guid": "g1", "title": "笔记", "updated_before": yx.ms_to_str(BASE + DAY),
                "updated_before_ms": BASE + DAY, "target": yx.ms_to_str(BASE), "target_ms": "",
                "status": "OK", "updated_returned": yx.ms_to_str(BASE), "usn_after": 101, "error": "",
            }])
            store = FakeStore([{"guid": "g1", "title": "笔记", "created": BASE, "updated": BASE}])
            with fake_connect(store), mock.patch("time.sleep"):
                rc, out = run_cli(["rollback", "--log", log, "--out", tmp, "--apply"])
            self.assertEqual(rc, 0)
            self.assertEqual(store.update_calls, [])
            self.assertEqual(store.notes["g1"]["updated"], BASE)
            self.assertIn("缺少 target_ms", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
