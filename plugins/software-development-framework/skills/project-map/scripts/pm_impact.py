"""Follow references upstream without turning a callback or an import into a call."""
from collections import deque
from pathlib import PurePosixPath


def mark_entries(nodes):
    """Associate verified route handler locations and possible test functions with definitions."""
    routes = {}
    for n in nodes:
        if "api" in n:
            site = n["evidence"][0]
            routes.setdefault((site["file"], site["line"], n["api"]["handler"]), []).append(n["id"])

    def mark(fn, file):
        if ids := routes.get((file, fn["line"], fn["name"])):
            fn["apiIds"] = ids
        name = PurePosixPath(file).name
        if fn["name"].startswith("test") and (name.startswith("test_") or name.endswith("_test.py")):
            fn["testCandidate"] = True

    for n in nodes:
        for fn in n.get("functions", []):
            mark(fn, fn["file"])
        for cls in n.get("classes", []):
            for method in cls["methods"]:
                mark(method, cls["file"])


def upstream_entries(records, target):
    queue = deque([target])
    parents = {target: None}
    entries = []
    while queue:
        key = queue.popleft()
        item = records[key]
        record = item["record"]
        for route in record.get("apiIds", []):
            entries.append(("api", records[route], key))
        if record.get("testCandidate"):
            entries.append(("test", item, key))
        for use in record["uses"]:
            source = use.get("callerId") or use.get("functionId")
            if use["kind"] == "reference" or source in parents or source not in records:
                continue
            if records[source]["kind"] not in ("function", "method"):
                continue
            parents[source] = (key, use)
            queue.append(source)
    return parents, entries


def impact(records, target, start, limit):
    """Return one shortest evidence chain per API or test, constructing only the requested page."""
    if target not in records or records[target]["kind"] not in ("function", "method", "attribute"):
        raise ValueError("impact requires a module function, method or attribute ID")
    parents, entries = upstream_entries(records, target)

    def entry(kind, item, key):
        hops = []
        row = dict(kind=kind, id=item["id"], name=item["name"], entry=key, hops=hops)
        while parents[key]:
            if len(hops) == 12:
                row["continueAt"] = key
                break
            dest, use = parents[key]
            hops.append(dict(source=key, target=dest, kind=use["kind"], file=use["file"], line=use["line"]))
            key = dest
        return row

    sites = records[target]["record"]["uses"]
    references = sum(s["kind"] == "reference" for s in sites)
    apis = sum(kind == "api" for kind, _, _ in entries)
    return dict(apis=apis, testCandidates=len(entries)-apis, total=len(entries),
                directSites=len(sites)-references, references=references,
                items=[entry(*e) for e in entries[start:start+limit]])
