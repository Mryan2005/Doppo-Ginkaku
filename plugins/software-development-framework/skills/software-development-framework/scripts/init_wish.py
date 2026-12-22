"""Read-only checks on reconstructed requirements, independent of design completion."""
import re

from design_markdown import markdown_parts
from init_design_sections import DESIGN, REFERENCE, WISH, documented_items
from pm_task import compare_requirements

ROW = re.compile(r"- (R\d{3,}) · (.*)")
EMPTY = {"", "…", "...", "待补", "TODO", "待填写", "待确认", "待定", "未知"}
FIELDS = ("角色", "场景与目标", "可观察结果")


def wish_part(text):
    for number, info, line in markdown_parts(text):
        if info is None and line.strip() == DESIGN:
            return "".join(text.splitlines(keepends=True)[:number - 1])
    return text


def wish_rows(text, errors):
    active = False
    wishes = {}
    for number, info, raw in markdown_parts(text):
        if info is not None:
            continue
        line = raw.strip()
        if line.startswith("## "):
            if active:
                break
            active = line == WISH
        elif active and (match := ROW.fullmatch(line)):
            key, claim = match.groups()
            if key in wishes:
                errors.append(f"{key} 第 {number} 行重复需求编号")
            else:
                wishes[key] = claim
        elif active and re.match(r"[-*]\s+R\d", line):
            errors.append(f"第 {number} 行需求格式应为 - R001 · 内容 · 来源")
    if not wishes:
        errors.append("未识别到 /wish 编号条目，请人工对照原文，不能据此判断需求缺失")
    return wishes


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


def audit(root, files, data, text, cases):
    errors, notes, rows = [], [], []
    wishes = wish_rows(text, errors)
    changes, evidence = documented_items(root, files, data, wishes, errors)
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
