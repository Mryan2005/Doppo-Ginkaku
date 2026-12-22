"""Compare immutable Git trees without checking out or executing pull request code."""
import ast
from collections import defaultdict
import hashlib
from difflib import SequenceMatcher
import os
from pathlib import Path
import re
import subprocess
import sys

from . import POLICY, IncompleteEvidence
from .policy import categories, policy

MAX_DIFF = 380_000
MAP = Path(__file__).resolve().parents[3] / "project-map" / "scripts"


def git(root, *args, auth=None, stdin=None):
    env = dict(PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", GIT_LITERAL_PATHSPECS="1")
    if auth:
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
                   GIT_CONFIG_VALUE_0=auth)
    run = subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, *args], cwd=root, env=env,
                         input=stdin, capture_output=True, timeout=120)
    if run.returncode:
        raise ValueError(f"Git {args[0]} 失败，请核对修订、权限及历史深度")
    return run.stdout


def revision(root, ref):
    return git(root, "rev-parse", "--verify", "--end-of-options", ref+"^{commit}").decode().strip()


def tree(root, commit):
    entries = {}
    for item in git(root, "ls-tree", "-rlz", commit).split(b"\0"):
        if item:
            meta, path = item.split(b"\t", 1)
            mode, kind, oid, size = meta.decode().split()
            entries[path.decode()] = (mode, oid, int(size) if kind == "blob" else 0)
    return entries


def blob(root, entries, path):
    mode, oid, size = entries[path]
    if not mode.startswith("100") or size > 2_000_000:
        raise ValueError("需要人工处理特殊文件或超大文件")
    return git(root, "cat-file", "blob", oid)


def base_policy(root, base):
    entries = tree(root, base)
    if POLICY not in entries:
        raise ValueError("目标分支缺少 " + POLICY)
    return policy(blob(root, entries, POLICY))


def python_blobs(root, entries):
    """Bound Git subprocesses and memory when inspecting large repositories."""
    pending = [p for p in entries if p.endswith(".py")]
    for start in range(0, len(pending), 32):
        names = pending[start:start+32]
        if any(not entries[p][0].startswith("100") or entries[p][2] > 2_000_000 for p in names):
            raise ValueError("Python 文件类型或大小超出审查范围")
        query = "".join(entries[p][1]+"\n" for p in names)
        contents = git(root, "cat-file", "--batch", stdin=query.encode())
        pos = 0
        for name in names:
            _, oid, size = entries[name]
            nl = contents.index(b"\n", pos)
            if contents[pos:nl] != f"{oid} blob {size}".encode():
                raise ValueError("无法读取完整文件")
            yield name, contents[nl+1:nl+1+size]
            pos = nl + size + 2


def python_graph(root, entries):
    """Share project-map's static import resolution, retaining module-level edges."""
    sys.path.insert(0, str(MAP))
    try:
        from pm_sources import index_sources, read_imports, resolve_module
    finally:
        sys.path.pop(0)
    units = index_sources(entries)
    edges, copies, syntax = set(), defaultdict(set), {}
    for path, source in python_blobs(root, entries):
        module = path[:-3]
        try:
            obj = ast.parse(source, filename=path, type_comments=True)
        except (SyntaxError, ValueError):
            syntax[path] = None
            continue
        syntax[path] = hashlib.sha256(ast.dump(obj).encode()).hexdigest()
        for target, level, member, _ in read_imports(obj, lambda *_: None, path):
            dotted = ".".join(s for s in (target, member) if s)
            dest = (resolve_module(module, dotted, level, units) if member else None)
            dest = dest or resolve_module(module, target, level, units)
            if dest and dest != module:
                edges.add((module, dest))
        for fn in ast.walk(obj):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and len(fn.body) >= 3:
                body = "\n".join(map(ast.dump, fn.body))
                copies[hashlib.sha256(body.encode()).hexdigest()].add((path, fn.name))
    return edges, copies, syntax


