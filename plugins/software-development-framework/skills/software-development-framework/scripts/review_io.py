"""Byte-exact review inputs and the shared JSON verdict protocol."""

from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import sys


def run_cli(main, *, stderr=False):
    sys.stdout.reconfigure(encoding="utf-8")
    if stderr:
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())


def json_command(*errors):
    """Emit exactly one JSON result or a diagnostic on stderr with exit code 1."""
    def decorate(command):
        @wraps(command)
        def main():
            try:
                print(json.dumps(command(), ensure_ascii=False))
            except (OSError, ValueError, *errors) as error:
                print(str(error), file=sys.stderr)
                return 1
            return 0
        return main
    return decorate


def local_path(path):
    """Reject links, including directory links, before reading any project or task data."""
    path = path.absolute()
    for part in (*reversed(path.parents), path):
        if part.is_symlink():
            raise ValueError(f"local paths must not follow links: {part}")
    if path.is_file() and path.stat().st_nlink != 1:
        raise ValueError(f"local paths must not use linked files: {path}")
    return Path(os.path.abspath(path))


def read_json(path: Path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_keys)


def read_source(file):
    return sys.stdin.buffer.read() if file == "-" else Path(file).read_bytes()


def digest(content):
    return hashlib.sha256(content).hexdigest()


def fingerprint(value):
    """Hash a JSON value independent of input key order."""
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def distinct_sessions(*names):
    return all(nonempty(name) and name == name.strip() for name in names) and len(set(names)) == len(names)


def has_text_fields(record, *fields):
    return isinstance(record, dict) and all(nonempty(record.get(key)) for key in fields)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key in JSON input")
        result[key] = value
    return result


def evidence_documents(text):
    """Look for structured exports pasted directly or in Markdown code blocks."""
    parts = text.split("```")
    candidates = [text, *(part.partition("\n")[2] for part in parts[1::2])]
    for raw in candidates:
        if raw.lstrip().startswith(("{", "[")):
            try:
                yield json.loads(raw)
            except json.JSONDecodeError:
                continue


def reject_experience(packet):
    """Reject structured feedback and recall/rank exports before handing off work.

    Source and requirement text stay byte-exact, including software about experience.
    """
    pending = [(packet, False)]
    while pending:
        item, evidence = pending.pop()
        if isinstance(item, list):
            pending.extend((v, evidence) for v in item)
        elif isinstance(item, dict):
            keys = item.keys()
            if ({"id", "tags", "choice", "outcome", "evidence"} <= keys
                    or {"id", "source", "applies_to", "outcome", "evidence"} <= keys
                    or {"choice", "samples", "advantage", "examples"} <= keys
                    or {"knowledge_id", "summary"} <= keys
                    or {"case_id", "source_stage", "prompt"} <= keys
                    or {"training_ids", "topic", "action"} <= keys
                    or {"training_hints", "matched_topics"} <= keys
                    or {"matches", "baseline", "results"} <= keys
                    or {"revisions", "observations"} <= keys
                    or (item is packet and keys & {"experience", "jitrl"})
                    or ((item is packet or evidence) and keys & {
                        "framework_experience", "experience_history", "design_experience"})):
                raise ValueError("exclude project experience from review and handoff packets")
            pending.extend((v, evidence or k == "evidence") for k, v in item.items())
        elif evidence and isinstance(item, str):
            pending.extend((doc, True) for doc in evidence_documents(item))


def emit_verdict(receipt):
    from review_safety import material_flags

    if material_flags(receipt):
        receipt = dict(verdict="blocked", diagnostics=[{"line": 0, "message": "private review output withheld"}])
    print(json.dumps(receipt, ensure_ascii=False))
    return {"pass": 0, "coverage-only": 0, "fail": 1, "blocked": 2}[receipt["verdict"]]
