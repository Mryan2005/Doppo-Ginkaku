"""Split reviewed as-built business flows once and bind them to the source-backed wishes."""
from collections import defaultdict
import re

from design_markdown import markdown_parts


BUSINESS = "## 业务建模（/business-model）"
WISH = "## 需求分析（/wish）"
FLOW_FIELD = re.compile(r"\*\*业务流程\*\*\s+(B[0-9]{3,}(?:\s*、\s*B[0-9]{3,})*)")
FIELDS = {"关联需求", "参与者", "触发", "业务对象", "流程", "规则与例外", "结果", "来源"}
REFERENCE = re.compile(r"来源\s*`([^`\n]+):(\d+)`")
SITE = r"`([^`\n]+:[1-9][0-9]*)`"


def _fields(key, body):
    fields = {}
    for _, info, line in markdown_parts(body):
        if info is not None:
            continue
        match = re.fullmatch(r"\*\*(.+?)\*\*\s*(.*)", line.strip())
        if match and match[1] in FIELDS:
            name, value = match.groups()
            if name in fields or value.strip() in {"", "…", "...", "待补", "TODO"}:
                raise ValueError(f"{key} 业务字段重复或为空 {name}")
            fields[name] = value.strip()
    if missing := FIELDS - fields.keys():
        raise ValueError(f"{key} 缺少业务字段 " + "、".join(sorted(missing)))
    return fields


def _metadata(key, body, keys, sources):
    fields = _fields(key, body)
    ids = [item.strip() for item in fields["关联需求"].split("、")]
    if len(ids) != len(set(ids)) or any(k not in keys for k in ids):
        raise ValueError(f"{key} 关联需求重复或不存在")
    if not re.fullmatch(rf"{SITE}(?:\s*、\s*{SITE})*", fields["来源"]):
        raise ValueError(f"{key} 请用反引号标注业务来源文件和行号")
    if sources is not None:
        cited = set(re.findall(SITE, fields["来源"]))
        related = set().union(*(sources[k] for k in ids))
        if cited - related or any(not (sources[k] & cited) for k in ids):
            raise ValueError(f"{key} 业务来源须对应每条关联需求已核实的位置")
    return ids


def sections(text):
    """Recognize explicit process sections, never mistake a partial model for a legacy draft."""
    for number, info, raw in markdown_parts(text):
        line = raw.strip()
        if info is not None or not line.startswith(("## ", "### ")):
            continue
        if line in {"## 业务建模", "## /business-model"}:
            line = BUSINESS
        elif line in {"## 需求分析", "## /wish"}:
            line = WISH
        elif line.startswith(("## 业务建模", "## /business-model")) and line != BUSINESS:
            raise ValueError(f"第 {number} 行请用 {BUSINESS} 标注业务章节")
        yield number - 1, line


def boundaries(headings):
    """Identify the process chapter without accepting stray B headings as common prose."""
    starts = [i for i, s in headings if s == BUSINESS]
    wishes = [i for i, s in headings if s == WISH]
    if starts and (len(starts) != 1 or len(wishes) != 1 or starts[0] >= wishes[0]):
        raise ValueError("业务建模必须在需求分析之前且只出现一次")
    for number, name in headings:
        if re.match(r"### B[0-9]+\b", name) and not (starts and starts[0] < number < wishes[0]):
            raise ValueError(f"第 {number+1} 行业务流程缺少所属业务建模章节")
    if starts:
        return starts[0], wishes[0]


def check_wish_links(text):
    """In a combined draft only the process chapter owns the mapping."""
    for number, info, raw in markdown_parts(text):
        if info is not None:
            continue
        if raw.strip() == "## 建模与详细设计（/design）":
            break
        if FLOW_FIELD.fullmatch(raw.strip()):
            raise ValueError(f"第 {number} 行重复指定业务流程，合稿请只在业务建模的关联需求中登记")


def split_business(text, keys, sources=None):
    """Keep the preamble on each file, but never duplicate a flow across /wish documents."""
    headings = list(sections(text))
    area = boundaries(headings)
    if not area:
        return text, {}, {}
    start, end = area
    lines = text.splitlines(keepends=True)
    check_wish_links(text)
    blocks = [(i, s) for i, s in headings if start < i < end]
    if not blocks:
        raise ValueError("业务建模缺少流程")
    intro = "".join(lines[:blocks[0][0]])
    documents, links = {}, defaultdict(list)
    for (number, heading), (stop, _) in zip(blocks, [*blocks[1:], (end, "")], strict=True):
        match = re.fullmatch(r"### (B[0-9]{3,}) \S.*", heading)
        if not match or match[1] in documents:
            raise ValueError(f"第 {number+1} 行业务流程编号重复或标题无效")
        key = match[1]
        block = "".join(lines[number:stop])
        for item in _metadata(key, block, keys, sources):
            links[item].append(key)
        documents[key] = {"business": (intro + block).encode()}
    if missing := set(keys) - links.keys():
        raise ValueError("需求缺少关联业务流程 " + "、".join(sorted(missing)))
    return "".join(lines[:start] + lines[end:]), documents, dict(links)


def _legacy_model(prepared, refs):
    """Match older two-chapter drafts by audited declaration, never by row order."""
    from pm_as_built import Case, business_model

    entries = defaultdict(list)
    for case in prepared[-1]:
        entries[case.source].append(case)
    selected = []
    for locations in refs.values():
        site = "`" + locations[0] + "`"
        group = entries[site]
        # The declaration was verified by the intake audit, even for unindexed languages.
        selected.append(group[0] if len(group) == 1 else Case(site, "调用方待确认", "", "", site, trace={}))
    return business_model((*prepared[:3], selected))


def bind_business(text, wishes, changes, prepared):
    refs = {key: [f"{file}:{line}" for file, line in REFERENCE.findall(claim)] for key, claim in wishes.items()}
    sources = {key: set(sites) for key, sites in refs.items()}
    _, _, links = split_business(text, wishes, sources)
    if not links:
        start = next((i for i, title in sections(text) if title == WISH), None)
        if start is None:
            raise ValueError("缺少需求分析章节")
        lines = text.splitlines(keepends=True)
        lines.insert(start, _legacy_model(prepared, refs) + "\n\n")
        text = "".join(lines)
        _, _, links = split_business(text, wishes, sources)
    for key, item in zip(wishes, changes, strict=True):
        item["business_flows"] = links[key]
    return text
