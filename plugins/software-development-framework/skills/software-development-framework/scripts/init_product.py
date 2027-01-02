"""Project-wide product definition, before per-process and per-requirement drafts."""
import re

from design_markdown import markdown_parts
from init_business import BUSINESS, SITE, WISH, sections

PRODUCT_PATH = "docs/requirements/product.md"
PRODUCT = "## 产品定义（/product）"
DOCUMENTS = (PRODUCT_PATH, "README.md", "README.zh.md")
FIELDS = ("用途", "使用者", "边界")
LABEL = re.compile(r"^(?:产品)?(用途|目标用户|使用者|责任边界|边界|Purpose|Users|Scope)\s*[:：]\s*(.+)$", re.I)
BOLD = re.compile(r"^\*\*([^*：:]+)[:：]?\*\*\s*[:：]?\s*")
ALIASES = {"目标用户": "使用者", "责任边界": "边界", "purpose": "用途", "users": "使用者", "scope": "边界"}
SENSITIVE = re.compile(r"[:=`@]|密码|密钥|口令|\b(?:password|secret|token|api[_ -]?key|bearer)\b", re.I)
INTRO = re.compile(r"^(?:本(?:项目|程序|应用|系统|服务|工具)(?:是|供|帮助|服务于|面向|用[来于]|为)|"
                   r"(?:这是|面向|专为|旨在|用于|帮助)|(?:This (?:project|app|service|tool) |An? .{1,50} for ))", re.I)
AUDIENCE = re.compile(r"^(?:本(?:项目|程序|应用|系统|服务|工具))?面向(?!对象)([^，。；：的]{1,32}?)(?:提供|[，。；]|$)")


def document_clues(path):
    """Read only labelled facts or a short self-description outside examples."""
    with path.open("rb") as stream:
        prefix = stream.read(16385)
        if len(prefix) > 16384:
            prefix = prefix.rpartition(b"\n")[0]
        text = prefix.decode("utf-8-sig", errors="replace")
    try:
        for number, info, line in markdown_parts(text):
            if info is not None or not line or line[0].isspace():
                continue
            label = BOLD.sub(r"\1：", line.removeprefix("- ").removeprefix("* "))
            if match := LABEL.fullmatch(label):
                field, value = match.groups()
            elif number <= 12 and INTRO.match(line):
                field, value = "用途", line
            else:
                continue
            value = re.sub(r"\s+`README(?:\.zh)?\.md:\d+`$", "", value).strip()
            if 0 < len(value) <= 200 and len(line) <= 600 and not SENSITIVE.search(value):
                yield ALIASES.get(field.lower(), field), value, number, line
                if field == "用途" and (who := AUDIENCE.match(value)):
                    yield "使用者", who[1].strip() + "（文档目标）", number, line
    except SyntaxError:
        pass  # A truncated prefix may end inside a code block.


def documented_scope(root, files, excerpts):
    from pm_text_contracts import prose

    clues = {key: {} for key in FIELDS}
    for name in DOCUMENTS:
        if name in files:
            for key, value, number, line in document_clues(root / name):
                value = prose(value)
                if len(clues[key]) < 3 and value not in clues[key]:
                    source = f"{name}:{number}"
                    clues[key][value] = f"`{source}`"
                    excerpts[source] = line
    return clues


def prior_notice(clues):
    missing = [key for key, values in clues.items() if not any(
        site.startswith(f"`{PRODUCT_PATH}:") for site in values.values())]
    if missing:
        return (f"请先回读 `{PRODUCT_PATH}`。原稿未自动识别的字段有{'、'.join(missing)}。"
                "以下其他来源仅供对照，不代表原稿结论。")
    return f"已有 `{PRODUCT_PATH}`，保留原稿，按当前实现核对差异。"


def scope_line(key, values, default):
    if not values:
        return f"**{key}** {default}"
    fact = "、".join(f"{v} {s}" for v, s in values.items())
    note = "（多处表述，请核对差异）" if len(values) > 1 else ""
    return f"**{key}** {fact}{note}"


def source_line(clues, sample, fallback):
    sites = [s for values in clues.values() for s in values.values()] + [c.source for c in sample]
    sources = "、".join(dict.fromkeys(sites)) or fallback or "缺少可核实的产品依据，请补充使用场景。"
    return "**来源** " + sources


def product_evidence(root, files, prepared, evidence):
    """For a legacy review, cite only supplied source evidence and the exact lines we selected."""
    _, entries, _, cases = prepared
    sample = entries[:3] or cases[:1]
    excerpts = {}
    clues = documented_scope(root, files, excerpts)
    if evidence is not None:
        known = {item["source"] for item in evidence}
        sample = [case for case in sample if case.source.strip("`") in known]
        evidence.extend(dict(source=source, text=line) for source, line in excerpts.items() if source not in known)
    return clues, sample


