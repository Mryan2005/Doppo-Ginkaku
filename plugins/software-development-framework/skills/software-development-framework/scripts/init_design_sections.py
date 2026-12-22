"""Bind reconstructed /wish entries to real declarations and their /design cases."""
import ast
from collections import defaultdict
from pathlib import Path
import re

from design_markdown import PYTHON_FENCES, design_parts
from pm_as_built import declaration, production
from pm_native import DECLARATION, source as mask_native
from pm_reading import catalog
from pm_text import label
from pm_workspace import BUILDS, EXTRA
from pm_sources import NATIVE, SOURCES

WISH, DESIGN = "## 需求分析（/wish）", "## 建模与详细设计（/design）"
REFERENCE = re.compile(r"来源\s*`([^`\n]+):(\d+)`")
SYMBOL = re.compile(r"\b(?:func(?:tion)?|class|struct|interface|enum|fn|def|fun|type|const|let|impl)\s+([\w$]+)")


def declared_symbols(data):
    """Use scanner facts, never an author's prose, for an independent logic review."""
    facts = defaultdict(list)
    for _, item in catalog(data):
        kind = item["kind"]
        if kind in {"function", "method", "class"} and production(item):
            symbol = declaration(item) if "record" in item and kind != "class" else item["name"]
            facts[item["file"], item["line"]].append(f"{kind} {symbol}")
        elif kind in {"api", "handle", "table"}:
            info = item.get("api") or item.get("handle", {})
            detail = f"{kind} {label(item, False)}"
            if info.get("handler"):
                detail += " → " + info["handler"]
            if info.get("statuses"):
                detail += " · HTTP " + ", ".join(map(str, info["statuses"]))
            for row in filter(production, item["evidence"]):
                facts[row["file"], row["line"]].append(detail)
                if info.get("registered"):
                    facts[row["file"], info["registered"]].append(detail)
    return facts


def declaration_name(source, suffix):
    if not source or source.startswith(("//", "/*", "*", "#", "--")):
        return None
    if suffix in NATIVE + (".java", ".cs") and (decl := DECLARATION.match(source)):
        if decl[1].strip() not in {"return", "throw", "new", "delete", "else", "case"}:
            return decl[2]
    match = SYMBOL.search(re.split(r"[\"'`=;{]", source, 1)[0])
    return match[1] if match else None


def supplemental_symbol(root, file, line, cache):
    """Expose only declaration names from unindexed sources, never literal values."""
    path = Path(file)
    if (path.name in BUILDS or path.suffix not in SOURCES + EXTRA or path.suffix == ".py"
            or not production(dict(file=file))):
        return []
    if file not in cache:
        text = (root / file).read_text(encoding="utf-8-sig")
        cache[file] = mask_native(text)[0].splitlines() if path.suffix in NATIVE else text.splitlines()
    if not 1 <= line <= len(cache[file]):
        return []
    symbol = declaration_name(cache[file][line - 1].strip(), path.suffix)
    return ["声明 " + symbol] if symbol else []


def additional_sources(root, files, claim, key, lengths, errors):
    # Secondary references may be conditions or assertions, not declarations.
    for file, number in REFERENCE.findall(claim)[1:]:
        if file in files and file not in lengths:
            with (root / file).open("rb") as stream:
                lengths[file] = sum(1 for _ in stream)
        if not 1 <= int(number) <= lengths.get(file, 0):
            errors.append(f"{key} 附加来源失效 {file}:{number}，请核对文件和行号")


def documented_items(root, files, data, wishes, errors):
    facts, cache = declared_symbols(data), {}
    changes, evidence, lengths = [], [], {}
    for number, (key, claim) in enumerate(wishes.items(), 1):
        additional_sources(root, files, claim, key, lengths, errors)
        ref = REFERENCE.search(claim)
        if key != f"R{number:03d}":
            errors.append(f"{key} 需求编号应为 R{number:03d}")
        if not ref or ref[1] not in files:
            location = ref[0] if ref else ""
            errors.append(f"{key} 缺少本次修订的源码依据 {location}")
            continue
        file, line = ref[1], int(ref[2])
        symbols = facts.get((file, line)) or supplemental_symbol(root, file, line, cache)
        if not symbols:
            errors.append(f"{key} 请引用当前实现的声明、入口或表操作位置 {file}:{line}")
            continue
        source = f"{file}:{line}"
        observed = "，".join(dict.fromkeys(symbols))[:600]
        # The confirmed request is limited to documenting an observed implementation.
        changes.append(dict(source=f"/init · {source}", status="confirmed",
                            text=f"记录 {observed} 的模型、行为和验收依据，不确认产品意图。"))
        evidence.append(dict(source=source, text=observed))
    return changes, evidence


