"""Project-local, source-checked development conclusions. Never execute project code."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

from dev_snapshot import snapshot_paths
from experience_records import label, labels
from project_state import state_path, write_transaction
from review_io import unique_keys


ID_PATTERN = re.compile(r"[\w][\w.-]{0,79}")


def database(project):
    return state_path(project).with_name("knowledge.sqlite3")


def validate(project, data):
    fields = {"id", "summary", "details", "source", "evidence", "tags", "files"}
    if not isinstance(data, dict) or data.keys() != fields:
        raise ValueError("expected id, summary, details, source, evidence, tags and files")
    key = label(data["id"], "id", fold=True)
    if not ID_PATTERN.fullmatch(key):
        raise ValueError("use a stable identifier without spaces")
    tags = labels(data["tags"], "tags")
    files = data["files"]
    if not isinstance(files, list) or not 1 <= len(files) <= 6:
        raise ValueError("anchor the conclusion to 1..6 relevant project files")
    pins = snapshot_paths(project, [label(name, "file", 300) for name in files])
    if None in pins.values():
        raise ValueError("missing project file")
    return dict(knowledge_id=key, tags=tags, pins=pins, summary=label(data["summary"], "summary", 100),
                details=label(data["details"], "details", 500), source=label(data["source"], "source", 160),
                evidence=label(data["evidence"], "evidence", 240))


def schema(db):
    db.execute("CREATE TABLE IF NOT EXISTS entries (id TEXT PRIMARY KEY, revision INTEGER, "
               "summary TEXT, pins TEXT, payload TEXT, active INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS terms (term TEXT, id TEXT, PRIMARY KEY(term,id)) WITHOUT ROWID")
    db.execute("CREATE INDEX IF NOT EXISTS by_entry ON terms(id)")


def entry(db, key):
    return db.execute("SELECT revision,payload,active FROM entries WHERE id=?", (key,)).fetchone()


def reindex(db, key, terms=()):
    db.execute("DELETE FROM terms WHERE id=?", (key,))
    db.executemany("INSERT INTO terms VALUES (?,?)", ((term, key) for term in terms))


def record(project, data, expected):
    item = validate(project, data)
    key = item["knowledge_id"]
    payload = json.dumps(item, ensure_ascii=False, sort_keys=True)
    with write_transaction(database(project)) as db:
        schema(db)
        old = entry(db, key)
        if old and old[1:] == (payload, 1):
            return dict(knowledge_id=key, revision=old[0])
        if expected != (old[0] if old else 0):
            raise ValueError("stale revision: show this knowledge ID before updating")
        db.execute("INSERT OR REPLACE INTO entries VALUES (?,?,?,?,?,1)",
                   (key, expected + 1, item["summary"], json.dumps(item["pins"]), payload))
        reindex(db, key, {key, *item["tags"], *(name.casefold() for name in item["pins"])})
    return dict(knowledge_id=key, revision=expected + 1)


def initialized(db):
    # A first writer may have rolled back before committing the schema.
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='terms'").fetchone()


def invalidate(project, key, expected):
    key = key.casefold()
    path = database(project)
    if not path.exists():
        raise ValueError("unknown knowledge ID")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        if not initialized(db):
            raise ValueError("unknown knowledge ID")
        changed = db.execute("UPDATE entries SET active=0,revision=revision+1 "
                             "WHERE id=? AND active=1 AND revision=?", (key, expected))
        if not changed.rowcount:
            raise ValueError("unknown, inactive or stale revision")
        reindex(db, key)
    return dict(knowledge_id=key, revision=expected + 1, status="inactive")


def decode_pins(raw):
    if not isinstance(raw, str):
        raise sqlite3.DatabaseError("missing knowledge fingerprints")
    try:
        pins = json.loads(raw, object_pairs_hook=unique_keys)
    except (ValueError, RecursionError) as error:
        raise sqlite3.DatabaseError("invalid knowledge fingerprints") from error
    if not isinstance(pins, dict) or not 1 <= len(pins) <= 6:
        raise sqlite3.DatabaseError("invalid knowledge fingerprint count")
    return pins


def current(project, pins, cache):
    if not isinstance(pins, dict) or not 1 <= len(pins) <= 6:
        return False
    for name, expected in pins.items():
        if name not in cache:
            try:
                cache[name] = snapshot_paths(project, [name])[name]
            except (ValueError, OSError, RuntimeError):
                cache[name] = None
        if not cache[name] or cache[name] != expected:
            return False
    return True


def show(project, key):
    path = database(project)
    if not path.exists():
        raise ValueError("unknown knowledge ID")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        row = entry(db, key.casefold()) if initialized(db) else None
    if not row:
        raise ValueError("unknown knowledge ID")
    revision, payload, active = row
    item = json.loads(payload)
    status = "inactive"
    if active:
        status = "current" if current(project, item["pins"], {}) else "stale"
    return dict(**item, revision=revision, status=status)


def add_seen_argument(parser):
    parser.add_argument("--seen", action="append", default=[], metavar="ID@REV",
                        help="skip this exact conclusion revision already read in this context (repeatable)")


def seen_versions(values):
    versions = set()
    for value in values:
        key, sep, revision = value.rpartition("@")
        if not sep or not ID_PATTERN.fullmatch(key.casefold()) or not re.fullmatch(r"[1-9][0-9]{0,17}", revision):
            raise ValueError("expected --seen ID@REV, for example merge.align@1")
        versions.add((key.casefold(), int(revision)))
    return versions


def candidate_query(terms, known):
    keys = sorted({label(term, "term", 300, fold=True) for term in terms})
    if not 1 <= len(keys) <= 20:
        raise ValueError("expected 1..20 search terms")
    slots = ",".join("?" for _ in keys)
    exclude = ""
    if known:
        pairs = ",".join("(?,?)" for _ in known)
        exclude = f"AND (e.id,e.revision) NOT IN (VALUES {pairs})"
        keys.extend(value for pair in known for value in pair)
    sql = f"""SELECT e.id,e.revision,e.summary,e.pins
              FROM terms t JOIN entries e ON e.id=t.id
              WHERE t.term IN ({slots}) AND e.active=1 {exclude}
              GROUP BY e.id ORDER BY max(e.id=t.term) DESC,count(*) DESC,e.rowid DESC"""
    return sql, keys


def search(project, terms, *, seen=()):
    """Only read matching summaries and fingerprints, never full evidence on lookup."""
    known = seen_versions(seen)
    path = database(project)
    if not path.exists():
        return []
    sql, keys = candidate_query(terms, known)
    results, cache = [], {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not initialized(db):
            return []
        # Stream until two current entries survive. Stale entries never consume a slot.
        for key, revision, summary, pins in db.execute(sql, keys):
            if current(project, decode_pins(pins), cache):
                results.append(dict(knowledge_id=key, revision=revision, summary=summary))
                if len(results) == 2:
                    break
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("record").add_argument("revision", type=int, nargs="?", default=0)
    lookup = actions.add_parser("search")
    lookup.add_argument("terms", nargs="+")
    add_seen_argument(lookup)
    actions.add_parser("show").add_argument("id")
    stop = actions.add_parser("invalidate")
    stop.add_argument("id")
    stop.add_argument("revision", type=int)
    args = parser.parse_args()
    try:
        if args.action == "record":
            data = json.load(sys.stdin, object_pairs_hook=unique_keys)
            result = record(args.project, data, args.revision)
        elif args.action == "invalidate":
            result = invalidate(args.project, args.id, args.revision)
        elif args.action == "show":
            result = show(args.project, args.id)
        else:
            result = search(args.project, args.terms, seen=args.seen)
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
