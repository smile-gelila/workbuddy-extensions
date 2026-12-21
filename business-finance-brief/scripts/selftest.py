# -*- coding: utf-8 -*-
"""技能自测：三模式 + 预设 + 严格/宽松模式 + 边界行为，最后调用 check_report 验收产物。

用法：
    python scripts/selftest.py
全部通过时打印 SELFTEST_OK <passed>/<total> 并以 0 退出；有失败则列出并返回 1。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build_report.py")
CHECK = os.path.join(HERE, "check_report.py")
EXAMPLE = os.path.join(os.path.dirname(HERE), "assets", "brief.example.json")


def main():
    tmp = tempfile.mkdtemp(prefix="bfb_selftest_")
    base = json.load(open(EXAMPLE, encoding="utf-8"))
    results = []

    def ok(name, cond, detail=""):
        results.append((name, bool(cond), detail))

    def run(data, *args, name="case.json"):
        path = os.path.join(tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        r = subprocess.run([sys.executable, BUILD, "--data", path, "--out-dir", tmp,
                            "--no-emit-data"] + list(args),
                           capture_output=True, text=True, encoding="utf-8")
        payload = None
        for line in r.stdout.splitlines():
            if line.startswith("REPORT_OK "):
                payload = json.loads(line[len("REPORT_OK "):])
        return r, payload

    def clone():
        return json.loads(json.dumps(base))

    try:
        # ---------------------------------------------------------- 1 日报与验收
        r, p = run(clone())
        ok("日报渲染成功", r.returncode == 0 and p is not None, (r.stderr or "")[-90:])
        ok("日报条目数与输入一致", p and p["total"] == len(base["items"]),
           p and "%s vs %s" % (p["total"], len(base["items"])))
        ok("日报无重复 id", p and p["dup_ids"] == 0)
        ok("日报文件名取窗口起始日",
           p and os.path.basename(p["file"]) == "商业财经简报 日报 20261210.html",
           p and p["file"])
        ok("日报 S+A 占比有输出", p and isinstance(p.get("sa_ratio"), (int, float)))

        if p:
            c = subprocess.run([sys.executable, CHECK, p["file"]],
                               capture_output=True, text=True, encoding="utf-8")
            ok("check_report 通过", c.returncode == 0, (c.stdout or c.stderr)[-200:])

        # ---------------------------------------------------------- 2 三种模式文件名
        for mode, want in (("周报", "商业财经简报 周报 20261207.html"),
                           ("月报", "商业财经简报 月报 20261201.html")):
            r, _ = run(clone(), "--mode", mode, "--dry")
            ok("%s 文件名" % mode, want in r.stdout, r.stdout[-80:])

        # ---------------------------------------------------------- 3 预设与自定义区间
        for preset, want in (("recent_1d", "商业财经简报 近一日 20261209.html"),
                             ("recent_2d", "商业财经简报 近两日 20261208.html"),
                             ("recent_1w", "商业财经简报 近一周 20261130.html"),
                             ("recent_1m", "商业财经简报 近一月 20261101.html")):
            r, _ = run(clone(), "--preset", preset, "--dry")
            ok("预设 %s 窗口与文件名" % preset, want in r.stdout, r.stdout[-80:])
        r, _ = run(clone(), "--start", "2026-12-01", "--end", "2026-12-05", "--dry")
        ok("自定义区间到当日 23:59:59", "2026年12月5日 23:59:59" in r.stdout, r.stdout[-120:])

        # ---------------------------------------------------------- 4 严格模式
        bad = clone()
        bad["items"][0]["category"] = "半导体"
        r, _ = run(bad, name="bad.json")
        ok("非法分类被拒绝", r.returncode != 0 and "分类" in r.stderr, r.stderr[-80:])
        miss = clone()
        miss["items"][1].pop("impact")
        r, _ = run(miss, name="miss.json")
        ok("缺评分字段被拒绝", r.returncode != 0 and "评分字段" in r.stderr, r.stderr[-80:])

        # ---------------------------------------------------------- 5 宽松模式
        r, p = run(bad, "--lax", name="lax.json")
        ok("宽松模式放行并告警", r.returncode == 0 and "WARN" in r.stdout, r.stdout[-100:])
        ok("宽松模式把非法分类归入其他", p and "其他" in p["categories"], p and p["categories"])

        # ---------------------------------------------------------- 6 截断与去重
        big = {"mode": "日报", "as_of": "2026-12-10", "items": []}
        for i in range(70):
            it = dict(base["items"][i % 6])
            it["title"] = it["title"] + ("·%d" % i if i >= 6 else "")
            big["items"].append(it)
        dup_title = big["items"][9]["title"]
        big["items"][10]["title"] = dup_title
        path = os.path.join(tmp, "big.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(big, f, ensure_ascii=False)
        r = subprocess.run([sys.executable, BUILD, "--data", path, "--out-dir", tmp],
                           capture_output=True, text=True, encoding="utf-8")
        payload = None
        for line in r.stdout.splitlines():
            if line.startswith("REPORT_OK "):
                payload = json.loads(line[len("REPORT_OK "):])
        ok("超过 64 条被截断", payload and payload["total"] == 64, payload and payload["total"])
        ok("完全同题被去重并计数", payload and payload["dropped_duplicates"] >= 1,
           payload and payload["dropped_duplicates"])
        # 同题择优：数据副本里找到重复对，校验保留的是摘要更长的「现房销售」条目
        pair, kept_sm = [], ""
        if payload and payload.get("data") and os.path.isfile(payload["data"]):
            d = json.load(open(payload["data"], encoding="utf-8"))
            pair = [x for x in d.get("items", []) if x.get("title") == dup_title]
            html = open(payload["file"], encoding="utf-8").read()
            idx = html.find("<h3>%s</h3>" % dup_title)
            a = html.find('<p class="sm">', idx) if idx >= 0 else -1
            b = html.find("</p>", a) if a >= 0 else -1
            kept_sm = html[a + len('<p class="sm">'):b] if b > a else ""
        longer_sm = max((x.get("summary", "") for x in pair), key=len, default="")
        ok("同题去重保留摘要更长的条目",
           len(pair) == 2 and longer_sm == base["items"][4]["summary"] and kept_sm == longer_sm,
           "pair=%d kept=%r" % (len(pair), kept_sm[:30]))

        # ---------------------------------------------------------- 7 极端刻度
        ext = clone()
        ext["market"]["cn"] = [{"n": "北证50", "c": 26.4}]
        r, p = run(ext, name="ext.json")
        html = open(p["file"], encoding="utf-8").read() if p else ""
        axis = " ".join(x for x in ("+30%", "+15%") if x in html)
        ok("极端涨跌幅扩张刻度", axis == "+30% +15%", axis or "刻度未扩张")

        # ---------------------------------------------------------- 8 字段转义
        inj = clone()
        # 保留起始日与数据截至时刻，确保自定义文本通过自洽校验后仍被采用
        inj["window_text"] = '2026年12月10日 14:30:00 <img src=x onerror=alert(1)> 窗口'
        r, p = run(inj, name="inj.json")
        html = open(p["file"], encoding="utf-8").read() if p else ""
        ok("window_text 已转义", "onerror=alert(1)>" not in html and "&lt;img" in html)

        # ---------------------------------------------------------- 9 数据副本
        path = os.path.join(tmp, "emit.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(clone(), f, ensure_ascii=False)
        r = subprocess.run([sys.executable, BUILD, "--data", path, "--out-dir", tmp],
                           capture_output=True, text=True, encoding="utf-8")
        emitted = os.path.join(tmp, "商业财经简报 日报 20261210.json")
        ok("默认写出同名 json", r.returncode == 0 and os.path.isfile(emitted))
        if os.path.isfile(emitted):
            d = json.load(open(emitted, encoding="utf-8"))
            ok("数据副本记录了生成时刻", d.get("generated_at") == base.get("generated_at"),
               d.get("generated_at"))
            ok("数据副本保留全部条目", len(d.get("items") or []) == len(base["items"]))

        # ---------------------------------------------------------- 10 时间戳冲突
        conflict = clone()
        conflict["generated_at"] = "2026-12-09 10:00:00"
        r, _ = run(conflict, name="conflict.json")
        ok("时间戳冲突严格模式退出", r.returncode != 0 and "参数冲突" in r.stderr,
           (r.stderr or "")[-100:])
        r, p = run(conflict, "--lax", name="conflict_lax.json")
        html = open(p["file"], encoding="utf-8").read() if p else ""
        ok("宽松模式回填基准日 23:59:59",
           r.returncode == 0 and "2026年12月10日 23:59:59" in html
           and any("回填" in w for w in (p or {}).get("warnings", [])),
           (p or {}).get("warnings"))

        # ---------------------------------------------------------- 11 max_items 超限
        over = dict(big)
        over["max_items"] = 200
        r, p = run(over, name="over.json")
        ok("max_items 超过 64 被夹回并告警",
           p and p["total"] == 64 and any("64" in w for w in p["warnings"]),
           p and (p["total"], p["warnings"][:2]))

        # ---------------------------------------------------------- 12 单日自定义区间
        r, p = run(clone(), "--start", "2026-12-05", "--end", "2026-12-05", name="oneday.json")
        html = open(p["file"], encoding="utf-8").read() if p else ""
        ok("单日区间补到当日 23:59:59",
           r.returncode == 0 and p and p["window_days"] == 1
           and "2026年12月5日 23:59:59" in html,
           p and (p["window_days"], os.path.basename(p["file"])))

        # ---------------------------------------------------------- 13 评分权重与分级边界
        def mk_item(title, imp, att, tim, heat):
            it = dict(base["items"][0])
            it["title"] = title
            it["summary"] = "测试摘要含具体数字 123 亿元，用于边界校验。"
            it["url"] = "https://example.com/test/" + title
            it["impact"], it["attention"] = imp, att
            it["timeliness"], it["heat"] = tim, heat
            return it

        tiers = clone()
        tiers["items"] = [
            mk_item("S边界", 100, 100, 100, 50),   # 90.0 → S
            mk_item("A边界", 100, 100, 0, 75),     # 80.0 → A
            mk_item("B边界", 100, 80, 0, 50),      # 70.0 → B
            mk_item("C边界", 100, 80, 0, 49),      # 69.8 → C
        ]
        r, p = run(tiers, name="tiers.json")
        ok("分级边界 S≥90/A≥80/B≥70",
           p and p["tiers"] == {"S": 1, "A": 1, "B": 1, "C": 1}, p and p["tiers"])

        sortcase = clone()
        sortcase["items"] = [
            mk_item("同分低影响力", 50, 80, 100, 0),   # 55.0
            mk_item("同分高影响力", 100, 0, 100, 0),   # 55.0
            mk_item("同分中影响力", 75, 40, 100, 0),   # 55.0
        ]
        r, p = run(sortcase, name="sort.json")
        order = [x["title"] for x in (p or {}).get("top3", [])]
        ok("同分按影响力降序", order == ["同分高影响力", "同分中影响力", "同分低影响力"], order)

        ties = clone()
        ties["items"] = [
            mk_item("同分低关注", 100, 60, 0, 50),   # 65.0
            mk_item("同分高关注", 100, 100, 0, 0),   # 65.0
        ]
        r, p = run(ties, name="ties.json")
        order = [x["title"] for x in (p or {}).get("top3", [])]
        ok("同分同影响力按关注度降序",
           order[:2] == ["同分高关注", "同分低关注"], order)

        # ---------------------------------------------------------- 14 check_report「其他」WARN
        lax_bad = clone()
        lax_bad["items"][0]["category"] = "半导体"
        r, p = run(lax_bad, "--lax", name="lax_check.json")
        if p:
            c = subprocess.run([sys.executable, CHECK, p["file"]],
                               capture_output=True, text=True, encoding="utf-8")
            ok("「其他」分类 PASS 且告警",
               c.returncode == 0 and "WARN" in c.stdout and "其他" in c.stdout,
               (c.stdout or c.stderr)[-200:])
            patched = p["file"] + ".patched.html"
            with open(p["file"], encoding="utf-8") as f:
                txt = f.read()
            with open(patched, "w", encoding="utf-8") as f:
                f.write(txt.replace('data-cat="其他"', 'data-cat="半导体"'))
            c2 = subprocess.run([sys.executable, CHECK, patched],
                                capture_output=True, text=True, encoding="utf-8")
            ok("非七类且非「其他」仍报错",
               c2.returncode != 0 and "非七类标签" in c2.stdout,
               (c2.stdout or c2.stderr)[-200:])
        else:
            ok("「其他」分类 PASS 且告警", False, (r.stderr or "")[-120:])
            ok("非七类且非「其他」仍报错", False, "无产物")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    for name, good, detail in results:
        print(("  ok   " if good else "  FAIL ") + name + ("" if good else "  → " + str(detail)))
    bad = [r for r in results if not r[1]]
    if bad:
        print("SELFTEST_ERR %d/%d failed" % (len(bad), len(results)))
        return 1
    print("SELFTEST_OK %d/%d" % (len(results), len(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
