"""Compute a check run from independently collected evidence. No merge or signing APIs."""
import re

from review_safety import material_flags
from .policy import CATEGORIES, LABELS, requirement

ICONS = {"passed": "✅", "failed": "❌", "waiting": "⏳", "timed_out": "⌛", "na": "—", "blocked": "❌"}


def clean(value):
    if material_flags(str(value)):
        return "已隐藏敏感内容"
    value = " ".join(str(value).split())
    return re.sub(r"[|<>`@\[\]\\*!#_~]", " ", value)[:340]


def result(state, message):
    return {"state": state, "message": message}


def static_checks(change, *, packet=None):
    cycles, copies = change["cycles"], change["similar"]
    checks = {
        "architecture": result("failed", "新增循环依赖 " + "、".join(cycles)) if cycles else
        result("passed", "Python 静态导入未发现新增循环"),
        "reuse": result("failed", f"发现 {len(copies)} 组相似函数 " + "、".join(copies[0])) if copies else
        result("passed", "未发现新增重复的 Python 函数体"),
    }
    if "diff" in change:
        flags = material_flags(change if packet is None else packet)
        for key, category in (("privacy", "联系信息"), ("security", "凭据")):
            if key in flags:
                checks[key] = result("failed", f"材料可能含明文{category}，停止送审并核对原件")
            elif flags:
                checks[key] = result("blocked", "材料未送审")
            else:
                checks[key] = result("passed", f"本地静态检查未见明文{category}")
    return checks


def check_rows(cfg, checks, tags, expired):
    blockers, waiting, timeout = [], [], False
    rows = ["| 检查项目 | 结果 | 说明 |", "| --- | --- | --- |"]
    for key, label in LABELS.items():
        item = checks.get(key, result("waiting", "等待独立证据"))
        state = item["state"]
        advisory = cfg["checks"][key] == "advisory"
        if state == "na" and not (tags <= {"docs", "policy"} and key in {"requirements", "design", "code_review"}):
            state = "blocked"
        if state == "waiting" and expired:
            state = "timed_out"
        if state == "waiting":
            waiting.append(label)
        elif state not in {"passed", "na"} and not advisory:
            blockers.append(label)
            timeout |= state == "timed_out"
        icon = "⚠️ 提示" if advisory and state not in {"passed", "na", "waiting"} else ICONS.get(state, "❌")
        rows.append(f"| {label} | {icon} | {clean(item['message'])} |")
    return rows, blockers, waiting, timeout


def approval_row(approved, objections, need, personal):
    missing = len(set(approved)) < need
    note = "、".join(approved) or ("等待作者确认此版本" if personal and missing else "等待批准" if missing else "无需审批")
    if objections:
        note = "要求修改 " + "、".join(objections)
    row = (f"| {'本人确认' if personal else '人工审批'} | {'⏳' if missing else '✅'} "
                f"{len(set(approved))}/{need} | {clean(note)} |")
    return missing, row


def conclusion_for(blockers, waiting, timeout, missing, personal):
    actions = []
    if blockers:
        title = f"🔴 禁止合并 · {len(blockers)} 个阻塞项"
        conclusion = "timed_out" if timeout else "failure"
    elif waiting:
        title, conclusion = "⏳ 自动检查中", None
    elif missing:
        title, conclusion = ("🟠 等待本人确认此版本" if personal else "🟠 等待团队批准"), "action_required"
        if personal:
            actions = [dict(label="确认此版本", description="仅确认当前 PR、目标版本和提交", identifier="confirm-version")]
    else:
        title, conclusion = "🟢 合并检查通过", "success"
    return title, conclusion, actions


def gate(cfg, change, checks, approved=(), objections=(), *, draft=False, expired=False):
    tags = set(change["categories"])
    level, need = requirement(cfg, tags)
    personal = cfg["mode"] == "personal"
    rows, blockers, waiting, timeout = check_rows(cfg, checks, tags, expired)
    if objections:
        blockers.append("有未解决的变更请求")
    if draft:
        blockers.append("仍是草稿")
    missing, row = approval_row(approved, objections, need, personal)
    rows.append(row)
    title, conclusion, actions = conclusion_for(blockers, waiting, timeout, missing, personal)
    heading = (f"**{'个人' if personal else '团队'}模式** · {level} · "
               + "、".join(CATEGORIES[k] for k in sorted(tags)) + f" · {len(change['paths'])} 个文件")
    summary = f"{heading}\n\n目标 `{change['base'][:12]}` · 提交 `{change['head'][:12]}`\n\n" + "\n".join(rows)
    if blockers:
        summary += "\n\n阻塞原因：" + "、".join(blockers)
    payload = dict(output=dict(title=title, summary=summary), actions=actions,
                   status="completed" if conclusion else "in_progress")
    if conclusion:
        payload["conclusion"] = conclusion
    return payload
