#!/usr/bin/env python3
"""Reconstruct product scope, business flows, requirements and design without a development handoff."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from uuid import uuid4

from design_file import design_target, read_markdown, save_reviewed_design
from draft_index import INDEX, ROOT, parse
from design_intake import apply_changes, task_directory, write_checkpoint
from design_receipts import verify_design_evidence
from review_design_logic import validate_candidate
from review_io import read_source, unique_keys
from syntax_options import DETAIL_CHECKS, parser_arguments

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS.parents[1] / "project-map" / "scripts"))
from pm_workspace import check_context, manifest, sources
from project_map import Snapshot
from init_design_sections import WISH, split_parts, verified_excerpts
from init_business import bind_business
from init_product import DOCUMENTS, PRODUCT_PATH, bind_product, infer_product, with_product
from design_markdown import markdown_parts
from init_wish import ROW, audit, report, wish_part
from pm_as_built import business_model, inventory, knowledge, render, requirements

DESIGNS = {"现状设计", "现状设计稿", "设计", "设计稿", "详细设计", "设计文档", "系统设计", "软件设计", "design", "as-built"}
MARKER = "<!-- /init · /wish + /design -->"
REVISION_NAME = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}-r[1-9]\d*\.md", re.I)


def design_files(root):
    extensions = (".md", ".mdx", ".rst")
    docs = sources(root, scopes=(Path("docs"),), extra=extensions)
    files = sorted(root.iterdir()) + [root / name for name in sorted(docs)]
    for file in files:
        if file.suffix.lower() not in extensions or file.is_symlink() or not file.is_file():
            continue
        rel = file.relative_to(root)
        stem = file.stem.lower()
        if (stem in DESIGNS or stem.endswith(("-design", "设计稿", "详细设计", "设计文档"))
                or (rel.is_relative_to("docs/design") and is_design(file))):
            yield rel.as_posix()


def is_design(file):
    if REVISION_NAME.fullmatch(file.name):
        return True
    with file.open("rb") as stream:
        if MARKER.encode() in stream.read(2048):
            return True
    try:
        index = file.stem.lower() in {"readme", "index", "目录", "索引"}
        return any(info is None and (line.strip() == WISH if index else line.strip())
                   for _, info, line in markdown_parts(file.read_text(encoding="utf-8-sig")))
    except (UnicodeError, SyntaxError):
        return False


def existing_design(root, output):
    """Never replace manual work or create a second baseline for the same project."""
    name = output or "docs/design/init-r1.md"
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
    return next(design_files(root), None) if output is None else None


def preview(snapshot, files, prepared, *, brief, check):
    """Reuse the inventory, and stop before generating any unrequested downstream chapters."""
    if check == "business":
        return business_model(prepared)
    cases = prepared[-1]
    if check == "wish":
        return "\n".join(requirements(snapshot.data, cases) + knowledge(snapshot)) if cases else ""
    product = infer_product(snapshot.root, files, prepared, guide=snapshot.data.get("guide"))
    if check == "product" or not cases:
        return product
    if not brief:
        return with_product(render(snapshot, prepared), product)
    rows = requirements(snapshot.data, cases) + knowledge(snapshot)
    rows.insert(rows.index(WISH), product + "\n\n" + business_model(prepared) + "\n")
    return "\n".join(rows)


def scan(root, notes, existing, *, brief, check):
    scopes = tuple(map(Path, DOCUMENTS))
    if check != "product":
        scopes += (Path("docs"),)
    docs = [name for name in sources(root, scopes=scopes, extra=(".md",)) if name.endswith(".md")]
    if existing:
        docs.append(existing)
    pin, files = manifest(root, docs)
    snapshot = Snapshot(root, set(), notes)
    prepared = inventory(snapshot.data)
    text = preview(snapshot, files, prepared, brief=brief, check=check)
    return pin, files, snapshot.data, text, [], prepared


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
    data = Snapshot(root, set(), None).data
    return pin, files, data, draft["design"], excerpts, inventory(data)


def candidate(root, pin, files, text, excerpts, task, checked, prepared, *, scaffold):
    wishes, changes, evidence, errors, notes = checked
    if errors:
        raise ValueError(report(errors, notes))
    evidence = evidence + excerpts
    if not scaffold:
        stored = read_markdown(root, PRODUCT_PATH)
        text = bind_product(root, files, prepared, text, evidence, stored, saving=bool(task))
    text = bind_business(text, wishes, changes, prepared)
    title, _, body = text.partition("\n")
    if not title.startswith("# "):
        raise ValueError("设计稿需要一级标题")
    meta = f"任务 `{task}` · 修订 1" if task else "只读预览"
    design = (f"{title}\n{MARKER}\n\n{meta} · 源码修订 `{pin['revision']}`\n\n"
              f"从现有实现反推。产品意图待确认，未批准开发。\n\n{body.strip()}\n")
    first = wish_part(design)
    design = first.rstrip() + "\n\n" + report(errors, notes) + "\n\n" + design[len(first):]
    coverage = split_parts(design, wishes, scaffold=scaffold)
    checkpoint = apply_changes(dict(task=task, revision=1, items=[], wish_context=pin), changes)
    packet = dict(design=design, project_context=pin, requirements=checkpoint["items"],
                  coverage=coverage, evidence=evidence)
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


def wish_preview(root, files, data, text, cases, existing, *, only):
    text = wish_part(text, only=only)
    result = [text or "缺少可核实的实现依据，需人工补读源码。"]
    if text and (cases or not existing):
        result.append(report(*audit(root, files, data, text, cases)[-2:]))
    elif text:
        result.append("缺少可核实的实现依据，未生成新的需求分析。")
    if existing:
        result.append(f"保留已有设计 {existing}，未覆盖。以下按原文和来源核对旧稿。")
        try:
            prior = prior_analysis(root, existing)
            if prior is None:
                result.append(f"请按 {INDEX} 逐条核对原始需求和实现。普通需求稿不按源码反推格式重新编号。")
            else:
                result.append(report(*audit(root, files, data, prior, cases, existing=True)[-2:]))
        except (SyntaxError, UnicodeError) as exc:
            result.append(f"旧稿 Markdown 格式异常，请人工核对。{exc}")
    return "\n\n".join(result)


def prior_analysis(root, existing):
    """Audit the task's original requirements, not a single detail fragment."""
    if not existing.startswith(ROOT + "/") or len(Path(existing).relative_to(ROOT).parts) < 3:
        return (root / existing).read_text(encoding="utf-8-sig")
    task = Path(existing).relative_to(ROOT).parts[0]
    claims = []
    for entry in parse(read_markdown(root, INDEX)).values():
        if entry.task == task and entry.stage == "wish":
            raw = read_markdown(root, entry.path)
            if raw is None:
                raise ValueError(f"缺少需求原稿 {entry.path}")
            rows = [line.strip() for _, info, line in markdown_parts(raw.decode("utf-8-sig"))
                    if info is None and ROW.fullmatch(line.strip())]
            if len(rows) != 1 or ROW.fullmatch(rows[0])[1] != entry.key:
                return None
            claims.append((int(entry.key[1:]), rows[0]))
    if claims:
        return "\n".join([WISH, *(line for _, line in sorted(claims))])


