"""Check the hand-curated Android graph before embedding it in an offline map."""
import base64
import re

from pm_arch import validate_flow

LAYERS = ["界面与导航", "业务逻辑", "数据与存储", "基础设施"]
KINDS = {"local": "项目代码", "source": "项目资源", "stdlib": "标准库", "framework": "框架"}
IMAGE = re.compile(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})")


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


def _validate_image(key, image):
    match = IMAGE.fullmatch(image) if isinstance(image, str) else None
    if not match:
        raise ValueError(f"{key}: expected an embedded PNG, JPEG or WebP")
    base64.b64decode(match[2], validate=True)


def _labels(item, fields):
    return isinstance(item, dict) and all(isinstance(item.get(k), str) and item[k].strip() for k in fields)


def _validate_inbox(key, inbox):
    if not _labels(inbox, ("itemSource", "bindingSource")):
        raise ValueError(f"{key}: expected row layout and binding evidence")
    if "icon" in inbox:
        _validate_image(key, inbox["icon"])
    if "accent" in inbox and not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(inbox["accent"])):
        raise ValueError(f"{key}: expected #RRGGBB")
    locales = inbox.get("locales")
    if not isinstance(locales, dict) or not locales:
        raise ValueError(f"{key}: missing notification locales")
    for name, content in locales.items():
        if not isinstance(name, str) or not name.strip() or not _labels(content, ("empty", "count")):
            raise ValueError(f"{key}: expected notification labels")
        if "unreadLabel" in content and not _labels(content, ("unreadLabel",)):
            raise ValueError(f"{key}: invalid unread label")
        if content["count"].count("{count}") != 1 or ("clear" in content and not _labels(content, ("clear",))):
            raise ValueError(f"{key}: invalid count or clear label")
        rows = content.get("rows")
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"{key}: expected synthetic notification rows")
        if any(not _labels(row, ("title", "body")) or type(row.get("unread")) is not bool for row in rows):
            raise ValueError(f"{key}: invalid notification row")
        if not any(row["unread"] for row in rows):
            raise ValueError(f"{key}: include an unread example")


def _validate_screen(key, screen):
    if not _labels(screen, ("title", "source", "note")):
        raise ValueError(f"{key}: incomplete preview")
    if "inbox" in screen:
        if "images" in screen:
            raise ValueError(f"{key}: choose images or inbox")
        _validate_inbox(key, screen["inbox"])
        return
    if not isinstance(screen.get("images"), dict) or not screen["images"]:
        raise ValueError(f"{key}: incomplete preview")
    for image in screen["images"].values():
        _validate_image(key, image)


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
