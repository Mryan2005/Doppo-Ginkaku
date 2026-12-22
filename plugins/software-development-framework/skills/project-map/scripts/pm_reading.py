"""Small, source-linked reading lists for Codex and the offline viewer."""
from collections import Counter
from itertools import chain

from pm_impact import impact
from pm_search import GROUPS, match_rank, normalize


def class_members(node, indexed):
    for cls in node.get("classes", []):
        location = dict(file=cls["file"], classId=cls["id"])
        yield node, dict(location, kind="class", id=cls["id"], name=cls["name"],
                         line=cls["line"], purpose=cls.get("purpose", ""), record=cls)
        for m in chain(cls["attributes"], cls["methods"]):
            indexed.add((cls["file"], m["line"]))
            if "setterLine" in m:
                indexed.add((cls["file"], m["setterLine"]))
            kind = "method" if "signature" in m else "attribute"
            yield node, dict(location, kind=kind, id=m["id"], name=cls["name"]+"."+m["name"],
                             line=m["line"], purpose=m.get("purpose", ""), record=m)


def catalog(data, owner=None):
    """One lookup scheme for packages, their members and standalone functions."""
    files, indexed = {}, set()
    for node in ([owner] if owner else data["nodes"]):
        yield node, node
        for file in node.get("files", []):
            files[file] = node
        for fn in node.get("functions", []):
            indexed.add((fn["file"], fn["line"]))
            yield node, dict(id=fn["id"], kind="function", name=fn["name"], file=fn["file"],
                             line=fn["line"], purpose=fn.get("purpose", ""), record=fn)
        yield from class_members(node, indexed)
    for file, line, name in data["architecture"]["symbols"]:
        if file in files and (file, line) not in indexed:
            yield files[file], dict(id=f"function:{file}:{line}", kind="function", name=name,
                                    file=file, line=line)


def location(item):
    if "file" in item:
        return dict(file=item["file"], line=item["line"])
    evidence = item.get("evidence")
    if evidence:
        return dict(file=evidence[0]["file"], line=evidence[0]["line"])
    if len(item.get("files", [])) == 1:
        return dict(file=item["files"][0])
    return {}


def guide_text(obj, key):
    value = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(value, str) or not value.strip() or (key != "id" and len(value) > 400):
        raise ValueError(f"guide {key} needs 1-400 characters")
    return value.strip()


def guide_entries(obj, key):
    values = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(values, list) or not values:
        raise ValueError(f"guide {key} needs a nonempty array")
    return values


def resolve_stop(stop, found, sites):
    key, step = stop.pop("key"), stop["step"]
    if key not in found:
        raise ValueError(f"unknown reading target: {key}")
    node, obj = found[key]
    if step is not None:
        if obj["kind"] != "flow" or type(step) is not int or not 1 <= step <= len(node["evidence"]):
            raise ValueError(f"invalid reading step for {key}")
        source = node["evidence"][step-1]
    else:
        source = obj
    stop.update(id=node["id"], title=obj["name"], kind=obj["kind"], **location(source))
    if "classId" in obj:
        stop["classId"] = obj["classId"]
    if obj["kind"] in ("method", "attribute"):
        stop["memberId"] = key
    if obj["kind"] == "function":
        if "record" in obj:
            stop["functionId"] = key
        else:
            sites.append((node, dict(location(obj), role="导读 · "+obj["name"]+"()")))


def guide_targets(data, paths):
    wanted = {s["key"] for path in paths for s in path["stops"]}
    return {obj["id"]: (n, obj) for n, obj in catalog(data) if obj["id"] in wanted}


def add_guide(data, notes):
    """Resolve only existing identities. Reading order is not a graph edge."""
    if "guide" not in notes:
        return
    if notes.get("architecture") != data["architecture"]["stamp"]:
        data["warnings"].append(dict(file="AI", line=0, message="项目代码已变，已停用旧的项目导读"))
        return
    guide = notes["guide"]

    paths, sites = [], []
    summary = guide_text(guide, "summary")
    for path in guide_entries(guide, "paths"):
        stops = [dict(key=guide_text(s, "id"), step=s.get("step"), why=guide_text(s, "why"))
                 for s in guide_entries(path, "stops")]
        paths.append(dict(question=guide_text(path, "question"), answer=guide_text(path, "answer"), stops=stops))
    found = guide_targets(data, paths)
    for path in paths:
        for stop in path["stops"]:
            resolve_stop(stop, found, sites)
    for node, site in sites:
        node.setdefault("guideSites", []).append(site)
    data["guide"] = dict(summary=summary, paths=paths)