def rewrite_target(root, source, output):
    path = Path(source)
    if (path.is_absolute() or ".." in path.parts or path.as_posix() != source
            or path.suffix.lower() not in {".md", ".mdx", ".rst"}
            or (root / path).resolve() != root / path or not (root / path).is_file()
            or any(c in source for c in "\r\n`")):
        raise ValueError("请选择项目内已有的设计文稿，不能使用链接或项目外路径")
    target = output if output is not None else f"docs/design/{path.stem}-rewrite.md"
    if source == target:
        raise ValueError("重写必须另存新稿，不能覆盖原稿")
    return target


def check_mapping(source, original, prose):
    citations = {}
    for line in prose:
        for number in re.findall(rf"`{re.escape(source)}:([0-9]+)`", line):
            citations.setdefault(number, set()).update(re.findall(r"(?<![A-Za-z0-9])R[0-9]{3,}(?![0-9])", line))
    active = False
    missing = []
    for number, info, line in markdown_parts(original):
        if info is not None:
            continue
        line = line.strip()
        if line.startswith("## "):
            active = line == WISH
        elif active and (item := ROW.fullmatch(line)) and item[1] not in citations.get(str(number), ()):
            missing.append(f"{item[1]} `{source}:{number}`")
    if missing:
        raise ValueError("请在旧稿引用行逐项对照原需求编号：" + "、".join(missing))


def rewrite_intro(root, source, pin, excerpts, text, supplied):
    if source not in pin["files"]:
        raise ValueError("重写时请用 --file 将原稿纳入 project_context")
    if supplied:
        # verified_excerpts has already checked these locations against the pinned project.
        locations = {e["source"] for e in excerpts if e["source"].rpartition(":")[0] == source}
        prose = [line for _, info, line in markdown_parts(text) if info is None]
        if not any(f"`{site}`" in line for line in prose for site in locations):
            raise ValueError("重写稿须在正文引用旧稿位置，并在 evidence 附对应的已核实摘录")
        original = (root / source).read_text(encoding="utf-8-sig")
        check_mapping(source, original, prose)
    kind = "按新版架构重写自" if supplied else "重写预览骨架，待逐项核对原稿"
    return f"{kind} `{source}`，原稿保留。"


