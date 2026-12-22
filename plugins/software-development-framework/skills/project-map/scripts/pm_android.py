"""Check the hand-curated Android graph before embedding it in an offline map."""
import base64
import re

from pm_arch import chart_steps

LAYERS = ["界面与导航", "业务逻辑", "数据与存储", "基础设施"]
KINDS = {"local": "项目代码", "source": "项目资源", "stdlib": "标准库", "framework": "框架"}
IMAGE = re.compile(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})")


def validate_flow(key, steps, lines, nodes):
    # Reuse the existing branch and reachability checks on normalized steps.
    if any("next" not in step or not isinstance(step.get("file"), str) for step in steps):
        raise ValueError(f"{key}: each step needs source and explicit transitions")
    raw_steps = []
    for step in steps:
        if not step["file"] or type(step.get("line")) is not int or not step.get("title"):
            raise ValueError(f"{key}: each step needs a title and source location")
        if any(target not in nodes for target in step.get("links", [])):
            raise ValueError(f"{key}: unresolved flow reference")
        raw = dict(step, text=step.get("role"))
        # chart_steps normalizes an omitted outcome to None, including intermediate steps.
        if raw.get("outcome") is None:
            raw.pop("outcome", None)
        raw_steps.append(raw)
    chart_steps(raw_steps, lines)


def _validate_layer(key, node, data, nodes):
    kind, layers = node["kind"], node["layers"]
    if layers not in ([0], [1], [2], [3]):
        raise ValueError(f"{key}: expected one primary layer")
    if (layers == [1]) != (kind == "flow"):
        raise ValueError(f"{key}: L3 is reserved for flows")
    if kind == "flow":
        validate_flow(key, node.get("evidence", []), data["architecture"].get("lines", {}), nodes)
    if layers == [2]:
        code = kind == "source" and any(f.endswith((".java", ".kt")) for f in node["files"])
        if kind not in ("source", "table") or code or node.get("classes"):
            raise ValueError(f"{key}: L2 is for data, not implementation classes")
    if layers != [2] and (kind == "table" or node.get("resourceType") in ("locale", "json")):
        raise ValueError(f"{key}: tables, locale resources and JSON data belong in L2")


def _validate_screen(key, screen):
    if not all(screen.get(field) for field in ("title", "source", "note", "images")):
        raise ValueError(f"{key}: incomplete preview")
    for image in screen["images"].values():
        match = IMAGE.fullmatch(image)
        if not match:
            raise ValueError(f"{key}: expected an embedded PNG, JPEG or WebP")
        base64.b64decode(match[2], validate=True)


def _validate_previews(nodes, maps, screens, missing):
    ui = {key for key, n in nodes.items() if n["layers"] == [0]}
    if ui != (set(maps) | set(missing)) or maps.keys() & missing.keys():
        raise ValueError("Every L4 object needs either a preview or a reason it is unavailable")
    for key, reason in missing.items():
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{key}: missing preview reason")
    used = set()
    for key, choices in maps.items():
        if not isinstance(choices, list) or not choices or any(k not in screens for k in choices):
            raise ValueError(f"{key}: unresolved preview")
        used.update(choices)
    if used != set(screens):
        raise ValueError("Remove unused Android previews")
    for key, screen in screens.items():
        _validate_screen(key, screen)


def validate(data):
    android = data["android"]
    maps, screens = android["maps"], android["screens"]
    missing = android.get("missing", {})
    nodes = {n["id"]: n for n in data["nodes"]}
    if data["layers"] != LAYERS or len(nodes) != len(data["nodes"]):
        raise ValueError("Android maps need four standard layers and unique node IDs")
    for key, node in nodes.items():
        _validate_layer(key, node, data, nodes)
    for edge in data["edges"]:
        if edge["source"] not in nodes or edge["target"] not in nodes:
            raise ValueError("Unresolved Android map edge")
    _validate_previews(nodes, maps, screens, missing)