def preview(obj):
    row = dict(id=obj["id"], kind=obj["kind"], name=obj["name"], **location(obj))
    if obj["kind"] == "function":
        row["moduleLevel"] = "record" in obj
    fn = obj.get("api") or obj.get("handle")
    if fn:
        row["handler"] = fn["handler"]
    purpose = obj.get("purpose") or obj.get("ai", {}).get("role") or obj.get("summary")
    if purpose:
        row["purpose"] = purpose[:160]
    return row


def related(data, owner, obj):
    """Yield evidence for one selection only, including reverse references."""
    if "record" in obj:
        record = obj["record"]
        if obj["kind"] == "class":
            for m in chain(record["attributes"], record["methods"]):
                yield dict(id=m["id"], name=m.get("signature", m["name"]), line=m["line"])
        else:
            yield from record["uses"]
    elif obj["kind"] == "flow":
        for i, step in enumerate(obj["evidence"], 1):
            yield dict(step=i, title=step["title"], **location(step), links=step["links"], next=step["next"])
    elif obj is owner:
        yield from owner_evidence(data, owner)


def owner_evidence(data, owner):
    for site in owner.get("evidence", []):
        yield dict(**location(site), role=site["role"])
    for cls in owner.get("classes", []):
        yield dict(id=cls["id"], name=cls["name"], **location(cls))
    if owner["kind"] == "local":
        for _, fn in catalog(data, owner):
            if fn["kind"] == "function":
                yield preview(fn)
    for edge in data["edges"]:
        if owner["id"] in (edge["source"], edge["target"]):
            yield {k: edge[k] for k in ("source", "target", "file", "line", "kind", "label") if k in edge}
    for file in owner.get("files", []):
        yield dict(file=file)


def selected_page(data, target, start, limit, result):
    rows = []
    pair = next(((n, obj) for n, obj in catalog(data) if obj["id"] == target), None)
    if not pair:
        raise ValueError(f"unknown reading target: {target}")
    n, obj = pair
    result.update(selected=preview(obj), owner=n["id"], stamp=n.get("stamp"))
    if "record" in obj:
        for key in ("signature", "apiIds", "testCandidate"):
            if key in obj["record"]:
                result["selected"][key] = obj["record"][key]
    total = 0
    for total, row in enumerate(related(data, n, obj), 1):
        if start < total <= start + limit:
            rows.append(row)
    return dict(result, total=total, items=rows)


def count_object(counts, owner, obj):
    kind = obj["kind"]
    counts[kind] += 1
    if kind in ("class", "method", "attribute") and not obj.get("purpose"):
        counts["unexplainedMembers" if kind != "class" else "unexplainedClasses"] += 1
    if owner is obj and kind != "flow" and not obj.get("ai"):
        counts["unexplainedObjects"] += 1


def search_page(data, term, only, start, limit, result, on_match):
    counts, samples, rows = Counter(), Counter(), []
    priorities = {"flow": 0, "api": 1, "handle": 1, "local": 3, "table": 4}
    for owner, obj in catalog(data):
        kind = obj["kind"]
        count_object(counts, owner, obj)
        if only and kind not in GROUPS.get(only, (only,)):
            continue
        if not term and not only and kind not in priorities and not (kind == "function" and obj["name"] == "main"):
            continue
        priority = match_rank(obj, term) if term else priorities.get(kind, 2)
        if priority is None:
            continue
        if term and on_match:
            on_match(obj)
        if not term and not only:
            # Show the first example of each kind before filling the page with more routes.
            priority += samples[kind] * (max(priorities.values())+1)
            samples[kind] += 1
        rows.append((priority, owner, obj))
    return render_page(rows, counts, start, limit, result)


def render_page(rows, counts, start, limit, result):
    rows.sort(key=lambda r: r[0])
    page = []
    for _, owner, obj in rows[start:start+limit]:
        row = preview(obj)
        if obj is not owner:
            row["owner"] = owner["id"]
        page.append(row)
    return dict(result, counts=counts, total=len(rows), items=page)


def read_project(data, query="", target=None, start=0, limit=8, only=None, trace=None, *, on_match=None):
    """Return one page of orientation or evidence from the local scan."""
    if start < 0 or not 1 <= limit <= 50:
        raise ValueError("expected nonnegative start and limit in 1..50")
    term = normalize(query)
    result = dict(project=data["project"], architecture=data["architecture"]["stamp"],
                  files=len(data["architecture"]["lines"]), relationships=len(data["edges"]),
                  warnings=len(data["warnings"]), start=start)
    if data.get("guide"):
        result["summary"] = data["guide"]["summary"]
    if trace is not None:
        records = {obj["id"]: obj for _, obj in catalog(data) if "record" in obj or obj["kind"] == "api"}
        return dict(result, **impact(records, trace, start, limit), selected=preview(records[trace]))
    if target is not None:
        return selected_page(data, target, start, limit, result)
    return search_page(data, term, only, start, limit, result, on_match)
