"""Short, source-linked leads from a user task, never implied approval or coverage."""
from collections import Counter, defaultdict
import json
import re

from pm_impact import impact
from pm_reading import catalog, preview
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


def requirement_signals(path, task, limit):
    """Flag only exact repetitions and opposed wording over the same terms."""
    payload = json.loads(path.read_bytes())
    rows = payload.get("items") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError("provide an intake checkpoint or requirement list")
    phrases, signs, findings = {}, {}, []
    negative = re.compile(r"不允许|不能|不得|禁止|不可|不应|无需|\b(?:must not|never|cannot)\b")
    positive = re.compile(r"允许|可以|必须|需要|应当|\b(?:must|can|allow)\b")
    seen = set()
    for item in rows + ([dict(id="@task", text=task)] if task else []):
        if (not isinstance(item, dict) or not isinstance(item.get("text"), str)
                or not item["text"].strip() or not isinstance(item.get("id"), str)
                or not item["id"].strip() or item["id"] in seen):
            raise ValueError("requirements need unique IDs and nonempty text")
        key = item["id"]
        seen.add(key)
        text = normalize(item["text"]).strip("。.!！ ")
        polarity = -1 if negative.search(text) else (1 if positive.search(text) else 0)
        subject = re.sub(r"\s+", "", positive.sub("", negative.sub("", text)))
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
    return dict(total=len(findings), items=findings[:limit], truncated=len(findings) > limit)


def task_page(data, args):
    words = keywords(args.task, args.term)
    groups = defaultdict(list)
    objects = {obj["id"]: obj for _, obj in catalog(data)}
    handlers = {}
    for obj in objects.values():
        if obj["kind"] not in CATEGORIES:
            continue
        record = obj.get("record", {})
        for route in record.get("apiIds", []):
            handlers.setdefault(route, []).append(obj["id"])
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
    priority = {name: pos for pos, name in enumerate(ORDER[args.stage])}
    candidates = sorted((i, priority[group], group, key)
                        for group, rows in groups.items() for i, (_, key) in enumerate(sorted(rows)))
    items = []
    for _, _, group, key in candidates[args.start:args.start + args.limit]:
        obj = objects[key]
        item = dict(preview(obj), group=group)
        if not args.brief and args.stage != "wish":
            target = handlers[key][0] if len(handlers.get(key, [])) == 1 else key
            record = objects[target].get("record")
            if record and objects[target]["kind"] in ("function", "method"):
                info = impact(objects, target, 0, 2)
                item["upstream"] = dict(apis=info["apis"], tests=info["testCandidates"],
                                        examples=[r["id"] for r in info["items"]])
                item["signature"] = record["signature"]
        items.append(item)
    page = dict(total=len(candidates), counts=dict(Counter(group for _, _, group, _ in candidates)),
                start=args.start, items=items, warnings=len(data["warnings"]))
    if not items and not candidates:
        page["gap"] = "no static match; add project-specific --term values and inspect dynamic registrations"
    elif set(groups) == {"identity"}:
        page["gap"] = "identity candidates only; add the feature's project-specific --term"
    return page
