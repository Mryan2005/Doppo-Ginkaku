"""Shared schema for optional community cases and the offline /train reader."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import unicodedata


ROOT = Path(__file__).resolve().parents[1]
STAGES = ("wish", "design", "dev")
ROUNDS = ("prompt", "variant", "exception")
REQUIRED = {"stage", "title", "tags", "prompt"}
# Catch common accidental disclosures. A human still checks the full preview.
PRIVATE = re.compile(
    r"@|://|www\.|(?:/home/|/Users/|[a-z]:[\\/]|~/|\\\\)|"
    r"(?:token|password|secret|api[_ -]?key|密码|密钥|令牌)\s*[:=]|"
    r"Bearer\s+\S+|-----BEGIN |(?:github_pat_|gh[pousr]_|sk-)[a-z0-9_-]{8,}|"
    r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)|(?:\d[ -]?){11}", re.I)


def check_access():
    if any(k.endswith("_ISOLATED_REVIEW") and v == "1" for k, v in os.environ.items()):
        raise ValueError("isolated reviewers cannot access training")


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate case field")
    return obj


def text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or not value.isprintable():
        raise ValueError(f"expected non-empty single-line text up to {limit} characters")
    if PRIVATE.search(unicodedata.normalize("NFKC", value)):
        raise ValueError("possible private data, supply a sanitized case")
    return value.strip()


def normalized(value):
    return "".join(unicodedata.normalize("NFKC", value).casefold().split()).rstrip("。.!?！？，,")


def parse_case(row, seen):
    if not isinstance(row, dict) or not REQUIRED <= row.keys() <= REQUIRED | set(ROUNDS):
        raise ValueError("expected stage, title, tags, prompt and optional variant or exception")
    stage, tags = row["stage"], row["tags"]
    if stage not in STAGES or not isinstance(tags, list) or not 1 <= len(tags) <= 2:
        raise ValueError("expected wish/design/dev and one or two tags")
    tags = [text(tag, 32) for tag in tags]
    if len(set(tags)) != len(tags) or "*" in tags:
        raise ValueError("use distinct, specific tags")
    case = {"title": text(row["title"], 60), "tags": tags}
    for field in ROUNDS:
        if field in row:
            case[field] = text(row[field], 800)
            key = normalized(case[field])
            if not key or key in seen:
                raise ValueError("empty or duplicate case prompt")
            seen.add(key)
    return stage, case


def parse_batch(raw, known):
    if len(raw) > 131072:
        raise ValueError("case batch too large")
    rows = json.loads(raw, object_pairs_hook=unique_fields)
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 10:
        raise ValueError("supply 1 to 10 new cases")
    seen = {normalized(row[k]) for row in known.values() for k in ROUNDS if k in row}
    additions = {}
    for row in rows:
        stage, case = parse_case(row, seen)
        fingerprint = json.dumps(case, sort_keys=True).encode()
        case_id = stage + "-" + sha256(fingerprint).hexdigest()[:12]
        if case_id in known or case_id in additions:
            raise ValueError("duplicate case ID")
        additions[case_id] = case
    return additions


def load_cases():
    check_access()
    cases = json.loads((ROOT / "assets/cases.json").read_text(encoding="utf-8"))
    for path in sorted((ROOT / "assets/community").glob("*.json")):
        if path.is_symlink() or not path.is_file():
            raise ValueError("expected a regular case file")
        cases.update(parse_batch(path.read_bytes(), cases))
    return cases


def draft_directory():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    if not home.is_absolute():
        raise ValueError("CODEX_HOME must be absolute")
    return home / "software-development-framework" / "case-drafts"


def read_draft(identifier):
    check_access()
    if not re.fullmatch(r"(wish|design|dev)-[0-9a-f]{12}", identifier):
        raise ValueError("expected a local draft ID from /train create")
    path = draft_directory() / (identifier + ".json")
    if path.is_symlink() or not path.is_file():
        raise ValueError("draft does not exist")
    rows = parse_batch(path.read_bytes(), {})
    if list(rows) != [identifier]:
        raise ValueError("draft content changed, create a new draft")
    return rows[identifier]


def export_case(identifier, case):
    return {"stage": identifier.split("-")[0], **case}


def create_draft(raw, save):
    rows = parse_batch(raw, load_cases())
    if len(rows) != 1:
        raise ValueError("create one draft at a time")
    identifier, case = next(iter(rows.items()))
    data = export_case(identifier, case)
    if save:
        directory = draft_directory()
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = directory / (identifier + ".json")
        try:
            with open(path, "x", encoding="utf-8",
                      opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
                json.dump(data, out, ensure_ascii=False, indent=2)
        except FileExistsError:
            if read_draft(identifier) != case:
                raise ValueError("draft ID already exists")
    return {"id": identifier, "saved": save, "case": data}


def _case_score(tags, case):
    """Prefer specific shared concepts. Never search free-form prompt bodies."""
    concepts = {normalized(tag) for tag in case["tags"]}
    title = normalized(case["title"])
    hits = {key for key in concepts if len(key) >= 2 and any(key in tag for tag in tags)}
    clues = {tag for tag in tags if len(tag) >= 2 and tag in title}
    # A generic operation alone cannot distinguish text merging from PR merging.
    if not ((hits | clues) - {"合并", "自动合并", "修改", "更新", "任务", "设计", "开发"}):
        return 0
    return 2 * len(hits) + len(clues)


def related_cases(stage, tags):
    """Read only the shipped deck, never local drafts, notes or project history."""
    keys = {normalized(tag) for tag in tags}
    # Preserve the original term while allowing operation-prefixed nouns in titles.
    keys.update(re.sub(r"^(?:新增|增加|插入|删除|移除|修改|添加)", "", tag).removesuffix("符")
                for tag in tuple(keys))
    best = {}
    for identifier, case in load_cases().items():
        score = _case_score(keys, case)
        if not score:
            continue
        origin = identifier.split("-")[0]
        priority = (score, origin == stage)
        topic = (case["title"], tuple(sorted(case["tags"])))
        if topic not in best or priority > best[topic][0]:
            best[topic] = (priority, {"case_id": identifier, "source_stage": origin,
                                      "title": case["title"], "prompt": case["prompt"]})
    ranked = sorted(best.values(), key=lambda pair: pair[0], reverse=True)
    return [item for _, item in ranked[:2]]
