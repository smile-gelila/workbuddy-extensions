# -*- coding: utf-8 -*-
"""check_brief.py 自测：模板应通过，针对性的破坏应被拦截。

用法：
    python selftest.py      # 期望输出 SELFTEST_OK；有失败时退出码 1
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_brief import check  # noqa: E402

TPL = os.path.normpath(os.path.join(HERE, "..", "assets", "template.html"))
GOOD_NAME = "A股复盘简报 20261214.html"


def run(name, html, expect=None, filename=GOOD_NAME):
    """expect=None 表示应当零 ERROR；否则要求至少一条 ERROR 含 expect 子串。"""
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, filename)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(html)
        errors, warns = check(p)
    if expect is None:
        ok = not errors
        detail = "errors=%s" % errors[:2]
    else:
        ok = any(expect in e for e in errors)
        detail = "errors=%s" % errors[:3]
    return ok, "%-4s %s | %s" % ("PASS" if ok else "FAIL", name, detail)


def main():
    with open(TPL, encoding="utf-8") as f:
        tpl = f.read()

    cases = []
    cases.append(run("baseline: 模板按规范文件名保存应零 ERROR", tpl))
    cases.append(run("wrong-date: 文件名日期与首屏不一致", tpl,
                     "首屏日期与文件名不一致", filename="A股复盘简报 20261215.html"))
    cases.append(run("no-disclaimer: 删除固定免责声明", tpl.replace("市场有风险，投资需谨慎。", "", 1),
                     "固定免责声明缺失或被改写"))
    cases.append(run("dangling-nav: 导航锚点指向不存在的 id",
                     tpl.replace('href="#sec3" data-sec="sec3"', 'href="#sec9" data-sec="sec3"', 1),
                     "导航锚点 #sec9 指向不存在的 id"))
    cases.append(run("external-script: 引入外链脚本",
                     tpl.replace("</head>", '<script src="https://cdn.example.com/echarts.min.js"></script>\n</head>', 1),
                     "引用了外部资源"))
    cases.append(run("missing-chart: 图表容器 id 被改坏",
                     tpl.replace('id="chartMargin"', 'id="chartMarginX"', 1),
                     '图表容器 id="chartMargin" 缺失或重复'))
    cases.append(run("green-up: 下跌色被改成红色（破坏红涨绿跌）",
                     tpl.replace("--down:#0d8f63", "--down:#d2382c", 1),
                     "--down 不是绿色"))
    cases.append(run("hero-mismatch: 首屏指数卡与指数表收盘价不一致",
                     tpl.replace('<div class="px up">3632.59</div>', '<div class="px up">3633.59</div>', 1),
                     "与指数表"))
    cases.append(run("placeholder: 残留未替换占位符",
                     tpl.replace("</body>", "<!-- {{DATE}} -->\n</body>", 1),
                     "残留占位符"))
    cases.append(run("bad-sec-no: 章节编号与序号不符",
                     tpl.replace('<div class="sec-no">05</div>', '<div class="sec-no">5</div>', 1),
                     "章节 05 的编号"))
    cases.append(run("bad-title: title 缺少当日日期",
                     tpl.replace("<title>A股收盘复盘 · 2026-12-14｜缩量普涨里的高低切换</title>",
                                 "<title>A股收盘复盘</title>", 1),
                     "<title> 未包含文件名日期"))

    failed = [line for ok, line in cases if not ok]
    for _, line in cases:
        print(line)
    if failed:
        print("SELFTEST_ERR %d/%d failed" % (len(failed), len(cases)))
        return 1
    print("SELFTEST_OK %d/%d passed" % (len(cases), len(cases)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
