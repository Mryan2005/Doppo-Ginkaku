"""Join routes, handles, tables and evidenced Codex business processes to the package graph."""
import ast
from hashlib import sha256
import json

from pm_api import contract, routes
from pm_classes import link_bases
from pm_messages import python_receivers
from pm_native import native_interfaces
from pm_references import Definitions, References
from pm_sources import NATIVE, SOURCES
from pm_tables import format_ddl, python_tables, sql_records
from pm_java import java_models


def inspect_architecture(root, files, units, nodes, edges, digests, warn):
    symbols, entities, pending, counts = [], {}, [], {}
    models = java_models(root, files, warn)
    native = {}
    definitions = Definitions([c for n in nodes.values() for c in n.get("classes", [])],
                              [fn for n in nodes.values() for fn in n.get("functions", [])])
    for n in nodes.values():
        n["room"] = {"local": "项目模块", "stdlib": "标准库", "framework": "应用框架"}.get(n["kind"], "扩展依赖")

    def item(key, name, kind, level, room, file, line, role):
        n = nodes.setdefault(key, dict(id=key, name=name, kind=kind, level=level, room=room,
                                        declarations=[], evidence=[], columns=[]))
        n["evidence"].append(dict(file=file, line=line, role=role))
        return n

    def relate(source, target, kind, file, line, label):
        edges.append(dict(source=source, target=target, kind=kind, file=file, line=line, label=label))

    def handle(file, entry):
        info, line = entry["handle"], entry["line"]
        key = f'handle:{info["mode"]}:{file}:{line}:{entry["name"]}'
        role = "接收消息" if info["mode"] == "window" else "导出操作"
        n = item(key, entry["name"], "handle", 0, "接口句柄", file, line, role)
        n["handle"] = info
        for group, label in (("factories", "获取句柄"), ("releases", "释放句柄")):
            for site in info.get(group, []):
                if site["file"] == file and site["line"] == line and site["function"] == info["handler"]:
                    continue
                n["evidence"].append(dict(file=site["file"], line=site["line"],
                                          role=label+" · "+site["function"]+"()"))
        if file.endswith(".py"):
            relate(key, owner(file), "receiver", file, line, info["handler"]+"()")

    def table(name, op, line, columns, related, ddl=""):
        key = "table:" + name.lower()
        n = item(key, name, "table", 2, "关系数据", file, line, op)
        n["columns"] = list(dict.fromkeys(n["columns"] + columns))
        if ddl:
            options = n.setdefault("definitions", [])
            if ddl not in options:
                options.append(ddl)
            source = "源码 DDL · 已排版并隐藏字符串"
            if len(options) > 1:
                source += " · 多份定义，请分别核对"
            n.update(ddl="\n\n".join(options), ddlType=source)
        if file.endswith(".py"):
            relate("local:" + units[file[:-3]], key, "access", file, line, op)
        for target, at in related:
            pending.append((key, target, file, at, "外键", False, False))
        return key

    def owner(file):
        return "local:" + units[file[:-3]]

    for file in files:
        if not file.endswith(SOURCES):
            continue
        try:
            raw = (root / file).read_bytes()
            counts[file] = len(raw.splitlines())
            digests[file] = sha256(raw).hexdigest()
            if file.endswith(NATIVE):
                native[file] = raw.decode("utf-8-sig")
                continue
            if file.endswith(".sql"):
                for record in sql_records(raw.decode("utf-8-sig"), 1):
                    table(*record)
                continue
            if file.endswith(".java"):
                entity = models.get(file)
                if entity:
                    cls, name, line, cols, joins, key_sites = entity
                    key = table(name, "JPA 映射", line, cols, [])
                    entities.setdefault(cls, set()).add(key)
                    nodes[key]["evidence"].extend(key_sites)
                    for other, column, at, cascade in joins:
                        pending.append((key, other, file, at, column, True, cascade))
                continue
            tree = ast.parse(raw)
            if definitions.classes or definitions.functions:
                try:
                    References(file, units, definitions).visit(tree)
                except RecursionError:
                    warn(file, 0, "语法树嵌套过深，部分函数或成员引用未能识别")
            for fn in ast.walk(tree):
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                symbols.append([file, fn.lineno, fn.name])
                for method, path, line in routes(fn):
                    key = f"api:{file}:{line}:{method}"
                    n = item(key, method+" "+path, "api", 0, "API", file, fn.lineno, "处理函数")
                    n["api"] = dict(contract(fn, path), method=method, registered=line)
                    relate(key, owner(file), "route", file, line, fn.name+"()")
            for entry in python_receivers(tree):
                handle(file, entry)
            for record in python_tables(tree, file, warn, raw.decode("utf-8", errors="replace")):
                table(*record)
        except (OSError, UnicodeError, SyntaxError, ValueError, RecursionError):
            if not file.endswith(".py"):
                warn(file, 0, "未能读取源码或 SQL 文件")
    for file, entry in native_interfaces(native):
        handle(file, entry)
    for key, target, file, line, label, jpa, cascade in pending:
        choices = entities.get(target, set()) if jpa else {"table:" + target.lower()}
        if len(choices) == 1 and next(iter(choices)) in nodes:
            relate(key, next(iter(choices)), "relation", file, line, label)
            if cascade:
                edges[-1]["cascade"] = True
        else:
            warn(file, line, "表关系目标未确认：" + target)
    for n in nodes.values():
        if n.get("classes"):
            link_bases(n["classes"])
        n.pop("definitions", None)
        if n["kind"] != "table" or "ddl" in n:
            continue
        java = any(r["role"] == "JPA 映射" for r in n["evidence"])
        lines = n["columns"]
        for e in edges:
            if e["source"] == n["id"] and e["kind"] == "relation":
                parent = nodes[e["target"]]
                pk = [c.split()[0] for c in parent["columns"] if "PRIMARY KEY" in c and not c.startswith("PRIMARY KEY")]
                if len(pk) == 1:
                    action = " ON DELETE CASCADE" if e.get("cascade") else ""
                    lines = lines + [f'FOREIGN KEY ({e["label"]}) REFERENCES {parent["name"]}({pk[0]})' + action]
        n["ddl"] = format_ddl("CREATE TABLE " + n["name"], lines)
        if lines:
            n["ddlType"] = "按 " + ("JPA" if java else "ORM") + " 映射推导 · 非迁移脚本"
        else:
            n["ddlType"] = "结构不完整 · 仅供核对"
    stamp = sha256(json.dumps(["receivers-v1", digests], sort_keys=True).encode()).hexdigest()[:16]
    return dict(stamp=stamp, symbols=symbols, lines=counts)


