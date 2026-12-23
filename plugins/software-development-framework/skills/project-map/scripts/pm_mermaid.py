"""One source of stage boundaries for the offline viewer and Markdown flowcharts."""
from collections import Counter
import re

from pm_text_contracts import plain


def group_steps(steps):
    """Collapse unconditional chains without crossing decisions, joins or loop entries."""
    incoming = Counter(edge["to"] for step in steps for edge in step["next"])
    following = {}
    for i, step in enumerate(steps, 1):
        paths = step["next"]
        if i == 1 or len(paths) != 1 or paths[0].get("label") or incoming[i] > 1:
            continue
        to = paths[0]["to"]
        if to != 1 and incoming[to] == 1 and len(steps[to - 1]["next"]) <= 1:
            following[i] = to
    joined = set(following.values())
    groups = []
    for i in range(1, len(steps) + 1):
        if i in joined:
            continue
        group = [i]
        while i in following:
            i = following[i]
            group.append(i)
        groups.append(group)
    return groups


def quoted(value):
    # Keep source labels inside one quoted token, even for Markdown fences and HTML.
    text = re.sub(r'["`<>|#&%\\{}\[\]]', lambda m: f"#{ord(m[0])};", plain(value))
    return '"' + text + '"'


def diagram(steps, groups):
    owner = {step: i for i, group in enumerate(groups, 1) for step in group}
    lines = ["```mermaid", "flowchart TD"]
    edges = []
    for i, group in enumerate(groups, 1):
        first, last = steps[group[0] - 1], steps[group[-1] - 1]
        title = first["title"]
        if len(group) > 1 and not last["next"]:
            title += " · " + last["title"]
        outcome = {"success": "成功", "failure": "失败"}.get(last.get("outcome"))
        if outcome:
            title += " · " + outcome
        paths = last["next"]
        left, right = ("{", "}") if len(paths) > 1 else ("[", "]") if paths else ("([", "])")
        lines.append(f"    N{i}{left}{quoted(title)}{right}")
        for path in paths:
            tag = "|" + quoted(path["label"]) + "|" if path.get("label") else ""
            edges.append(f"    N{i} -->{tag} N{owner[path['to']]}")
    return "\n".join([*lines, *edges, "```"])


def charts(steps):
    groups = group_steps(steps)
    detail = diagram(steps, [[i] for i in range(1, len(steps) + 1)])
    general = diagram(steps, groups) if len(groups) < len(steps) else detail
    return dict(groups=groups, general=general, detail=detail)
