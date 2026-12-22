"""Shared search categories and public fields for the CLI and the offline viewer."""
import unicodedata

GROUPS = {
    "interface": ("api", "handle"),
    "package": ("local", "framework", "library", "stdlib", "unknown"),
}
# Only include static contract data. Request editor values are never part of this index.
FIELDS = {
    "api": ["api.path", "api.method", "api.routeArgs", "api.fields", "api.query", "api.headers",
            "api.output", "api.statuses"],
    "handle": ["handle.mode", "handle.type", "handle.receiver", "handle.message", "handle.value",
               "handle.argument", "handle.result", "handle.parameters", "handle.factories.function",
               "handle.releases.function"],
    "table": ["columns"],
    "package": ["declarations.name", "declarations.spec", "declarations.version", "declarations.file"],
    "class": ["bases"],
    "function": ["signature"],
    "method": ["signature"],
    "attribute": ["type"],
}


def values(value, path):
    if isinstance(value, (list, tuple)):
        for entry in value:
            yield from values(entry, path)
    elif path and isinstance(value, dict):
        yield from values(value.get(path[0]), path[1:])
    elif isinstance(value, (str, int)):
        yield str(value)


def normalize(value):
    return unicodedata.normalize("NFKC", value).casefold().strip().removesuffix("()")


def search_text(obj, names):
    kind = "package" if obj["kind"] in GROUPS["package"] else obj["kind"]
    fields = [*names, obj["id"], obj.get("file"), obj.get("room"), obj.get("purpose"),
              obj.get("summary"), *obj.get("ai", {}).values(), *obj.get("files", [])]
    for key in FIELDS.get(kind, ()):
        fields.extend(values(obj.get("record", obj), key.split(".")))
    for site in obj.get("evidence", []):
        fields.extend(site.get(key) for key in ("file", "title", "role"))
    return normalize("\n".join(filter(None, fields)))


def match_rank(obj, term):
    """Return a smaller rank for exact IDs, names and handlers than for supporting evidence."""
    if term == normalize(obj["id"]):
        return 0
    handler = (obj.get("api") or obj.get("handle") or {}).get("handler", "")
    names = [normalize(obj["name"]), normalize(handler)]
    if obj["kind"] in ("attribute", "method"):
        names.append(normalize(obj["record"]["name"]))
    if term in names:
        return 1
    if any(term in name for name in names):
        return 2
    haystack = search_text(obj, names)
    if all(word in haystack for word in term.split()):
        return 3
    return None