def infer_product(root, files, prepared, *, guide=None, evidence=None):
    """Bounded evidence from the same snapshot used to reconstruct the business model."""
    from pm_as_built import compact
    from pm_text_contracts import prose

    entries = prepared[1]
    clues, sample = product_evidence(root, files, prepared, evidence)
    rows = [PRODUCT, "静态反推，产品意图待确认。"]
    if PRODUCT_PATH in files:
        rows.append(prior_notice(clues))
    purpose = "待确认用户要解决的问题和预期结果"
    if guide:
        purpose = "地图导读 · " + prose(guide["summary"])
    actor = "待确认实际使用者"
    if entries and sample:
        actor = compact([c.actor for c in sample]) + "（由入口推断，实际使用者待确认）"
    rows.extend((scope_line("用途", clues["用途"], purpose), scope_line("使用者", clues["使用者"], actor),
                 scope_line("边界", clues["边界"], "外部交接与明确排除项待确认")))
    if sample:
        kind = "可见入口" if entries else "数据或类型线索，未确认对外能力"
        rows.append(f"**{kind}** " + "、".join(f"{c.label} {c.source}" for c in sample))
    fallback = f"`{evidence[0]['source']}`" if evidence else None
    rows.append(source_line(clues, sample, fallback))
    return "\n\n".join(rows)


def product_parts(text, *, reference=""):
    """Return the exact chapter and the remaining analysis, skipping fenced examples."""
    start = end = None
    for index, title in sections(text):
        if title in (BUSINESS, WISH) and end is None:
            end = index
        if title.startswith(("## 产品定义", "## /product")):
            if title not in (PRODUCT, "## 产品定义", "## /product") or start is not None or end is not None:
                raise ValueError(f"请在业务建模之前只写一次 {PRODUCT}")
            start = index
        elif start is not None and end is None and title.startswith("## "):
            raise ValueError("产品定义与业务建模之间不能插入其他章节")
    if start is None:
        return "", text
    if end is None:
        raise ValueError("产品定义后缺少业务建模或需求分析章节")
    lines = text.splitlines(keepends=True)
    return "".join(lines[start:end]), "".join(lines[:start] + [reference] + lines[end:])


def with_product(text, chapter):
    index = next((i for i, name in sections(text) if name in (BUSINESS, WISH)), None)
    if index is None:
        raise ValueError("缺少业务建模或需求分析章节")
    lines = text.splitlines(keepends=True)
    lines.insert(index, chapter.rstrip() + "\n\n")
    return "".join(lines)


def check_product(chapter, evidence):
    fields = {}
    for _, info, line in markdown_parts(chapter):
        if info is not None or not (match := re.fullmatch(r"\*\*(用途|使用者|边界|来源)\*\*\s*(.*)", line.strip())):
            continue
        name, value = match.groups()
        if name in fields or value.strip() in {"", "…", "...", "待补", "TODO"}:
            raise ValueError(f"产品定义字段重复或为空 {name}")
        fields[name] = value.strip()
    if missing := {*FIELDS, "来源"} - fields.keys():
        raise ValueError("产品定义缺少 " + "、".join(sorted(missing)))
    if (not re.fullmatch(rf"{SITE}(?:\s*、\s*{SITE})*", fields["来源"])
            or set(re.findall(SITE, chapter)) - {item["source"] for item in evidence}):
        raise ValueError("产品定义来源须引用本次核实的声明或 evidence 摘录")


def bind_product(root, files, prepared, text, evidence, stored, *, saving):
    """Pin existing definitions and bring legacy drafts into the same independent reviews."""
    if stored is not None and PRODUCT_PATH not in files:
        raise ValueError(f"请用 --file {PRODUCT_PATH} 纳入已有产品定义，核对差异并保留原稿")
    chapter, _ = product_parts(text)
    if not chapter:
        # Never promote a competing README claim when an existing definition needs a human reading.
        primary = {PRODUCT_PATH} if stored is not None else files
        inferred = infer_product(root, primary, prepared, evidence=evidence)
        check_product(inferred, evidence)
        return with_product(text, inferred)
    check_product(chapter, evidence)
    if saving and stored is not None:
        existing = stored.decode("utf-8-sig").splitlines()[1:]
        if "\n".join(existing).strip() != chapter.partition("\n")[2].strip():
            raise ValueError(f"候审产品定义与 {PRODUCT_PATH} 不同。请核对差异，沿用原稿时省略该章节。")
    return text
