"""Two isolated, tool-free reviews over an App-collected packet. No developer receipts."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from approvals import IncompleteEvidence
from approvals.gate import result, static_checks
from approvals.repository import blob, tree
from review_io import has_text_fields, nonempty, unique_keys
from review_safety import CHECKS as SAFEGUARDS
from review_session import run_structured

HERE = Path(__file__).resolve().parent
SCHEMA = {
    "type": "object", "required": ["checks"], "additionalProperties": False,
    "properties": {"checks": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["id", "passed", "detail"],
        "properties": {"id": {"type": "string"}, "passed": {"type": "boolean"}, "detail": {"type": "string"}}
    }}}
}


def collect_spec(root, change, number):
    base = tree(root, change["base"])
    path = f".github/framework/requests/{number}.json"
    if path not in base:
        raise IncompleteEvidence(f"缺少目标分支上的需求与设计 {path}")
    raw = json.loads(blob(root, base, path), object_pairs_hook=unique_keys)
    # Accept Framework's reviewed design packet directly, or a sealed copy of that packet.
    if "reviewed_packet" in raw:
        raw = json.loads(raw["reviewed_packet"], object_pairs_hook=unique_keys)
    items, design = raw["requirements"], raw["design"]
    if (not nonempty(design) or not isinstance(items, list) or not items
            or any(not has_text_fields(r, "id", "source", "text")
                   or r.get("status", "confirmed") not in ("confirmed", "deferred", "excluded") for r in items)
            or len({r["id"] for r in items}) != len(items) or any(r["id"] == "design" for r in items)):
        raise ValueError("目标需求清单重复、未确认或设计缺失")
    confirmed = [x for x in items if x.get("status", "confirmed") == "confirmed"]
    if not confirmed:
        raise ValueError("没有已确认需求")
    head = tree(root, change["head"])
    context = {p: blob(root, head, p).decode() for p in raw.get("context_files", [])}
    return dict(requirements=confirmed, design=design, coverage=raw.get("coverage", {}), context=context)


def one_role(role, packet, keys):
    thread, reply = run_structured({**packet, "required_ids": keys}, profile=HERE / (role+".toml"),
                                   response_schema=SCHEMA)
    rows = reply["checks"]
    if (not nonempty(thread) or not isinstance(rows, list) or len(rows) != len(keys)
            or any(not has_text_fields(r, "id", "detail") or type(r.get("passed")) is not bool for r in rows)
            or set(keys) != {r["id"] for r in rows}):
        raise ValueError("独立审查响应缺项、重复或格式错误")
    return thread, {r["id"]: result("passed" if r["passed"] else "failed", r["detail"]) for r in rows}


def requirement_result(ids, req):
    missed = [key for key in ids if req[key]["state"] != "passed"]
    return result("failed" if missed else "passed",
        f"{len(ids)-len(missed)}/{len(ids)} " + "、".join(missed) +
        (" " + req[missed[0]]["message"] if missed else "条需求已核对"))


def independent_reviews(packet):
    if len(json.dumps(packet, ensure_ascii=False).encode()) > 440000:
        raise ValueError("审查材料超出单次完整审查范围")
    ids = [item["id"] for item in packet["contract"]["requirements"]]
    with ThreadPoolExecutor(max_workers=2) as pool:
        needs = pool.submit(one_role, "requirements", packet, ids + ["design"])
        code = pool.submit(one_role, "source", packet, ["code_review", *SAFEGUARDS, "architecture", "reuse"])
        first, req = needs.result()
        second, src = code.result()
    if first == second:
        raise ValueError("需求与源码审查必须使用不同会话")
    src["design"] = req.pop("design")
    src["requirements"] = requirement_result(ids, req)
    return src, {"requirements": first, "source": second}


def inspect_reviews(change, spec, tests):
    packet = dict(change=change, contract=spec, actions=tests)
    if not nonempty(change.get("diff")):
        raise ValueError("缺少完整审查差异")
    checks = static_checks(change, packet=packet)
    if any(checks[key]["state"] != "passed" for key in SAFEGUARDS):
        return checks, {}
    if change["automated_only"]:
        checks.update({key: result("na", "仅文档、注释或治理性变更") for key in ("requirements", "design", "code_review")})
        return checks, {}
    reviewed, threads = independent_reviews(packet)
    for key, item in reviewed.items():
        if key not in checks or checks[key]["state"] == "passed":
            checks[key] = item
    return checks, threads