def verified_excerpts(root, files, excerpts):
    """Check short, explicitly supplied contract excerpts without exporting surrounding lines."""
    if not isinstance(excerpts, list):
        raise ValueError("evidence 应为源码摘录列表")
    cache = {}
    for entry in excerpts:
        source, text = entry["source"], entry["text"]
        name, _, line = source.rpartition(":")
        if (not line.isdecimal() or name not in files or not isinstance(text, str)
                or not text.strip() or len(text) > 600):
            raise ValueError("请提供带真实位置的简短源码摘录")
        if name not in cache:
            cache[name] = (root / name).read_text(encoding="utf-8-sig").splitlines()
        start = int(line) - 1
        original = cache[name][start:start + len(text.splitlines())]
        if start < 0 or "\n".join(original).strip() != text.strip():
            raise ValueError(f"摘录与当前项目不符 {source}")
        yield dict(source=source, text=text)


def real_skeleton(part):
    if part.info[0].lower() in PYTHON_FENCES:
        return any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                   for node in ast.parse(part.content).body)
    return any(line.strip() and line.strip() != "..." and not line.strip().startswith(("//", "#", "--", "/*"))
               for line in part.content.splitlines())


def coverage_for(key, section, parts, scaffold):
    tests = [name for part in parts for name in part.cases or {}]
    skip = {"pseudocode", "uml", "ui", "theme", "sql-like"}
    if not scaffold:
        skip.update({"text", "plaintext", "md", "markdown"})
    skeletons = [p.content for p in parts if p.info and p.info[0].lower() not in skip
                 and real_skeleton(p)]
    if not tests or not any(p.behavior for p in parts) or len(skeletons) < 2:
        raise ValueError(f"{key} 同一小节需要行为伪代码、验收用例、源码与测试骨架")
    for name in tests:
        if not any(re.search(r"(?<![\w])(?:test_)?" + re.escape(name) + r"(?!\w)", stub)
                   for stub in skeletons[1:]):
            raise ValueError(f"{key} 缺少 {name} 对应的测试骨架")
    return dict(section=section, tests=tests)


def check_model(overview):
    for part in overview:
        text = part.content.strip()
        if text not in {"", "...", "待补", "待确认", "TODO"} and not text.startswith(("#", "<!--")):
            return
    raise ValueError("请先说明系统边界、对象关系或交互模型")


def split_parts(text, wishes, *, scaffold):
    """Section markers inside fenced code must not create a wish or a mapping."""
    phases, sections, overview = [], {}, []
    active = None
    for part in design_parts(text):
        line = part.content.strip() if part.info is None else ""
        if line in (WISH, DESIGN):
            phases.append(line)
        if line.startswith(("## ", "### ")):
            active = None
        if phases == [WISH, DESIGN]:
            active = include_design(sections, overview, active, part, line)
    if phases != [WISH, DESIGN] or not wishes or wishes.keys() != sections.keys():
        raise ValueError("需求分析与详细设计必须按顺序出现，需求 ID 逐项对应")
    check_model(overview)
    return {k: coverage_for(k, *v, scaffold) for k, v in sections.items()}


def include_design(sections, overview, active, part, line):
    if match := re.match(r"### (D\d{3,}) (R\d{3,})(?: |$)", line):
        section, key = match.groups()
        if key in sections or section[1:] != key[1:]:
            raise ValueError(f"{key} 的设计编号重复或不一致")
        active = []
        sections[key] = section, active
    if active is not None:
        active.append(part)
    elif not sections:
        overview.append(part)
    return active
