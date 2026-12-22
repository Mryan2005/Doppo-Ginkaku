#!/usr/bin/env python3
"""Reconstruct a /wish and /design document for existing code. No development handoff."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from uuid import uuid4

from design_file import design_path, design_target, save_reviewed_design
from design_intake import apply_changes, task_directory, write_checkpoint
from design_receipts import verify_design_evidence
from review_design_logic import validate_candidate
from review_io import read_source, unique_keys
from syntax_options import DETAIL_CHECKS, parser_arguments

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS.parents[1] / "project-map" / "scripts"))
from pm_workspace import check_context, manifest, sources
from project_map import Snapshot
from init_design_sections import documented_items, split_parts, verified_excerpts

DESIGNS = {"现状设计", "现状设计稿", "设计", "设计文档", "系统设计", "软件设计", "design", "as-built"}
MARKER = "<!-- /init · /wish + /design -->"
REVISION_NAME = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}-r[1-9]\d*\.md", re.I)


def baseline(root):
    for path in (root, root / "docs", root / "docs/design"):
        if not path.is_dir() or path.resolve() != path:
            continue
        for file in sorted(path.iterdir()):
            if file.stem.lower() in DESIGNS and file.suffix.lower() in {".md", ".mdx", ".rst"}:
                return file.relative_to(root).as_posix()
            if path == root / "docs/design" and is_design(file):
                return file.relative_to(root).as_posix()


def is_design(file):
    if file.suffix.lower() != ".md" or file.is_symlink() or not file.is_file():
        return False
    if REVISION_NAME.fullmatch(file.name):
        return True
    with file.open("rb") as stream:
        return MARKER.encode() in stream.read(2048)


def existing_design(root, output):
    """Never replace manual work or create a second baseline for the same project."""
    name = output or design_path("init", 1)
    if not name.startswith("docs/design/") or name == "docs/design/.md":
        raise ValueError("请选择 docs/design/ 内的 Markdown 文件")
    try:
        with design_target(root, name, False) as (target, directory):
            info = os.stat(target, dir_fd=directory, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError(f"保留非常规文件，设计路径不可用 {name}")
            return name
    except FileNotFoundError:
        pass
    return baseline(root) if output is None else None


def scan(root, notes):
    from pm_as_built import render

    docs = [name for name in sources(root, scopes=(Path("docs"), Path("README.md")), extra=(".md",))
            if name.endswith(".md")]
    pin, files = manifest(root, docs)
    snapshot = Snapshot(root, set(), notes)
    return pin, files, snapshot.data, render(snapshot), []


def supplied_draft(root, path):
    """Codex can supply a more detailed design, including unindexed languages."""
    draft = json.loads(read_source(path), object_pairs_hook=unique_keys)
    if MARKER in draft["design"]:
        raise ValueError("请提交核实补全的正文，勿直接提交预览或已发布的设计稿")
    pin = draft["project_context"]
    current, files = manifest(root, pin["files"])
    if current != pin:
        raise ValueError("源码修订已变，请重新核对设计依据")
    excerpts = list(verified_excerpts(root, files, draft.get("evidence", [])))
    return pin, files, Snapshot(root, set(), None).data, draft["design"], excerpts


def candidate(root, pin, files, data, text, excerpts, task, *, scaffold):
    title, _, body = text.partition("\n")
    if not title.startswith("# "):
        raise ValueError("设计稿需要一级标题")
    meta = f"任务 `{task}` · 修订 1" if task else "只读预览"
    design = (f"{title}\n{MARKER}\n\n{meta} · 源码修订 `{pin['revision']}`\n\n"
              f"从现有实现反推。产品意图待确认，未批准开发。\n\n{body.strip()}\n")
    wishes, coverage = split_parts(design, scaffold=scaffold)
    changes, evidence = documented_items(root, files, data, wishes)
    checkpoint = apply_changes(dict(task=task, revision=1, items=[], wish_context=pin), changes)
    packet = dict(design=design, project_context=pin, requirements=checkpoint["items"],
                  coverage=coverage, evidence=evidence + excerpts)
    if errors := validate_candidate(packet, require_behavior=True, require_tests=True):
        raise ValueError("\n".join(errors))
    return checkpoint, packet


def review(script, raw, *args):
    result = subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *args, "-"],
                            input=raw, capture_output=True, timeout=240)
    if not result.stdout:
        raise ValueError(f"{script} 无可核验回执，未写入")
    receipt = json.loads(result.stdout, object_pairs_hook=unique_keys)
    if result.returncode or receipt.get("verdict") != "pass":
        reason = receipt.get("parser_error") or receipt.get("diagnostics")
        raise ValueError(f"{script} 审查未通过，未写入。{reason}")
    return receipt


def initialize(project, *, output=None, notes=None, draft=None, no_save=False):
    root = project.resolve(strict=True)
    if project.is_symlink() or not root.is_dir():
        raise ValueError("请指定实际目标项目目录")
    if name := existing_design(root, output):
        return f"保留已有设计 {name}，未覆盖。请核对范围，缺失部分可用 --output 指定新稿。"
    pin, files, data, text, excerpts = supplied_draft(root, draft) if draft else scan(root, notes)
    if not text:
        return "缺少可核实的实现依据，未创建设计稿。若有未识别的源码，请按模块补读后提供补充稿。"
    if not no_save and not draft:
        raise ValueError("静态骨架仅供预览。请核对源码，按 /wish 和 /design 补全后用 --draft - 送审")
    task = None if no_save else str(uuid4())
    checkpoint, packet = candidate(root, pin, files, data, text, excerpts, task, scaffold=not draft)
    check_context(root, pin)
    if no_save:
        return packet["design"].rstrip()

    source = packet["design"].encode("utf-8")
    raw = json.dumps(packet, ensure_ascii=False).encode("utf-8")
    syntax = review("review_design_syntax.py", source, *parser_arguments(DETAIL_CHECKS))
    logic = review("review_design_logic.py", raw, "--require-tests")
    verify_design_evidence(raw, packet, logic, syntax, source, DETAIL_CHECKS)
    if syntax["review_thread"] == logic["review_thread"]:
        raise ValueError("语法与逻辑审查必须来自不同会话")
    check_context(root, pin)
    if name := existing_design(root, output):
        return f"保留已有设计 {name}，未覆盖。"
    write_checkpoint(task_directory(root, task), checkpoint)
    result = save_reviewed_design(root, checkpoint, packet, source, output)
    return f"已生成并回读设计稿 {root / result['design_file']} · 任务 {task} · 修订 1。"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", required=True, type=Path)
    cli.add_argument("--output", help="optional project-relative Markdown file under docs/design/")
    inputs = cli.add_mutually_exclusive_group()
    inputs.add_argument("--notes", help="project-map notes JSON or -")
    inputs.add_argument("--draft", help="source-pinned /wish + /design JSON or -")
    cli.add_argument("--no-save", action="store_true", help="preview without writing or starting reviewers")
    args = cli.parse_args()
    try:
        print(initialize(**vars(args)))
    except (OSError, ValueError, SyntaxError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as error:
        print(f"设计初始化未完成。{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
