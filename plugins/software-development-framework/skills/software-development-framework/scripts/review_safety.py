"""Keep raw personal and authentication data out of review transport and evidence."""

import re

CHECKS = ("privacy", "security")
STATUSES = ("pass", "not_applicable", "fail", "unverified")
FINDING = {
    "type": "object", "additionalProperties": False, "required": ["status", "evidence"],
    "properties": {
        "status": {"type": "string", "enum": list(STATUSES)},
        "evidence": {"type": "string", "description": "定位到材料与判断依据。不适用写明原因，未核实写明缺口。不得复述敏感值。"},
    },
}
SAFEGUARDS = {
    "type": "object", "additionalProperties": False, "required": list(CHECKS),
    "properties": {name: FINDING for name in CHECKS},
}

# Only inspect the selected review packet. Never substitute bytes in a pinned diff.
_EMAIL = re.compile(r"(?i)[\w.+-]{1,64}@([a-z0-9.-]{1,190}\.[a-z]{2,24})\b")
_CONTACT = re.compile(r"""(?ix)(?:\b(?:phone|mobile|tel)|手机号|电话)["']?\s*[:=：]\s*["']?\+?\d[0-9 ()-]{6,20}\d""")
_VALUE = re.compile(
    r"""(?ix)(?:(?P<key>\b(?:api[_-]?key|password|passwd|(?:client[_-]?)?secret|secret[_-]?key|"""
    r"""(?:auth[_-]?|access[_-]?|refresh[_-]?)?token)|密码|密钥|访问令牌|刷新令牌)"""
    r"""(?P<quoted_key>["']?)[ \t]*[:=：][ \t]*(?![=>])|\bauthorization["']?\s*[:=]\s*["']?(?:bearer|basic)\s+|\bbearer\s+)"""
    r"""(?P<quote>["']?)(?P<value>[^\s"'<>$,;}\]]+)"""
)
_PRIVATE = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")


def _personal(text):
    for email in _EMAIL.finditer(text):
        domain = email[1].lower()
        if domain not in {"example.com", "example.net", "example.org"} and not domain.endswith((".test", ".invalid")):
            return True
    return bool(_CONTACT.search(text))


def _binding(token, value):
    """Avoid treating common type hints and references as literal credentials."""
    if not token["key"] or token["quote"]:
        return False
    return (value.rstrip("):") in ("str", "string", "String", "bytes", "int", "Optional[str")
            or (token["quoted_key"] and value.isidentifier())
            or "(" in value or value.startswith(("os.environ", "process.env.", "self.", "request.")))


def _confidential(text):
    if _PRIVATE.search(text):
        return True
    for token in _VALUE.finditer(text):
        value = token["value"]
        if not value.strip("*") or value.lower() in {"redacted", "[redacted", "none", "null"}:
            continue
        if not _binding(token, value):
            return True
    return False


def _strings(packet):
    if isinstance(packet, dict):
        for key, value in packet.items():
            yield str(key)
            if type(value) in (str, int):
                yield f'{key}="{value}"'
            else:
                yield from _strings(value)
    elif isinstance(packet, (list, tuple)):
        for item in packet:
            yield from _strings(item)
    elif isinstance(packet, str):
        yield packet


def material_flags(packet):
    """High-confidence transport guard only. Semantic checks are still required."""
    flags = set()
    for text in _strings(packet):
        if _personal(text):
            flags.add("privacy")
        if _confidential(text):
            flags.add("security")
        if len(flags) == len(CHECKS):
            break
    return flags


def require_safe_material(packet):
    flags = material_flags(packet)
    if flags:
        raise ValueError("review material withheld (" + ", ".join(sorted(flags)) + "): remove private values and review again")


def validate_safeguards(report):
    checks = report.get("safeguards")
    if not isinstance(checks, dict) or set(checks) != set(CHECKS):
        raise ValueError("missing privacy or security review")
    require_safe_material(checks)
    for name, item in checks.items():
        if (not isinstance(item, dict) or set(item) != {"status", "evidence"}
                or item["status"] not in STATUSES or not isinstance(item["evidence"], str)
                or not item["evidence"].strip()):
            raise ValueError(f"{name}: expected a review status and sanitized evidence")
        if report.get("verdict") == "pass" and item["status"] in ("fail", "unverified"):
            raise ValueError(f"{name}: unresolved review cannot pass")
