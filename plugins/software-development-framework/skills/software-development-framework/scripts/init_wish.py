"""Read-only checks on reconstructed requirements, independent of design completion."""
import re

from design_markdown import markdown_parts
from init_design_sections import DESIGN, REFERENCE, WISH, documented_items
from pm_task import compare_requirements
from requirement_graph import PRELIMINARY_FIELDS

ROW = re.compile(r"- (R\d{3,}) · (.*)")
EMPTY = {"", "…", "...", "待补", "TODO", "待填写", "待确认", "待定", "未知"}
FIELDS = ("角色", "场景与目标", "可观察结果")
PLAN_LABELS = {label: key for key, label in PRELIMINARY_FIELDS.items()}


def wish_part(text, *, only=False):
    start, stop = 0, None
    for number, info, line in markdown_parts(text):
        if info is not None:
            continue
        if line.strip() == DESIGN:
            stop = number - 1
            break
        if only and line.strip() == WISH:
            start = number - 1
    return "".join(text.splitlines(keepends=True)[start:stop])


def unnumbered_item(raw):
    item = re.match(r"^ {0,3}(?:[-*+]|\d+[.)、])\s+(.+)", raw)
    return item and not re.match(r"[`\[]?[A-Za-z]+(?:[-_.][A-Za-z]+)*[-_.]?\d+", item[1])


def _read_wish_line(number, raw, owner, wishes, plans, errors):
    """Follow the same indented ownership as the per-requirement Markdown split."""
    line = raw.strip()
    if match := ROW.fullmatch(line):
        key, claim = match.groups()
        if key in wishes:
            errors.append(f"{key} 第 {number} 行重复需求编号")
        wishes.setdefault(key, claim)
        return key
    if re.match(r"(?:[-*+]|\d+[.)、])\s+R\d", line):
        errors.append(f"第 {number} 行需求格式应为 - R001 · 内容 · 来源")
        return None
    if line and not raw[0].isspace():
        return None
    if field := re.fullmatch(r"  \*\*(.+?)\*\*(.*)", raw):
        name = PLAN_LABELS.get(field[1])
        if name or field[1] == "初步设计":
            if not owner or name in plans.get(owner, {}):
                errors.append(f"第 {number} 行初步设计缺少所属需求或字段重复")
            elif name:
                plans.setdefault(owner, {})[name] = field[2].strip()
            else:
                plans.setdefault(owner, {})
    return owner


def wish_rows(text, errors, *, advice=None):
    gaps = []
    last_id = 0
    active = False
    wishes, plans = {}, {}
    owner = None
    for number, info, raw in markdown_parts(text):
        if info is not None:
            continue
        line = raw.strip()
        if advice is not None:
            for digits in re.findall(r"(?<![A-Za-z0-9])R([0-9]{1,18})(?![0-9])", line):
                last_id = max(last_id, int(digits))
        if line.startswith("## "):
            if active and advice is None:
                break
            active = line == WISH
            owner = None
        elif active:
            owner = _read_wish_line(number, raw, owner, wishes, plans, errors)
            if advice is not None and unnumbered_item(raw):
                gaps.append(number)
    if not wishes:
        errors.append("未识别到 /wish 编号条目，请人工对照原文，不能据此判断需求缺失")
    _numbering_advice(advice, gaps, errors, last_id)
    return wishes, plans


def _numbering_advice(advice, gaps, errors, last_id):
    if advice is not None and (gaps or errors):
        candidates = "、".join(f"第 {line} 行 → R{last_id + i:03}" for i, line in enumerate(gaps[:8], 1))
        if candidates:
            advice.append(f"待核对的编号候选（共 {len(gaps)} 处，仅按本稿预排）{candidates}")
        advice.append("请先核对项目编号约定和原文，确有缺号或冲突再询问用户：需求编号要补入原文、另建对照表，还是暂不处理？可自定规则。")


def fields_of(text):
    fields = {}
    for part in text.split(" · "):
        for label in (*FIELDS, "已见结果"):
            if part.startswith(label):
                key = "可观察结果" if label == "已见结果" else label
                fields[key] = part[len(label):].lstrip(" ：:")
    return fields


def check_claim(key, body, errors, notes):
    fields = fields_of(body)
    if body.removesuffix("意图及排除项待确认").strip(" ·") in EMPTY:
        errors.append(f"{key} 缺少需求内容，不能只给来源")
    elif not fields or (" · " not in body and not any(body.startswith(name + " ") for name in FIELDS)):
        notes.append(f"{key} 自由文本，逐项核对角色、触发条件、目标和可观察结果")
    else:
        missing = [name for name in FIELDS if fields.get(name, "") in EMPTY]
        if missing:
            errors.append(f"{key} 缺少{'、'.join(missing)}，请补充源码事实或说明未知原因")
        result = fields.get("可观察结果", "")
        if result.startswith(("入口签名为", "绑定处理函数", "类 `", "表 `")):
            notes.append(f"{key} 静态线索待补，需从调用方核实业务目标与可观察结果")
    if statuses := re.findall(r"\bHTTP [45]\d{2}\b", body):
        notes.append(f"{key} 源码可见{'、'.join(dict.fromkeys(statuses))}，核对触发输入、错误反馈与失败后的状态")
    elif not re.search("失败|拒绝|异常|错误|无权|不存在|重复|限制|边界|为空|不适用|例外", body):
        notes.append(f"{key} 未识别例外条件，核对失败、权限或重复操作是否适用")


def audit(root, files, data, text, cases, *, existing=False):
    errors, notes, rows = [], [], []
    wishes, plans = wish_rows(text, errors, advice=notes if existing else None)
    changes, evidence = documented_items(root, files, data, wishes, errors)
    if plans and not errors:
        for key, item in zip(wishes, changes, strict=True):
            if key in plans:
                # Preserve the observed scenario when a later /wish revises this same ID.
                item["source"] += "\n" + wishes[key]
                item["preliminary"] = plans[key]
    for key, claim in wishes.items():
        body = REFERENCE.sub("", claim).strip(" ·。")
        check_claim(key, body, errors, notes)
        if body:
            rows.append(dict(id=key, text=body))
    for finding in compare_requirements(rows, "", len(rows) * 2)["items"]:
        reason = "可能重复，核对是否共享同一目标" if finding["kind"] == "possible_duplicate" else "表述可能冲突，核对条件和例外"
        left, right = finding["ids"]
        notes.append(f"{left} 与 {right} {reason}")
    covered = {f"`{file}:{line}`" for claim in wishes.values() for file, line in REFERENCE.findall(claim)}
    for case in cases:
        if case.source not in covered:
            notes.append(f"{case.source} {case.label} 未直接关联需求，核对是否已合并到其他场景或不在范围内")
    return wishes, changes, evidence, errors, notes


def report(errors, notes):
    rows = ["### 需求分析检查", "", f"结构与依据问题 {len(errors)} 项 · 待核对 {len(notes)} 项。静态检查不能确认产品意图。"]
    rows.extend("- 问题 · " + message for message in errors)
    grouped = {}
    for message in notes:
        key, _, detail = message.partition(" ")
        if re.fullmatch(r"R\d{3,}", key) and not detail.startswith("与 "):
            grouped.setdefault(detail, []).append(key)
        else:
            rows.append("- 待核对 · " + message)
    for detail, keys in grouped.items():
        rows.append("- 待核对 · " + "、".join(keys) + " " + detail)
    return "\n".join(rows)
