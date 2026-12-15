#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把源码仓库中的 WorkBuddy 技能文件夹 Junction 到 ~/.workbuddy/skills。

只处理「含 SKILL.md 的目录」，其余目录（工具包、文档、CI 脚本）一律忽略。
已存在的同名实体目录会先比对内容、备份、再替换为 Junction；
内容与仓库不一致时默认跳过，需显式 --force 才覆盖，避免丢失本地改动。
--only 可指定目标技能（名字 / 逗号分隔 / * ? 通配），只处理这几项；一个都没命中即退出 2。

frontmatter 的 junction_disabled: true 会禁用该技能的 junction：
不创建链接；若本地已是指向本仓库的链接，则移除该链接（不动仓库内容）。
skills 目录下指向本仓库但目标已消失的失效链接，执行时自动清理（--prune 保留兼容）。

Windows 专用 Junction（mklink /J，无需管理员权限）；非 Windows 退化为符号链接。
"""

from __future__ import annotations

import argparse
import ctypes
import difflib
import filecmp
import locale
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import datetime
from fnmatch import fnmatchcase
from pathlib import Path

IS_WIN = sys.platform == "win32"
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
REPO_FOLDER_NAME = "workbuddy-extensions"
REPO_ENV_VARS = ("WORKBUDDY_SKILLS_REPO", "WORKBUDDY_EXTENSIONS_REPO")
__version__ = "1.4.1"


# ---------------------------------------------------------------- 路径与链接
def default_skills_dir() -> Path:
    return Path(os.path.expanduser("~")) / ".workbuddy" / "skills"


def repo_parent_candidates() -> list[Path]:
    """仓库父文件夹只有两处：%USERPROFILE%\\OneDrive 与 D:\\OneDrive。

    不再扫家目录、不匹配「OneDrive - 组织名」、不看 OneDriveTemp 一类缓存目录。
    """
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    return [Path(home) / "OneDrive", Path("D:/OneDrive")]


def find_repo_in(parent: Path) -> Path | None:
    """父文件夹下名为 workbuddy-extensions 且直接含 .git 子文件夹的目录，才是仓库。"""
    candidate = parent / REPO_FOLDER_NAME
    if candidate.is_dir() and (candidate / ".git").is_dir():
        return candidate.resolve()
    return None


def resolve_repo(explicit: str | None) -> Path:
    """按 显式参数 → 环境变量 → 固定两处父文件夹 定位仓库。

    自动路径规则：只查 %USERPROFILE%\\OneDrive 与 D:\\OneDrive；
    取其下名为 workbuddy-extensions 且直接含 .git 子文件夹的目录作为仓库。
    两处都没有 → 直接中断，提示「未找到仓库文件夹」。
    """
    if explicit:
        p = Path(explicit).expanduser()
        if not p.exists():
            print(f"[错误] 指定的仓库目录不存在：{p}", file=sys.stderr)
            sys.exit(2)
        if not p.is_dir():
            print(f"[错误] 指定的仓库路径不是目录：{p}", file=sys.stderr)
            sys.exit(2)
        if not (p / ".git").is_dir():
            print(f"[警告] {p} 下没有 .git 子文件夹，可能不是仓库根目录；仍按指定路径使用。")
        return p.resolve()

    for var in REPO_ENV_VARS:
        val = os.environ.get(var)
        if not val:
            continue
        p = Path(val).expanduser()
        # 与固定两处定位一致：目录名必须就是 workbuddy-extensions（不认变体），且直接有 .git 子文件夹。
        if not p.is_dir():
            print(f"[警告] 环境变量 {var} 指向的路径不是目录，已忽略：{p}")
            continue
        if p.name.lower() != REPO_FOLDER_NAME.lower():
            print(f"[警告] 环境变量 {var} 指向的目录名不是 {REPO_FOLDER_NAME}，已忽略：{p}")
            continue
        if not (p / ".git").is_dir():
            print(f"[警告] 环境变量 {var} 指向的目录缺少 .git 子文件夹，已忽略：{p}")
            continue
        return p.resolve()

    parents = repo_parent_candidates()
    checked: list[str] = []
    for parent in parents:
        if not parent.is_dir():
            checked.append(f"{parent}（父文件夹不存在）")
            continue
        repo = find_repo_in(parent)
        if repo:
            return repo
        candidate = parent / REPO_FOLDER_NAME
        if not candidate.exists():
            checked.append(f"{candidate}（不存在）")
        elif not candidate.is_dir():
            checked.append(f"{candidate}（不是目录）")
        elif (candidate / ".git").exists():
            checked.append(f"{candidate}（.git 是文件不是子文件夹，worktree 不识别）")
        else:
            checked.append(f"{candidate}（缺少 .git 子文件夹）")

    print(
        "[错误] 未找到仓库文件夹。只在两处父文件夹下查找："
        + "、".join(str(p) for p in parents)
        + f"，要求其下 {REPO_FOLDER_NAME} 名称一致且直接包含 .git 子文件夹。已检查："
        + "；".join(checked)
        + "。请把仓库放到上述位置，或用 --repo 显式指定。",
        file=sys.stderr,
    )
    sys.exit(2)


def is_reparse_point(path: Path) -> bool:
    """Junction 与符号链接在 Windows 上都是重解析点；os.path.islink 对 Junction 返回 False。

    取不到属性时回退到 is_symlink（POSIX 场景无法探测 Junction）；读不到目标的链接由调用方跳过。
    """
    if not IS_WIN:
        return path.is_symlink()
    attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
    if attrs == -1:
        return path.is_symlink()
    return bool(attrs & FILE_ATTRIBUTE_REPARSE_POINT)


def read_link_target(path: Path) -> Path | None:
    r"""读出链接目标：剥离 \\?\ / \??\ / \\??\ 前缀，UNC 形式转成 \\server\share。"""
    try:
        raw = os.readlink(path)
    except OSError:
        return None
    # \\?\UNC\server\share 若只剥 \\?\ 会变成相对路径 UNC\..., 先转成 \\server\share。
    for prefix in ("\\\\?\\UNC\\", "\\\\??\\UNC\\"):
        if raw.startswith(prefix):
            raw = "\\\\" + raw[len(prefix):]
            break
    else:
        for prefix in ("\\\\?\\", "\\??\\", "\\\\??\\"):
            if raw.startswith(prefix):
                raw = raw[len(prefix):]
                break
    target = Path(raw)
    if not target.is_absolute():
        target = path.parent / target
    return Path(os.path.normpath(os.path.abspath(str(target))))


def norm(path: Path) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(str(path))))


def same_path(a: Path, b: Path) -> bool:
    return norm(a) == norm(b)


def is_under(path: Path, parent: Path) -> bool:
    """path 是否位于 parent 之内（含 parent 自身，例如链接直接指向仓库根目录）。"""
    target, base = norm(path), norm(parent)
    return target == base or target.startswith(base + os.sep)


def win_cmdline(command: str) -> str:
    r"""包装为 cmd /c "<command>"；路径由调用方用双引号包住，避免 &|^%! 被 cmd 解释。"""
    return f'cmd /c "{command}"'


def unique_path(base: Path) -> Path:
    """返回不与现有路径冲突的名字：base 已存在时依次尝试 <name>-1、<name>-2…"""
    candidate = base
    i = 1
    while os.path.lexists(candidate):
        candidate = base.parent / f"{base.name}-{i}"
        i += 1
    return candidate


def staging_path_for(dest: Path) -> Path:
    """为 --no-backup 找一个不冲突的暂存路径，便于 create_link 失败时原样移回。"""
    return unique_path(dest.parent / f".{dest.name}.junction-staging")


def create_link(dest: Path, target: Path, dry_run: bool) -> str:
    """创建 Junction（Windows）或符号链接（其他平台）。返回人类可读说明。"""
    if dry_run:
        return "DRY-RUN 将创建链接"
    if IS_WIN:
        proc = subprocess.run(
            win_cmdline(f'mklink /J "{dest}" "{target}"'),
            capture_output=True,
            text=True,
            encoding=locale.getpreferredencoding(False) or "utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            raise OSError((proc.stdout or "") + (proc.stderr or ""))
        return "已创建 Junction"
    os.symlink(str(target), str(dest), target_is_directory=True)
    return "已创建符号链接"


def remove_link(path: Path) -> bool:
    """删除链接本身，不触碰其指向的内容。不是链接或删除失败返回 False。"""
    # 先确认是链接：rmdir 对空实体目录也会成功，不能让它误删真实目录。
    if not is_reparse_point(path):
        return False
    try:
        path.rmdir()
        return True
    except OSError:
        pass
    try:
        path.unlink()
        return True
    except OSError:
        pass
    # 兜底：按链接删除（rmdir 对 Junction 一般已足够）
    try:
        proc = subprocess.run(win_cmdline(f'rmdir "{path}"'), capture_output=True)
        if proc.returncode == 0:
            return True
    except OSError:
        pass
    return False


# ---------------------------------------------------------------- 内容比对
def compare_dirs(local: Path, repo: Path) -> tuple[list[str], list[str], list[str]]:
    """返回 (内容不同的文件, 仅本地有, 仅仓库有)，相对路径。忽略 .git。"""
    diff: list[str] = []
    only_local: list[str] = []
    only_repo: list[str] = []

    def walk(cmp: filecmp.dircmp, prefix: str = "") -> None:
        for name in cmp.left_only:
            if name == ".git":
                continue
            only_local.append(prefix + name)
        for name in cmp.right_only:
            if name == ".git":
                continue
            only_repo.append(prefix + name)
        # 逐文件内容比对（shallow=False）：不受 OneDrive mtime / 元数据抖动影响。
        for name in cmp.common_files:
            if name == ".git":
                continue
            try:
                equal = filecmp.cmp(
                    os.path.join(cmp.left, name), os.path.join(cmp.right, name), shallow=False
                )
            except OSError:
                equal = False
            if not equal and prefix + name not in diff:
                diff.append(prefix + name)
        for name in cmp.diff_files + cmp.funny_files:
            if name != ".git" and prefix + name not in diff:
                diff.append(prefix + name)
        for sub, child in cmp.subdirs.items():
            walk(child, f"{prefix}{sub}/")

    walk(filecmp.dircmp(str(local), str(repo), shallow=False))
    return diff, only_local, only_repo


# ---------------------------------------------------------------- 技能发现
def find_skill_md(folder: Path) -> Path | None:
    """大小写不敏感地找到目录下的 SKILL.md；目录不可读时返回 None。"""
    try:
        for entry in folder.iterdir():
            if entry.is_file() and entry.name.lower() == "skill.md":
                return entry
    except OSError:
        return None
    return None


def has_skill_md(folder: Path) -> bool:
    if not folder.is_dir():
        return False
    return find_skill_md(folder) is not None


def discover_skills(repo: Path) -> list[Path]:
    return sorted(
        (p for p in repo.iterdir() if has_skill_md(p)),
        key=lambda p: p.name.lower(),
    )


def parse_patterns(raw: list[str]) -> list[str]:
    """把 --only 的入参整理成模式列表：空格、半角逗号、全角逗号都当分隔符。"""
    patterns: list[str] = []
    for chunk in raw:
        for token in re.split(r"[,，]", chunk):
            token = token.strip()
            if token:
                patterns.append(token)
    return patterns


def select_by_patterns(skills: list[Path], patterns: list[str]) -> tuple[list[Path], list[str]]:
    """按名字或通配筛选目标技能（大小写不敏感），返回 (命中的技能, 没命中的模式)。

    名字写错时给出最接近的候选，避免把大小写或连字符记偏差。
    """
    names = [p.name for p in skills]
    matched: list[Path] = []
    unmatched: list[str] = []
    for pattern in patterns:
        hits = [p for p in skills if fnmatchcase(p.name.lower(), pattern.lower())]
        if not hits:
            unmatched.append(pattern)
            guess = difflib.get_close_matches(pattern, names, n=3, cutoff=0.5)
            if guess:
                print(f"  [提示] 「{pattern}」是否指：{', '.join(guess)}")
            continue
        for hit in hits:
            if hit not in matched:
                matched.append(hit)
    matched.sort(key=lambda p: p.name.lower())
    return matched, unmatched


def say(tag: str, name: str, message: str) -> None:
    """统一输出：定宽 ASCII 标签 + 按显示宽度对齐的技能名，保证多行可扫读。"""
    print(f"  {tag:<5} {pad(name, 38)}| {message}")


def pad(text: str, width: int) -> str:
    """按显示宽度补空格，中文按 2 列计算，保证多行输出对齐。"""
    shown = sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)
    return text + " " * max(0, width - shown)


def read_frontmatter(skill_dir: Path) -> dict[str, str]:
    """读取 SKILL.md frontmatter 的顶层 key: value（只取开头 --- 包围的区块）。

    key 统一转小写；value 去掉首尾空白与成对引号；嵌套缩进行忽略。读不到或格式不合法返回空字典。
    """
    skill_md = find_skill_md(skill_dir)
    if skill_md is None:
        return {}
    try:
        text = skill_md.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return {}
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    data: dict[str, str] = {}
    closed = False
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            closed = True
            break
        if not stripped or stripped.startswith("#") or line[:1].isspace() or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        if key and key not in data:
            data[key] = value.strip().strip("'\"")
    # 没有闭合的 --- 不算合法 frontmatter，避免把正文里的 key: value 误当配置。
    return data if closed else {}


def frontmatter_name(skill_dir: Path) -> str | None:
    """读取 frontmatter 的 name 字段，用于校验与目录名一致。"""
    return read_frontmatter(skill_dir).get("name")


def junction_disabled(skill_dir: Path) -> bool | None:
    """读取 junction_disabled 开关：True=禁用，False=未禁用，None=值无法识别。"""
    raw = read_frontmatter(skill_dir).get("junction_disabled")
    if raw is None:
        return False
    value = raw.strip()
    for sep in (" #", "\t#"):
        if sep in value:
            value = value.split(sep, 1)[0].strip()
            break
    value = value.lower()
    if value == "true":
        return True
    if value in ("false", ""):
        return False
    return None


# ---------------------------------------------------------------- 主流程
def main() -> int:
    ap = argparse.ArgumentParser(description="把仓库技能文件夹 Junction 到 WorkBuddy 本地 skills 目录")
    ap.add_argument("--version", action="version", version=__version__, help="显示版本号并退出")
    ap.add_argument("--repo", help="源码仓库根目录（默认只查 %%USERPROFILE%%\\OneDrive 与 D:\\OneDrive 下的 workbuddy-extensions，且需含 .git 子文件夹）")
    ap.add_argument("--skills-dir", help="本地技能目录（默认 ~/.workbuddy/skills）")
    ap.add_argument("--backup-dir", help="实体目录备份位置（默认 ~/.workbuddy/.skills-backup-<时间戳>）")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不修改任何文件")
    ap.add_argument("--force", action="store_true", help="实体目录内容与仓库不一致时仍然覆盖")
    ap.add_argument("--no-backup", action="store_true", help="删除实体目录前不备份（不推荐）")
    ap.add_argument("--prune", action="store_true", help="显式清理指向本仓库但目标已不存在的失效链接（现已默认自动清理，保留兼容）")
    ap.add_argument(
        "-o",
        "--only",
        nargs="+",
        metavar="NAME",
        help="指定目标技能，只处理这些：支持多个、逗号分隔、* ? 通配（如 \"sync-*\"），大小写不敏感；一个都没命中则退出 2",
    )
    args = ap.parse_args()

    patterns = parse_patterns(args.only) if args.only else []
    if args.only is not None and not patterns:
        print("[错误] --only 未提供有效的技能名（例如只写了逗号或空串）；本次未做任何改动。", file=sys.stderr)
        return 2
    # args.prune 仅为向后兼容保留：失效链接清理在每次执行时都会自动进行。

    repo = resolve_repo(args.repo)
    skills_dir = (
        Path(args.skills_dir).expanduser().resolve()
        if args.skills_dir
        else default_skills_dir().resolve()
    )
    backup_root = (
        Path(args.backup_dir).expanduser().resolve()
        if args.backup_dir
        else skills_dir.parent / f".skills-backup-{datetime.now():%Y%m%d-%H%M%S}"
    )

    print(f"仓库    : {repo}")
    print(f"技能目录: {skills_dir}")
    print(f"模式    : {'预演 (dry-run)' if args.dry_run else '执行'}"
          + (f" · 仅指定目标技能（{len(patterns)} 条）" if patterns else ""))
    print()

    skills_dir_exists = skills_dir.is_dir()
    if not skills_dir_exists and skills_dir.exists():
        print(f"[错误] 技能目录路径是文件而非目录：{skills_dir}", file=sys.stderr)
        return 2
    if not skills_dir_exists and args.dry_run:
        print(f"[提示] 技能目录尚不存在，执行时将被创建：{skills_dir}")

    try:
        discovered = discover_skills(repo)
        ignored = [p.name for p in repo.iterdir() if p.is_dir() and p.name != ".git" and not has_skill_md(p)]
    except OSError as exc:
        print(f"[错误] 无法读取仓库目录 {repo}：{exc}", file=sys.stderr)
        return 2
    if not discovered:
        print(f"[错误] 仓库 {repo} 下没有发现任何含 SKILL.md 的技能目录")
        return 2

    skills = discovered
    if patterns:
        skills, unmatched = select_by_patterns(discovered, patterns)
        if not skills:
            print(f"[错误] --only 没能匹配到任何技能：{', '.join(patterns)}")
            print(f"  仓库中现有技能：{', '.join(p.name for p in discovered)}")
            print("  本次未做任何改动。")
            return 2
        print(f"指定目标技能 {len(skills)} 个：{', '.join(p.name for p in skills)}")
        if unmatched:
            print(f"[警告] 这些名字 / 通配没有命中：{', '.join(unmatched)}（其余继续处理）")

    print(f"发现技能 {len(discovered)} 个" + (f"；忽略非技能目录 {len(ignored)} 个：{', '.join(ignored)}" if ignored else ""))
    print("-" * 78)

    # 所有校验通过后才创建技能目录：--only 未命中、仓库不合法等情况保证不改动任何路径。
    if not skills_dir_exists and not args.dry_run:
        try:
            skills_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            print(f"[错误] 无法创建技能目录 {skills_dir}：{exc}", file=sys.stderr)
            return 2

    stats = {"created": 0, "replaced": 0, "relinked": 0, "skipped": 0, "backed_up": 0, "pruned": 0, "disabled": 0, "unlinked": 0, "blocked": 0, "failed": 0}
    backup_dir: Path | None = None
    failures: list[str] = []
    disabled_names: set[str] = set()

    for skill in skills:
        target = skill
        dest = skills_dir / skill.name

        disabled = junction_disabled(skill)
        if disabled is None:
            say("WARN", skill.name, "frontmatter junction_disabled 值无法识别（仅认 true / false），按未禁用处理")
            disabled = False
        if disabled:
            disabled_names.add(skill.name)
            stats["disabled"] += 1
            if not os.path.lexists(dest):
                say("OFF", skill.name, "frontmatter junction_disabled: true，禁用 junction，不创建链接")
                continue
            if not is_reparse_point(dest):
                say("OFF", skill.name, "frontmatter junction_disabled: true，禁用 junction，保留本地实体目录")
                continue
            current = read_link_target(dest)
            if current is None:
                say("SKIP", skill.name, "已禁用 junction，但无法读取本地旧链接目标，跳过（不会删除）")
                stats["skipped"] += 1
                continue
            if not is_under(current, repo):
                say("OFF", skill.name, f"已禁用 junction，本地链接指向仓库外（{current}），未改动")
                stats["skipped"] += 1
                continue
            if not args.dry_run and not remove_link(dest):
                say("FAIL", skill.name, f"已禁用 junction，但本地链接移除失败：{dest}")
                stats["failed"] += 1
                failures.append(skill.name)
                continue
            say(
                "DROP",
                skill.name,
                "frontmatter junction_disabled: true，禁用 junction，"
                + ("将移除本地链接（预演）" if args.dry_run else "已移除本地 Junction 链接"),
            )
            stats["unlinked"] += 1
            continue

        fm = frontmatter_name(skill)
        if fm and fm != skill.name:
            say("WARN", skill.name, f"frontmatter name='{fm}' 与目录名不一致，仍按目录名链接")

        if not os.path.lexists(dest):
            try:
                note = create_link(dest, target, args.dry_run)
                say("NEW", skill.name, f"{note}  →  {target}")
                stats["created"] += 1
            except OSError as exc:
                say("FAIL", skill.name, f"创建失败：{exc}")
                stats["failed"] += 1
                failures.append(skill.name)
            continue

        if is_reparse_point(dest):
            current = read_link_target(dest)
            if current and same_path(current, target):
                say("OK", skill.name, "已指向仓库，跳过")
                stats["skipped"] += 1
                continue
            if current is None:
                # 读不到目标的 reparse point：不删除、不重建，交给用户排查。
                say("SKIP", skill.name, "无法读取旧链接目标，跳过（不会删除重建）")
                stats["skipped"] += 1
                continue
            removed = False
            if not args.dry_run:
                removed = remove_link(dest)
                if not removed:
                    say("FAIL", skill.name, f"旧链接删除失败，未做改动：{dest}")
                    stats["failed"] += 1
                    failures.append(skill.name)
                    continue
            try:
                note = create_link(dest, target, args.dry_run)
                say("MOVE", skill.name, f"改指向 {current} → {target}（{note}）")
                stats["relinked"] += 1
            except OSError as exc:
                # 回滚：恢复成原来的链接，绝不因一次失败的 mklink 丢掉指向。
                if removed:
                    try:
                        create_link(dest, current, False)
                        say("FAIL", skill.name, f"改指向失败，已回滚到原目标 {current}：{exc}")
                    except OSError as rb_exc:
                        say("FAIL", skill.name, f"改指向失败且回滚失败：{exc}；{rb_exc}")
                else:
                    say("FAIL", skill.name, f"改指向失败：{exc}")
                stats["failed"] += 1
                failures.append(skill.name)
            continue

        # 实体目录：先比对内容，再备份，最后替换
        try:
            diff, only_local, only_repo = compare_dirs(dest, target)
        except OSError as exc:
            say("FAIL", skill.name, f"比对本地目录与仓库失败：{exc}")
            stats["failed"] += 1
            failures.append(skill.name)
            continue
        if diff or only_local:
            detail = []
            if diff:
                detail.append(f"{len(diff)} 个文件内容不同")
            if only_local:
                detail.append(f"{len(only_local)} 个文件仅本地有")
            say("WARN", skill.name, f"与仓库不一致（{'，'.join(detail)}）")
            for item in (diff + only_local)[:5]:
                print(f"         · {item}")
            if not args.force:
                hint = (
                    "将跳过（预演）；确认可丢弃这些本地改动后加 --force 重跑"
                    if args.dry_run
                    else "已跳过；确认可丢弃这些本地改动后加 --force 重跑"
                )
                say("HELD", skill.name, hint)
                # 预演也计入计划数；退出码 3 只在执行模式触发（见文末判断）。
                stats["blocked"] += 1
                continue

        method = "未备份直接删除" if args.no_backup else f"已备份到 {backup_root}"
        staged: Path | None = None
        is_backup = not args.no_backup
        try:
            if not args.dry_run:
                if is_backup:
                    backup_dir = backup_dir or backup_root
                    backup_dir.mkdir(parents=True, exist_ok=True)
                    # 备份目录里已有同名项时换用带后缀的新名字，避免 shutil.move 把目录移进旧备份里。
                    staged = unique_path(backup_dir / skill.name)
                else:
                    # 即使不备份也先暂存，create_link 失败时可原样移回。
                    staged = staging_path_for(dest)
                shutil.move(str(dest), str(staged))
                if is_backup:
                    stats["backed_up"] += 1
            note = create_link(dest, target, args.dry_run)
            say("REPL", skill.name, f"实体目录{method}，{note}")
            stats["replaced"] += 1
            if staged is not None and not is_backup:
                shutil.rmtree(staged, ignore_errors=True)
                if os.path.lexists(staged):
                    print(f"  [警告] 未能清理暂存目录（旧本地内容仍在）：{staged}")
        except OSError as exc:
            # 回滚：把移走的目录放回原位，失败的 mklink 不会让本地 skill 消失。
            if staged is not None and not os.path.lexists(dest):
                try:
                    shutil.move(str(staged), str(dest))
                    say("FAIL", skill.name, f"处理失败，已回滚并把本地目录移回原位：{exc}")
                except OSError as rb_exc:
                    say("FAIL", skill.name, f"处理失败且回滚失败，目录暂存于 {staged}：{exc}；{rb_exc}")
            else:
                say("FAIL", skill.name, f"处理失败：{exc}")
            if is_backup and staged is not None:
                stats["backed_up"] -= 1
            stats["failed"] += 1
            failures.append(skill.name)

    # 失效链接清理：默认每次执行都做（--prune 只为兼容保留）；只动指向本仓库的悬空链接。
    print("-" * 78)
    print("清理失效链接：" + ("（仅限指定目标技能）" if patterns else ""))
    # 预演时 skills_dir 尚未创建：迭代空列表；路径是文件则报错退出 2，避免 traceback。
    if not skills_dir.exists():
        entries: list[Path] = []
    elif not skills_dir.is_dir():
        print(f"[错误] 技能目录路径是文件而非目录，无法清理：{skills_dir}", file=sys.stderr)
        return 2
    else:
        entries = sorted(skills_dir.iterdir())
    for entry in entries:
        if patterns and not any(fnmatchcase(entry.name.lower(), pat.lower()) for pat in patterns):
            continue
        if not is_reparse_point(entry):
            continue
        current = read_link_target(entry)
        if not current:
            continue
        if not is_under(current, repo):
            continue
        if current.exists():
            continue
        if not args.dry_run and not remove_link(entry):
            say("FAIL", entry.name, "失效链接移除失败（未做进一步改动）")
            stats["failed"] += 1
            failures.append(entry.name)
            continue
        say("PRUNE", entry.name, "目标已消失，" + ("将移除失效链接（预演）" if args.dry_run else "已移除失效链接"))
        stats["pruned"] += 1
    if stats["pruned"] == 0:
        print("  （无）")

    # ---------------- 收尾校验：链接有效 + 能透过链接读到 SKILL.md
    if not args.dry_run:
        print("-" * 78)
        print("校验链接：")
        bad = 0
        for skill in skills:
            dest = skills_dir / skill.name
            if skill.name in disabled_names:
                if not os.path.lexists(dest):
                    say("PASS", skill.name, "已禁用 junction，本地无链接")
                elif not is_reparse_point(dest):
                    say("PASS", skill.name, "已禁用 junction，本地保留实体目录")
                else:
                    current = read_link_target(dest)
                    if current is not None and is_under(current, repo):
                        say("FAIL", skill.name, "已禁用 junction，但本地仍是指向仓库的链接")
                        bad += 1
                        failures.append(skill.name)
                    else:
                        say("PASS", skill.name, "已禁用 junction，本地链接不属于本仓库（未改动）")
                continue
            if not os.path.lexists(dest):
                say("FAIL", skill.name, "未形成链接（本地目录不存在）")
                bad += 1
                failures.append(skill.name)
                continue
            if not is_reparse_point(dest):
                say("FAIL", skill.name, "未形成链接（仍是实体目录）")
                bad += 1
                failures.append(skill.name)
                continue
            current = read_link_target(dest)
            if current is None:
                say("FAIL", skill.name, "读取链接目标失败，请检查该链接（未做改动）")
                bad += 1
                failures.append(skill.name)
                continue
            if not same_path(current, skill):
                say("FAIL", skill.name, f"链接指向错误，实际指向 {current}")
                bad += 1
                failures.append(skill.name)
                continue
            skill_md = find_skill_md(dest)  # 大小写不敏感，兼容 POSIX 符号链接
            if skill_md is not None:
                say("PASS", skill.name, f"指向正确，SKILL.md 可读 ({skill_md.stat().st_size} B)")
            else:
                say("FAIL", skill.name, "链接指向正确，但读不到 SKILL.md")
                bad += 1
                failures.append(skill.name)
        if bad == 0:
            print(f"  全部 {len(skills)} 项通过")

    print("-" * 78)
    print(
        "汇总：新建 {created} · 替换实体 {replaced} · 改指向 {relinked} · 跳过 {skipped}"
        " · 禁用 {disabled}（移除链接 {unlinked}） · 备份 {backed_up}"
        " · 清理失效链接 {pruned} · 阻止 {blocked} · 失败 {failed}".format(**stats)
    )
    if backup_dir:
        print(f"备份：{backup_dir}（确认无误后可自行删除）")
    if failures:
        print("失败：", ", ".join(dict.fromkeys(failures)))
        return 1
    if stats["blocked"] and not args.dry_run:
        print("有技能因内容不一致被跳过；核对差异后加 --force 重跑。")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