def new_cycles(old, new):
    graph = defaultdict(set)
    for key, dest in new:
        graph[key].add(dest)
    for key, dest in sorted(new - old):
        stack, seen = [dest], set()
        while stack:
            node = stack.pop()
            if node == key:
                yield key + " → " + dest
                break
            if node not in seen:
                seen.add(node)
                stack.extend(graph[node] - seen)


def line_comments(path, old, new):
    # Recognize only whole-line comments, not lines in block comments, raw strings or directives.
    if Path(path).suffix not in {".c", ".cpp", ".cc", ".h", ".java", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs"}:
        return False
    if any(marker in old or marker in new for marker in ('/*', '"""', '`', '\\\n', 'R"')):
        return False
    if re.search(r"(?im)^\s*//\s*(?:@|\+build|eslint|prettier|nolint|go:|#)", old + "\n" + new):
        return False

    def code(text):
        return [line for line in text.splitlines() if not re.match(r"^\s*//(?:\s|$)", line)]
    return code(old) == code(new)


def classify_file(root, path, before, after, old_syntax, syntax, cfg):
    old = blob(root, before, path) if path in before else b""
    new = blob(root, after, path) if path in after else b""
    if b"\0" in old or b"\0" in new:
        raise ValueError("无法审查二进制内容")
    old_text, new_text = old.decode(), new.decode()
    left, right = old_text.splitlines(), new_text.splitlines()
    changed_lines = [line for op, a, b, c, d in SequenceMatcher(None, left, right).get_opcodes()
                     if op != "equal" for line in left[a:b] + right[c:d]]
    if path in syntax and syntax[path] is None:
        raise ValueError("无法解析变更后的 Python 文件")
    comment = (path in syntax and syntax.get(path) == old_syntax.get(path)
               and before[path][0] == after[path][0] and not any(
                   re.search(r"#!|coding[=:]|noqa|type:|pragma|nosec|fmt:", s, re.I) for s in changed_lines))
    if path in before and path in after and before[path][0] == after[path][0]:
        comment |= line_comments(path, old_text, new_text)
    return categories(path, "\n".join(changed_lines), comment, cfg)


def new_duplicates(copies, old_copies):
    return [sorted(f"{p}:{name}" for p, name in locations) for key, locations in copies.items()
               if len(locations) > 1 and locations - old_copies.get(key, set())]


def inspect_change(root, base, head):
    cfg = base_policy(root, base)
    ancestor = git(root, "merge-base", "--all", base, head).decode().splitlines()
    if len(ancestor) != 1:
        raise ValueError("无法确定唯一共同祖先")
    if ancestor[0] != base:
        raise IncompleteEvidence("当前提交没有包含最新目标分支。请同步目标分支后重试，以验证合并后的行为。")
    before, after = tree(root, ancestor[0]), tree(root, head)
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    if not changed:
        raise ValueError("没有可审查的变更")
    if POLICY in changed:
        if POLICY not in after:
            raise ValueError("不能通过普通 PR 删除审批配置")
        policy(blob(root, after, POLICY))  # syntax only. The calculation always uses base.
    diff = git(root, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--ignore-submodules=none",
               "--full-index", "--unified=6", ancestor[0], head, "--")
    if len(diff) > MAX_DIFF or not diff or b"\nBinary files " in diff:
        raise ValueError("差异过大、二进制或不完整，无法完整审查，请拆分变更")
    old_edges, old_copies, old_syntax = python_graph(root, before)
    edges, copies, syntax = python_graph(root, after)
    tags = set()
    automated_only = True
    for path in changed:
        kinds = classify_file(root, path, before, after, old_syntax, syntax, cfg)
        tags.update(kinds)
        automated_only &= (kinds == {"docs"} or path == POLICY or
                           bool(re.fullmatch(r"\.github/framework/requests/[1-9]\d*\.json", path)))
    if len(changed) >= 30 and tags != {"docs"}:
        tags.add("architecture")
    similar = new_duplicates(copies, old_copies)
    return cfg, dict(base=base, head=head, ancestor=ancestor[0], paths=changed, categories=sorted(tags),
                     automated_only=automated_only, diff=diff.decode(), cycles=list(new_cycles(old_edges, edges)), similar=similar)