def init_target(project, output, rewrite_from, *, check, draft, module):
    root = project.resolve(strict=True)
    if project.is_symlink() or not root.is_dir():
        raise ValueError("请指定实际目标项目目录")
    if check in ("product", "business") and (module or (rewrite_from, draft, output) != (None, None, None)):
        raise ValueError(f"--check-{check} 只从当前项目反推，不能同时提交稿件、重写或指定输出")
    if rewrite_from is not None:
        if check == "wish":
            raise ValueError("--check-wish 仅检查需求，不能同时重写设计稿")
        output = rewrite_target(root, rewrite_from, output)
    return root, output


def inspection(root, scanned, existing, *, check, draft, output):
    """Read-only routes stop before building a candidate or starting a review."""
    pin, files, data, text, _, prepared = scanned
    cases = prepared[-1]
    if check in ("product", "business"):
        check_context(root, pin)
        return (f"源码修订 `{pin['revision']}` · 仅静态反推，未运行项目或测试。\n\n{text}"
                if text else "缺少可核实的业务入口或数据依据，未创建业务模型。")
    result = wish_preview(root, files, data, text, cases, existing if not draft else None, only=check == "wish")
    check_context(root, pin)
    if existing and not check and not output:
        names = INDEX if existing.startswith(ROOT + "/") and (root / INDEX).is_file() else "、".join(design_files(root))
        result += f"\n\n已有文稿 {names}。请选择：保留原稿并检查、只补缺失部分，或按新版架构重写并另存。"
    return (f"保留已有设计 {existing}，未覆盖。\n" if existing and draft else "") + result


def initialize(project, *, output=None, notes=None, draft=None, no_save=False, check=None,
               rewrite_from=None, module=()):
    root, output = init_target(project, output, rewrite_from, check=check, draft=draft, module=module)
    existing = None if check in ("product", "business") else existing_design(root, output)
    if rewrite_from and existing:
        return f"保留已有设计 {existing}，未覆盖。请核对新版内容后再决定是否另建修订。"
    brief = check == "wish" or bool(existing)
    scanned = (supplied_draft(root, draft) if draft else
               scan(root, notes, rewrite_from or existing, brief=brief, check=check))
    if check or existing:
        return inspection(root, scanned, existing, check=check, draft=draft, output=output)
    pin, files, data, text, excerpts, prepared = scanned
    cases = prepared[-1]
    if not cases and not draft:
        check_context(root, pin)
        return text + "\n\n缺少可核实的实现依据，未创建设计稿。若有未识别的源码，请按模块补读后提供补充稿。"
    if not no_save and not draft:
        raise ValueError("静态骨架仅供预览。请核对源码，按 /product、/business-model、/wish 和 /design 补全后用 --draft - 送审")
    if rewrite_from:
        intro = rewrite_intro(root, rewrite_from, pin, excerpts, text, bool(draft))
        title, _, body = text.partition("\n")
        text = f"{title}\n\n{intro}\n\n{body}"
    task = None if no_save else str(uuid4())
    checked = audit(root, files, data, text, cases)
    checkpoint, packet = candidate(root, pin, files, text, excerpts, task, checked, prepared, scaffold=not draft)
    check_context(root, pin)
    if no_save:
        return packet["design"].rstrip()

    return publish(root, output, pin, task, checkpoint, packet, module)


def publish(root, output, pin, task, checkpoint, packet, groups):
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
    save_reviewed_design(root, checkpoint, packet, source, output, analysis=wish_part(packet["design"]), groups=groups)
    flows = {key for item in checkpoint["items"] for key in item["business_flows"]}
    return (f"已生成并回读 {len(flows)} 份业务流程、{len(checkpoint['items'])} 条需求的需求稿与设计稿。"
            f"产品定义 {root / PRODUCT_PATH} · 索引 {root / INDEX} · 任务 {task} · 修订 1。")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", required=True, type=Path)
    cli.add_argument("--rewrite-from", metavar="SOURCE", help="rewrite an explicitly selected document into a new Markdown file")
    cli.add_argument("--output", help="optional project-relative Markdown file under docs/design/")
    cli.add_argument("--module", action="append", default=[], metavar="NAME=R001,R002")
    inputs = cli.add_mutually_exclusive_group()
    inputs.add_argument("--notes", help="project-map notes JSON or -")
    inputs.add_argument("--draft", help="source-pinned /product + /business-model + /wish + /design JSON or -")
    checks = cli.add_mutually_exclusive_group()
    checks.add_argument("--check-product", dest="check", action="store_const", const="product",
                        help="preview product purpose, users and scope only")
    checks.add_argument("--check-business", dest="check", action="store_const", const="business",
                        help="preview business processes only")
    checks.add_argument("--check-wish", dest="check", action="store_const", const="wish",
                        help="read-only /wish analysis and issue report")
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