def chart_steps(steps, lines):
    """Normalize 1-based transitions. Old, ordered notes describe a linear path."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("a business flow needs source-backed steps")
    result = []
    for number, step in enumerate(steps, 1):
        if (not isinstance(step, dict) or not isinstance(step.get("file"), str)
                or type(step.get("line")) is not int or not 0 < step["line"] <= lines.get(step["file"], 0)
                or not isinstance(step.get("text"), str) or not step["text"].strip()):
            raise ValueError(f"step {number} needs text, a project file and a valid line")
        title = step.get("title", step["text"])
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"step {number} needs a nonempty title")
        links = step.get("links", [])
        if not isinstance(links, list):
            raise ValueError("business links must be an array")
        paths = step.get("next", [{"to": number + 1}] if number < len(steps) else [])
        if not isinstance(paths, list):
            raise ValueError(f"step {number} next must be an array")
        outcome = step.get("outcome")
        if "outcome" in step and (paths or outcome not in ("success", "failure")):
            raise ValueError(f"step {number} outcome requires a terminal success or failure")
        outgoing, labels, targets = [], set(), set()
        for path in paths:
            target = path.get("to") if isinstance(path, dict) else None
            if type(target) is not int or not 1 <= target <= len(steps) or target in targets:
                raise ValueError(f"step {number} needs distinct targets in 1..{len(steps)}")
            label = path.get("label", "")
            if (not isinstance(label, str) or label.strip() in labels
                    or (len(paths) > 1 or target <= number) and not label.strip()):
                raise ValueError(f"step {number} needs distinct labels for branches and loops")
            labels.add(label.strip())
            targets.add(target)
            outgoing.append(dict(to=target, label=label.strip()))
        result.append(dict(file=step["file"], line=step["line"], role=step["text"], title=title.strip(),
                           next=outgoing, links=links, outcome=outcome))

    seen, pending = set(), [1]
    while pending:
        number = pending.pop()
        if number not in seen:
            seen.add(number)
            pending.extend(path["to"] for path in result[number - 1]["next"])
    if len(seen) != len(steps):
        raise ValueError(f"unreachable business steps: {sorted(set(range(1, len(steps) + 1)) - seen)}")
    return result


def add_business(data, annotations):
    """Only Codex-authored, source-backed descriptions may become business rooms."""
    arch = data["architecture"]
    groups = annotations.get("business", [])
    if not isinstance(groups, list):
        raise ValueError("business must be an array of flows")
    if not groups:
        return
    if annotations.get("architecture") != arch["stamp"]:
        data["warnings"].append(dict(file="AI", line=0, message="项目代码已变，需重新提炼业务流程"))
        return
    nodes = {n["id"]: n for n in data["nodes"]}
    additions, edges = [], []
    for index, flow in enumerate(groups):
        if not isinstance(flow, dict) or not all(isinstance(flow.get(f), str) and flow[f].strip()
                                                for f in ("room", "name", "summary")):
            raise ValueError("business requires room, name and summary")
        steps = chart_steps(flow.get("steps"), arch["lines"])
        key = "flow:" + str(index)
        for s in steps:
            for target in s["links"]:
                if not isinstance(target, str) or target not in nodes:
                    raise ValueError(f"unrecognized business link: {target}")
                a, b = (target, key) if nodes[target]["kind"] in ("api", "handle") else (key, target)
                edges.append(dict(source=a, target=b, kind="business", file=s["file"],
                                  line=s["line"], label=s["role"]))
        additions.append(dict(id=key, name=flow["name"], kind="flow", room=flow["room"],
                              layers=[1], declarations=[], declaredOnly=False, summary=flow["summary"],
                              evidence=steps))
    data["nodes"].extend(additions)
    data["edges"].extend(edges)
