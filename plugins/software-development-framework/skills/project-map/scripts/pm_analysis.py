"""Read-only triage for /analyze. Locations and investigation ideas, never a defect verdict."""
import ast
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import islice, zip_longest
from pathlib import Path
import re
import sys

from pm_api import dotted
from pm_index import dependencies
from pm_native import source
from pm_quality import inspect_python, signals, test_path
from pm_sources import NATIVE, index_sources, read_imports
from pm_workspace import source_revision, sources


# Keep observations distinct from what still needs to be established by the reviewer.
RISKS = {
    "ignoredException": "宽泛捕获后忽略异常。核对失败是否被误报为成功，以及状态是否恢复。",
    "unreachable": "控制转移后还有语句。核对丢失的清理、通知或返回路径。",
    "mutableDefault": "函数默认值可变。连续调用两次，核对跨请求状态是否意外共享。",
    "uncheckedUnwrap": "检查返回空值或失败是否可达，核对调用方的不变量与恢复路径。",
    "eventReentry": "手动处理事件。核对回调重入时对象是否已关闭或状态尚未提交。",
}
IDEAS = {
    "syncWait": "定位等待所在的线程和调用频率。若阻塞交互，比较异步通知前后的响应延迟、取消与退出行为。",
    "loopExecute": "核对循环内调用是否产生数据库往返。比较批量操作的查询次数、延迟和事务语义。",
    "dynamicQml": "检查是否频繁构造相同组件。比较复用前后的帧耗时、内存和销毁行为。",
    "duplicateQueries": "核对相同语句是否在同一路径反复执行。先计数，再评估合并读取与一致性代价。",
    "duplicateBodies": "比较重复逻辑的契约、异常和变化原因。仅在语义一致时复用，并回归各调用方。",
    "duplicateStructures": "检查字段约束和生命周期是否相同，再决定是否共用类型。",
    "importCycles": "核对模块初始化顺序。尝试收窄依赖，比较不同导入顺序下的启动结果。",
    "layerCandidates": "核对数据层引用界面层的原因，验证数据逻辑能否脱离界面独立测试。",
    "complexFunctions": "按状态与失败路径补充分支测试，再判断是否需要拆分。",
    "longFunctions": "检查是否混合了不相关的职责，优先提取已有复用点。",
    "largeClasses": "检查成员是否具有不同的状态所有者，避免只按行数拆分类。",
}

LANGUAGES = {".py": "Python", **dict.fromkeys(NATIVE, "C/C++"), ".rs": "Rust", ".qml": "QML"}

# Lexical leads only. A call here does not establish thread affinity or reachability.
PATTERNS = {
    "C/C++": {
        "syncWait": re.compile(r"\b(?:QThread::[mu]?sleep|waitForFinished|waitForReadyRead|waitForStarted)\s*\("),
        "eventReentry": re.compile(r"\b(?:QCoreApplication::|QApplication::|qApp\s*->\s*)processEvents\s*\("),
    },
    "Rust": {
        "uncheckedUnwrap": re.compile(r"\.\s*unwrap\s*\(\s*\)"),
        "syncWait": re.compile(r"\b(?:std::)?thread::sleep\s*\("),
    },
    "QML": {"dynamicQml": re.compile(r"\bQt\.createQmlObject\s*\(")},
}


