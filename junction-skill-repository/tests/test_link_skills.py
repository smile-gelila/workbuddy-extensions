#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""link_skills.py 的回归测试：只用 tempfile，绝不触碰真实 skills 目录。

运行：python -m unittest discover -s tests -v
"""

from __future__ import annotations

import contextlib
import filecmp
import importlib.util
import io
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = SKILL_ROOT / "scripts" / "link_skills.py"

_spec = importlib.util.spec_from_file_location("link_skills", SCRIPT_PATH)
link_skills = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(link_skills)


def make_repo(base: Path, name: str = "workbuddy-extensions") -> Path:
    repo = base / name
    (repo / ".git").mkdir(parents=True, exist_ok=True)
    return repo


def make_skill(repo: Path, name: str, content: str = "demo", extra: str = "") -> Path:
    skill = repo / name
    skill.mkdir(parents=True, exist_ok=True)
    (skill / "SKILL.md").write_text(
        f"---\nname: {name}\n{extra}---\n{content}\n", encoding="utf-8"
    )
    return skill


def make_dangling_link(skills_dir: Path, name: str, target_parent: Path) -> Path:
    """在 target_parent 下建 target 目录并链接过去，再删掉 target，留下悬空链接。"""
    skills_dir.mkdir(parents=True, exist_ok=True)
    target = target_parent / name
    target.mkdir(parents=True, exist_ok=True)
    (target / "SKILL.md").write_text("---\nname: gone\n---\n", encoding="utf-8")
    link = skills_dir / name
    link_skills.create_link(link, target, False)
    # 删掉目标目录：链接保留但目标已不存在（Junction 指向不存在目录也是悬空）。
    (target / "SKILL.md").unlink()
    target.rmdir()
    return link


def run_main(argv: list[str]) -> tuple[int, str, str]:
    """调用 main()，同时捕获 stdout/stderr 与 SystemExit 退出码。"""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = link_skills.main()
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    return code, out.getvalue(), err.getvalue()


class RepoResolutionTests(unittest.TestCase):
    def test_explicit_missing_repo_exits_2(self):
        with tempfile.TemporaryDirectory() as td:
            missing = Path(td) / "no-such-repo"
            code, out, err = run_main(["prog", "--repo", str(missing)])
            self.assertEqual(code, 2)
            self.assertIn("指定的仓库目录不存在", err)

    def test_env_repo_valid(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            env = {var: "" for var in link_skills.REPO_ENV_VARS}
            env["WORKBUDDY_SKILLS_REPO"] = str(repo)
            env["USERPROFILE"] = str(base / "home")  # 自动定位注定失败，只能靠环境变量
            with mock.patch.dict(os.environ, env):
                self.assertEqual(link_skills.resolve_repo(None), repo.resolve())

    def test_env_repo_with_wrong_name_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bad = base / "not-a-repo"
            (bad / ".git").mkdir(parents=True)
            env = {var: "" for var in link_skills.REPO_ENV_VARS}
            env["WORKBUDDY_EXTENSIONS_REPO"] = str(bad)
            env["USERPROFILE"] = str(base / "home")
            with mock.patch.dict(os.environ, env):
                with self.assertRaises(SystemExit) as ctx:
                    link_skills.resolve_repo(None)
            self.assertEqual(ctx.exception.code, 2)

    def test_env_repo_without_git_dir_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bad = base / "workbuddy-extensions"
            bad.mkdir()
            (bad / ".git").write_text("gitdir: somewhere", encoding="utf-8")  # worktree 的 .git 是文件
            env = {var: "" for var in link_skills.REPO_ENV_VARS}
            env["WORKBUDDY_SKILLS_REPO"] = str(bad)
            env["USERPROFILE"] = str(base / "home")
            with mock.patch.dict(os.environ, env):
                with self.assertRaises(SystemExit) as ctx:
                    link_skills.resolve_repo(None)
            self.assertEqual(ctx.exception.code, 2)

    def test_auto_detect_only_fixed_parents(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base / "OneDrive")
            env = {var: "" for var in link_skills.REPO_ENV_VARS}
            env["USERPROFILE"] = str(base)
            with mock.patch.dict(os.environ, env):
                self.assertEqual(link_skills.resolve_repo(None), repo.resolve())


class DryRunTests(unittest.TestCase):
    def test_dry_run_does_not_create_files(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "demo-skill")
            skills_dir = base / "skills"  # 不存在
            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir), "--dry-run"]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertFalse(skills_dir.exists())
            self.assertIn("DRY-RUN", out)
            self.assertIn("新建 1", out)

    def test_dry_run_prune_with_missing_skills_dir_does_not_crash(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "demo-skill")
            skills_dir = base / "skills"  # 不存在：旧实现在这里 iterdir() 崩溃
            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir), "--dry-run", "--prune"]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertFalse(skills_dir.exists())
            self.assertIn("清理失效链接", out)
            self.assertIn("（无）", out)
            self.assertNotIn("Traceback", out + err)

    def test_skills_dir_is_file_exits_2(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "demo-skill")
            skills_dir = base / "skills"
            skills_dir.write_text("not a dir", encoding="utf-8")
            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir)]
            )
            self.assertEqual(code, 2)
            self.assertIn("路径是文件而非目录", err)

    def test_dry_run_blocked_does_not_return_3(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "demo-skill", "repo version")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            local = skills_dir / "demo-skill"
            local.mkdir()
            (local / "SKILL.md").write_text("---\nname: demo-skill\n---\nlocal version\n", encoding="utf-8")
            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir), "--dry-run"]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertIn("将跳过（预演）", out)
            self.assertIn("阻止 0", out)


class ContentAndHelpersTests(unittest.TestCase):
    def test_compare_dirs_uses_real_content_not_shallow_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            local, repo = base / "local", base / "repo"
            local.mkdir()
            repo.mkdir()
            (local / "SKILL.md").write_text("A" * 64, encoding="utf-8")
            (repo / "SKILL.md").write_text("B" * 64, encoding="utf-8")
            old = time.time() - 86400
            for p in (local / "SKILL.md", repo / "SKILL.md"):
                os.utime(p, (old, old))
            # shallow=True 只看 size+mtime，会误判为相同；真实内容必须判为不同。
            self.assertTrue(filecmp.cmp(local / "SKILL.md", repo / "SKILL.md", shallow=True))
            diff, only_local, only_repo = link_skills.compare_dirs(local, repo)
            self.assertIn("SKILL.md", diff)
            self.assertEqual(only_local, [])
            self.assertEqual(only_repo, [])

    def test_find_skill_md_case_insensitive(self):
        with tempfile.TemporaryDirectory() as td:
            skill = Path(td) / "demo"
            skill.mkdir()
            md = skill / "skill.md"
            md.write_text("---\nname: demo\n---\nbody\n", encoding="utf-8")
            self.assertEqual(link_skills.find_skill_md(skill), md)
            self.assertTrue(link_skills.has_skill_md(skill))
            self.assertEqual(link_skills.frontmatter_name(skill), "demo")

    def test_remove_link_returns_false_on_failure(self):
        with tempfile.TemporaryDirectory() as td:
            real_dir = Path(td) / "real-dir"
            real_dir.mkdir()
            (real_dir / "keep.txt").write_text("keep", encoding="utf-8")
            self.assertFalse(link_skills.remove_link(real_dir))
            self.assertTrue(real_dir.is_dir())  # 失败时绝不删除本地内容

    def test_win_cmdline_wraps_and_quotes(self):
        cmd = link_skills.win_cmdline('mklink /J "dest&x" "target|y"')
        self.assertEqual(cmd, 'cmd /c "mklink /J "dest&x" "target|y""')

    @unittest.skipUnless(link_skills.IS_WIN, "UNC 前缀仅 Windows 适用")
    def test_read_link_target_strips_unc_prefix(self):
        with tempfile.TemporaryDirectory() as td:
            link = Path(td) / "some-link"
            unc = r"\\?\UNC\server\share\skill-folder"
            with mock.patch.object(link_skills.os, "readlink", return_value=unc):
                target = link_skills.read_link_target(link)
            self.assertEqual(target, Path(r"\\server\share\skill-folder"))


class VersionAndRollbackTests(unittest.TestCase):
    def test_version_flag_and_constant(self):
        self.assertEqual(link_skills.__version__, "1.4.0")
        code, out, err = run_main(["prog", "--version"])
        self.assertEqual(code, 0)
        self.assertIn("1.4.0", out)

    def test_replace_rolls_back_when_create_fails(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "demo-skill", "repo version")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            dest = skills_dir / "demo-skill"
            dest.mkdir()
            (dest / "local.txt").write_text("local change", encoding="utf-8")

            with mock.patch.object(link_skills, "create_link", side_effect=OSError("mklink failed")):
                code, out, err = run_main(
                    ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir), "--force"]
                )
            self.assertEqual(code, 1)
            self.assertTrue(dest.is_dir(), "失败的 mklink 不能让本地技能消失")
            self.assertTrue((dest / "local.txt").exists())
            self.assertIn("回滚", out)

    @unittest.skipUnless(link_skills.IS_WIN, "Junction 回滚场景仅 Windows 适用")
    def test_relink_rolls_back_when_create_fails(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "demo-skill")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            dest = skills_dir / "demo-skill"
            old_target = base / "old-target"
            old_target.mkdir()
            link_skills.create_link(dest, old_target, False)

            original_create = link_skills.create_link
            calls = {"n": 0}

            def fail_once(d, t, dry):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise OSError("mklink failed")
                return original_create(d, t, dry)

            with mock.patch.object(link_skills, "create_link", side_effect=fail_once):
                code, out, err = run_main(
                    ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir)]
                )
            self.assertEqual(code, 1)
            self.assertEqual(calls["n"], 2, "应尝试重建旧链接")
            self.assertEqual(link_skills.read_link_target(dest), old_target.resolve())
            self.assertIn("已回滚到原目标", out)


class FrontmatterFlagTests(unittest.TestCase):
    def test_junction_disabled_values(self):
        cases = [
            ("", "junction_disabled: true\n", True),
            ("", "junction_disabled: TRUE\n", True),
            ("", "junction_disabled: 'true'\n", True),
            ("", 'junction_disabled: "True"\n', True),
            ("", "junction_disabled: true  # 注释\n", True),
            ("", "junction_disabled: false\n", False),
            ("", "junction_disabled:\n", False),
            ("", "", False),
            ("", "junction_disabled: maybe\n", None),
        ]
        for _, extra, expected in cases:
            with tempfile.TemporaryDirectory() as td:
                skill = Path(td) / "demo"
                skill.mkdir()
                (skill / "SKILL.md").write_text(
                    f"---\nname: demo\n{extra}---\nbody\n", encoding="utf-8"
                )
                self.assertEqual(link_skills.junction_disabled(skill), expected, extra)

    def test_quoted_junction_enabled_is_not_confused(self):
        with tempfile.TemporaryDirectory() as td:
            skill = Path(td) / "demo"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                "---\nname: demo\ndescription: \"junction_disabled: true\"\n---\nbody\n",
                encoding="utf-8",
            )
            self.assertFalse(link_skills.junction_disabled(skill))


class JunctionDisabledTests(unittest.TestCase):
    def test_disabled_skill_is_not_linked(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "off-skill", extra="junction_disabled: true\n")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir)]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertFalse(os.path.lexists(skills_dir / "off-skill"))
            self.assertIn("OFF", out)
            self.assertIn("不创建链接", out)
            self.assertIn("禁用 1（移除链接 0）", out)
            self.assertIn("PASS  off-skill", out)

    def test_disabled_skill_existing_repo_link_is_removed(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            skill = make_skill(repo, "off-skill", extra="junction_disabled: true\n")
            (skill / "keep.txt").write_text("repo content", encoding="utf-8")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            dest = skills_dir / "off-skill"
            link_skills.create_link(dest, skill, False)
            self.assertTrue(link_skills.is_reparse_point(dest))

            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir)]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertFalse(os.path.lexists(dest), "已禁用的 junction 应被移除")
            self.assertTrue((skill / "keep.txt").exists(), "移除链接不能动仓库内容")
            self.assertIn("DROP", out)
            self.assertIn("已移除本地 Junction 链接", out)
            self.assertIn("移除链接 1", out)

    def test_disabled_skill_dry_run_does_not_remove_link(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            skill = make_skill(repo, "off-skill", extra="junction_disabled: true\n")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            dest = skills_dir / "off-skill"
            link_skills.create_link(dest, skill, False)

            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir), "--dry-run"]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertTrue(link_skills.is_reparse_point(dest))
            self.assertIn("将移除本地链接（预演）", out)

    def test_disabled_skill_keeps_local_real_dir(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "off-skill", extra="junction_disabled: true\n")
            skills_dir = base / "skills"
            dest = skills_dir / "off-skill"
            dest.mkdir(parents=True)
            (dest / "local.txt").write_text("local", encoding="utf-8")

            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir)]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertTrue(dest.is_dir() and not link_skills.is_reparse_point(dest))
            self.assertTrue((dest / "local.txt").exists())
            self.assertIn("保留本地实体目录", out)

    def test_disabled_skill_leaves_external_link_untouched(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "off-skill", extra="junction_disabled: true\n")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            outside = base / "outside-target"
            outside.mkdir()
            dest = skills_dir / "off-skill"
            link_skills.create_link(dest, outside, False)

            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir)]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertTrue(link_skills.is_reparse_point(dest))
            self.assertEqual(link_skills.read_link_target(dest), outside.resolve())
            self.assertIn("指向仓库外", out)

    def test_invalid_flag_value_warns_and_still_links(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            skill = make_skill(repo, "demo-skill", extra="junction_disabled: maybe\n")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir)]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertEqual(link_skills.read_link_target(skills_dir / "demo-skill"), skill.resolve())
            self.assertIn("无法识别", out)


class DanglingLinkCleanupTests(unittest.TestCase):
    def test_dangling_repo_link_auto_removed_without_prune(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            skill = make_skill(repo, "demo-skill")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            link_skills.create_link(skills_dir / "demo-skill", skill, False)
            dangling = make_dangling_link(skills_dir, "gone-skill", repo)
            self.assertTrue(link_skills.is_reparse_point(dangling))
            self.assertFalse(link_skills.read_link_target(dangling).exists())

            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir)]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertFalse(os.path.lexists(dangling), "指向本仓库的悬空链接应被自动清理")
            self.assertTrue(link_skills.is_reparse_point(skills_dir / "demo-skill"))
            self.assertIn("PRUNE", out)
            self.assertIn("清理失效链接 1", out)

    def test_dry_run_reports_dangling_without_removing(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "demo-skill")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            dangling = make_dangling_link(skills_dir, "gone-skill", repo)

            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir), "--dry-run"]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertTrue(os.path.lexists(dangling))
            self.assertIn("将移除失效链接（预演）", out)

    def test_external_dangling_link_untouched(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "demo-skill")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            outside = base / "outside"
            dangling = make_dangling_link(skills_dir, "foreign-skill", outside)

            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir)]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertTrue(os.path.lexists(dangling), "仓库外的悬空链接一律不动")
            self.assertIn("（无）", out)

    def test_only_scopes_dangling_cleanup(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = make_repo(base)
            make_skill(repo, "sync-one")
            skills_dir = base / "skills"
            skills_dir.mkdir()
            sync_old = make_dangling_link(skills_dir, "sync-old", repo)
            other_old = make_dangling_link(skills_dir, "other-old", repo)

            code, out, err = run_main(
                ["prog", "--repo", str(repo), "--skills-dir", str(skills_dir), "--only", "sync-*"]
            )
            self.assertEqual(code, 0, (out, err))
            self.assertFalse(os.path.lexists(sync_old))
            self.assertTrue(os.path.lexists(other_old), "--only 外的悬空链接不清理")
            self.assertIn("仅限指定目标技能", out)


if __name__ == "__main__":
    unittest.main()
