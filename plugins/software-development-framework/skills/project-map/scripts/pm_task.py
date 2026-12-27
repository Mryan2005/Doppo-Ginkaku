"""Short, source-linked leads from a user task, never implied approval or coverage."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

from pm_impact import impact
from pm_reading import catalog, location, preview
from pm_search import normalize

# Common bilingual concepts seed the search. --term supplies the project's own vocabulary.
CONCEPTS = (
    ("收藏", "favorite", "favourite", "bookmark", "starred"),
    ("词典", "字典", "单词", "词条", "dictionary", "lexicon", "word"),
    ("历史", "history"), ("查询", "搜索", "search", "lookup"),
    ("订单", "order"), ("支付", "payment", "checkout"),
    ("库存", "stock", "inventory"), ("重试", "retry", "reconnect"),
    ("采集", "爬虫", "spider", "crawl"), ("通知", "notify", "notification"),
    ("登录", "身份", "鉴权", "认证", "login", "auth", "current_user"),
    ("权限", "permission", "authorize", "access_control"),
)
IDENTITY = re.compile(r"login|auth(?!or(?!iz|is))|current_?user|permission|require_?user|session_?user|鉴权|权限|登录")
CATEGORIES = {
    "api": "interfaces", "handle": "interfaces", "table": "tables", "flow": "flows",
    "class": "classes", "method": "reuse", "function": "reuse", "local": "modules",
}
ORDER = {
    "wish": ("interfaces", "flows", "tables", "identity", "classes", "reuse", "tests", "modules"),
    "design": ("classes", "reuse", "tables", "interfaces", "identity", "flows", "tests", "modules"),
    "dev": ("reuse", "interfaces", "tables", "identity", "tests", "classes", "flows", "modules"),
    "verify": ("tests", "interfaces", "reuse", "tables", "identity", "classes", "flows", "modules"),
}


def keywords(task, terms):
    text = normalize(task)
    if len(text) > 1000 or len(terms) > 16 or any(not normalize(t) or len(t) > 80 for t in terms):
        raise ValueError("use a short task and at most 16 nonempty terms of up to 80 characters")
    words = {normalize(t) for t in terms}
    words.update(re.findall(r"[a-z][a-z0-9_]{2,}", text))
    words.difference_update({"add", "the", "for", "and", "with", "user", "new", "fix", "can", "support"})
    for group in CONCEPTS:
        if any(key in text or key in words for key in group):
            words.update(group)
    # Preserve project-specific Chinese identifiers even without a translation.
    words.update(re.findall(r"[\u4e00-\u9fff]{2,}", text))
    if not words:
        raise ValueError("provide the feature name or an explicit --term")
    return words


class TaskScope:
    """Collect focused matches before pagination, independently of the project overview."""

    MANY = 5

    def __init__(self):
        self.files = set()
        self.count = self.groups = self.requirements = 0
        self.keys = []
        self.upstream = {}

    def match(self, obj):
        self.count += 1
        if self.count < self.MANY:
            self.keys.append(obj["id"])
        if file := location(obj).get("file"):
            self.files.add(file)

    def needs_impact(self):
        return 0 < self.count < self.MANY and self.groups < 3 and len(self.files) < 3

    def observe_impact(self, info):
        # Candidates may share callers, so keep the largest single impact, not a sum.
        for field in ("directSites", "total"):
            self.upstream[field] = max(self.upstream.get(field, 0), info[field])

    def estimate(self, gap, regression):
        signals = (
            (self.requirements, 2, "项有效需求"),
            (self.count, self.MANY, "个候选"),
            (self.groups, 3, "组候选"),
            (len(self.files), 3, "个匹配文件"),
            (self.upstream.get("total", 0), 3, "个上游入口"),
            (self.upstream.get("directSites", 0), 3, "处直接调用"),
        )
        reasons = [f"{count} {label}" for count, threshold, label in signals if count >= threshold]
        if gap:
            reasons.insert(0, "任务范围待核实")
        if regression:
            if regression["gapCount"]:
                gap = True
                reasons.insert(0, "回归范围待核实")
            if regression["scope"] == "all-python-tests":
                reasons.append("需全量 Python 回归")
            if len(regression["changed"]) >= 3 or regression["total"] >= 3:
                reasons.append(f"变更 {len(regression['changed'])} 个文件，候选测试文件 {regression['total']} 个")
        return dict(level="high" if reasons else "low", provisional=gap, suggestedLimit=4 if reasons else 2,
                    reasons=reasons[:3] or ["范围局部，候选和影响较少"])


def requirement_terms(item):
    negative = re.compile(r"不允许|不能|不得|禁止|不可|不应|无需|\b(?:must not|never|cannot)\b")
    positive = re.compile(r"允许|可以|必须|需要|应当|\b(?:must|can|allow)\b")
    text = normalize(item["text"]).strip("。.!！ ")
    polarity = -1 if negative.search(text) else (1 if positive.search(text) else 0)
    subject = re.sub(r"\s+", "", positive.sub("", negative.sub("", text)))
    return text, polarity, subject


def read_requirements(path):
    payload = json.loads(path.read_bytes())
    rows = payload.get("items") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError("provide an intake checkpoint or requirement list")
    if (all(isinstance(row, dict) and {"id", "source", "text", "status"} <= row.keys() for row in rows)
            and any("kind" in row for row in rows)):
        # Only a complete typed intake can distinguish ideas from unresolved user decisions.
        shared = str(Path(__file__).resolve().parents[2] / "software-development-framework" / "scripts")
        sys.path.insert(0, shared)
        try:
            from requirement_graph import advisory_ids, validate_graph
        finally:
            sys.path.remove(shared)
        validate_graph(rows)
        notes = advisory_ids(rows)
        return [row for row in rows if row["id"] not in notes]
    return rows


def requirement_signals(path, task, limit, *, scope=None):
    """Flag only exact repetitions and opposed wording over the same terms."""
    return compare_requirements(read_requirements(path), task, limit, scope=scope)


def compare_requirements(rows, task, limit, *, scope=None):
    phrases, signs, findings = {}, {}, []
    seen = set()
    for item in rows + ([dict(id="@task", text=task)] if task else []):
        if (not isinstance(item, dict) or not isinstance(item.get("text"), str)
                or not item["text"].strip() or not isinstance(item.get("id"), str)
                or not item["id"].strip() or item["id"] in seen):
            raise ValueError("requirements need unique IDs and nonempty text")
        key = item["id"]
        seen.add(key)
        text, polarity, subject = requirement_terms(item)
        if not subject:
            continue
        status = item.get("status", "confirmed")
        if polarity and (subject, -polarity) in signs:
            findings.append(dict(kind="possible_conflict", ids=[signs[subject, -polarity], key]))
        if text in phrases:
            original, state = phrases[text]
            kind = "possible_conflict" if {status, state} == {"confirmed", "excluded"} else "possible_duplicate"
            findings.append(dict(kind=kind, ids=[original, key]))
        phrases.setdefault(text, (key, status))
        signs.setdefault((subject, polarity), key)
    if scope is not None:
        scope.requirements = sum(item.get("status") not in ("excluded", "deferred") for item in rows)
    return dict(total=len(findings), items=findings[:limit], truncated=len(findings) > limit)


def task_catalog(data):
    objects, handlers = {}, defaultdict(list)
    for _, obj in catalog(data):
        objects[obj["id"]] = obj
        for route in obj.get("record", {}).get("apiIds", []):
            handlers[route].append(obj["id"])
    return objects, handlers


def candidate_impacts(scope, objects, handlers, visible=()):
    """Check small candidate sets before slicing. Only visible rows need example chains."""
    keys = set(visible)
    check = scope.needs_impact()
    if check:
        keys.update(scope.keys)
    targets = {k: handlers[k][0] if len(handlers.get(k, [])) == 1 else k for k in keys}
    shown = {targets[k] for k in visible}
    summaries = {}
    for target in set(targets.values()):
        obj = objects[target]
        if "record" in obj and obj["kind"] in ("function", "method", "attribute"):
            summaries[target] = impact(objects, target, 0, 2 if target in shown else 0)
            if check:
                scope.observe_impact(summaries[target])
    return {k: (summaries[targets[k]], objects[targets[k]]["record"]["signature"])
            for k in visible if targets[k] in summaries}


def task_groups(objects, words, args, scope):
    groups = defaultdict(list)
    for obj in objects.values():
        if obj["kind"] not in CATEGORIES:
            continue
        record = obj.get("record", {})
        name = normalize(obj["name"] + " " + obj.get("api", {}).get("handler", ""))
        where = normalize(obj.get("file", ""))
        primary = sum(t in name for t in words)
        supporting = sum(t in where for t in words)
        group = CATEGORIES[obj["kind"]]
        if record.get("testCandidate"):
            group = "tests"
        elif group in ("reuse", "classes", "interfaces") and IDENTITY.search(name):
            group = "identity"
        if not primary and not supporting and (group != "identity" or not any(
                key in args.task.casefold() or key in words
                for key in ("用户", "个人", "收藏", "账号", "user", "account", "favorite", "bookmark"))):
            continue
        groups[group].append((-(primary * 4 + supporting), obj["id"]))
        scope.match(obj)
    return groups


def rank_candidates(groups, stage):
    priority = {name: pos for pos, name in enumerate(ORDER[stage])}
    return sorted((i, priority[group], group, key)
                        for group, rows in groups.items() for i, (_, key) in enumerate(sorted(rows)))


def task_items(current, objects, details):
    items = []
    for _, _, group, key in current:
        obj = objects[key]
        item = dict(preview(obj), group=group)
        if key in details:
            info, item["signature"] = details[key]
            item["upstream"] = dict(apis=info["apis"], tests=info["testCandidates"],
                                    examples=[r["id"] for r in info["items"]])
        items.append(item)
    return items


def task_page(data, args, *, scope=None):
    scope = scope or TaskScope()
    words = keywords(args.task, args.term)
    objects, handlers = task_catalog(data)
    groups = task_groups(objects, words, args, scope)
    scope.groups = len(groups)
    candidates = rank_candidates(groups, args.stage)
    current = candidates[args.start:args.start + args.limit]
    visible = [] if args.brief else [row[-1] for row in current]
    details = candidate_impacts(scope, objects, handlers, visible) if args.stage != "wish" else {}
    items = task_items(current, objects, details)
    page = dict(total=len(candidates), counts=dict(Counter(group for _, _, group, _ in candidates)),
                start=args.start, items=items, warnings=len(data["warnings"]))
    if not items and not candidates:
        page["gap"] = "no static match; add project-specific --term values and inspect dynamic registrations"
    elif set(groups) == {"identity"}:
        page["gap"] = "identity candidates only; add the feature's project-specific --term"
    return page