class PythonLeads(ast.NodeVisitor):
    def __init__(self):
        self.async_body = self.in_loop = False
        self.hits = []

    def visit_scope(self, node):
        if hasattr(node, "args"):
            defaults = [*node.args.defaults, *node.args.kw_defaults]
            for value in defaults:
                if isinstance(value, (ast.Dict, ast.List, ast.Set)):
                    self.hits.append(("mutableDefault", value.lineno))
        previous = self.async_body, self.in_loop
        self.async_body, self.in_loop = isinstance(node, ast.AsyncFunctionDef), False
        if not isinstance(node, ast.Lambda):
            for statement in node.body:
                self.visit(statement)
        self.async_body, self.in_loop = previous

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = visit_Lambda = visit_scope

    def visit_loop(self, node):
        self.visit(node.iter if hasattr(node, "iter") else node.test)
        previous, self.in_loop = self.in_loop, True
        for statement in node.body:
            self.visit(statement)
        self.in_loop = previous
        for statement in node.orelse:
            self.visit(statement)

    visit_For = visit_AsyncFor = visit_While = visit_loop

    def visit_ExceptHandler(self, node):
        if ((node.type is None or dotted(node.type) in ("Exception", "BaseException"))
                and len(node.body) == 1 and isinstance(node.body[0], ast.Pass)):
            self.hits.append(("ignoredException", node.lineno))
        self.generic_visit(node)

    def visit_Call(self, node):
        name = dotted(node.func)
        if self.async_body and name in ("time.sleep", "subprocess.run", "subprocess.call", "subprocess.check_output"):
            self.hits.append(("syncWait", node.lineno))
        if self.in_loop and name.rsplit(".", 1)[-1] in ("execute", "executemany"):
            self.hits.append(("loopExecute", node.lineno))
        self.generic_visit(node)


def page(details, rules, start, limit):
    # Interleave categories so one common pattern cannot fill the entire first page.
    counts = {k: len(details[k]) for k in rules if details.get(k)}
    groups = zip_longest(*(details[k] for k in counts))
    items = ((kind, item) for group in groups for kind, item in zip(counts, group) if item is not None)
    samples = []
    for kind, item in islice(items, start, start + limit):
        sites = item if isinstance(item, list) else [item]
        samples.append(dict(kind=kind, sites=sites[:4], siteCount=len(sites)))
    return dict(total=sum(counts.values()), counts=counts, items=samples,
                checks={x["kind"]: rules[x["kind"]] for x in samples})


def select_sources(root, paths):
    scopes = []
    for value in paths:
        path = Path(value)
        if (not value or path.is_absolute() or ".." in path.parts or not (root / path).exists()
                or (root / path).resolve() != root / path):
            raise ValueError("use an existing project-relative path without symlinks")
        scopes.append(path)

    selected, skipped = {}, Counter()
    for file in sorted(sources(root, scopes=scopes, extra=(".qml",))):
        language = LANGUAGES.get(Path(file).suffix)
        if test_path(file):
            skipped["testFiles"] += 1
        elif language:
            selected[file] = language
        else:
            skipped["otherSourcesAndManifests"] += 1
    return selected, skipped


def inspect_file(file, raw, language, units):
    if language == "Python":
        tree = ast.parse(raw)
        visitor = PythonLeads()
        visitor.visit(tree)
        imports = read_imports(tree, lambda *_: None, file)
        row = dict(quality=inspect_python(tree), lines=len(raw.splitlines()),
                   deps=dependencies(file, imports, units))
        return row, visitor.hits

    masked, _ = source(raw.decode("utf-8-sig"))
    hits = [(kind, number) for number, line in enumerate(masked.splitlines(), 1)
            for kind, pattern in PATTERNS[language].items() if pattern.search(line)]
    return None, hits


def analyze(root, paths, start=0, limit=5):
    if not root.is_dir() or not 0 <= start <= sys.maxsize - limit or not 1 <= limit <= 30:
        raise ValueError("expected an existing project, nonnegative start and limit in 1..30")
    selected, skipped = select_sources(root, paths)
    scanned, failures, rows, details, hashes = Counter(), [], {}, defaultdict(list), {}
    units = index_sources(selected)
    for file, language in selected.items():
        try:
            raw = (root / file).read_bytes()
            hashes[file] = sha256(raw).hexdigest()
            row, hits = inspect_file(file, raw, language, units)
            if row is not None:
                rows[file] = row
            for kind, line in hits:
                details[kind].append(dict(file=file, line=line))
            scanned[language] += 1
        except (OSError, SyntaxError, ValueError, RecursionError):
            failures.append(file)
    _, quality = signals(rows)
    details.update(quality)
    return dict(advisory=True, revision=source_revision(hashes), scanned=dict(scanned),
                skipped=dict(skipped), unreadableCount=len(failures), unreadable=failures[:limit],
                start=start, risks=page(details, RISKS, start, limit), ideas=page(details, IDEAS, start, limit))
