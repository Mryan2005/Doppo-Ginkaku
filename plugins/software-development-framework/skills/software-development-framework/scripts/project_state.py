"""Local, revision-checked documents for a project's preferences and development feedback."""

import argparse
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3

from review_io import digest


def project_parser(description, *, help=None):
    cli = argparse.ArgumentParser(description=description)
    cli.add_argument("--project", type=Path, required=True, help=help)
    return cli


def project_id(project):
    return digest(os.fsencode(project.resolve()))


def project_directory(project, area):
    key = project_id(project)
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    return home / "software-development-framework" / area / key


def state_path(project):
    if os.environ.get("SDF_ISOLATED_REVIEW") == "1":
        raise ValueError("isolated reviewers cannot access project preferences or experience")
    if not project.is_dir():
        raise ValueError("--project must name an existing project directory")
    return project_directory(project, "design") / "state.sqlite3"


def read_state(path, key):
    """A read on a new project must not create a directory or database."""
    if not path.exists():
        return 0, None
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        # A concurrent or interrupted first writer can leave an empty SQLite file.
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='documents'").fetchone():
            return 0, None
        return _read_document(db, key)


def _read_document(db, key):
    row = db.execute("SELECT revision, data FROM documents WHERE name = ?", (key,)).fetchone()
    return (row[0], json.loads(row[1])) if row else (0, None)


@contextmanager
def write_transaction(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        yield db


def update_state(path, key, update):
    """Read and update one document while holding a short transaction, never across a test run."""
    with write_transaction(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS documents (name TEXT PRIMARY KEY, revision INTEGER, data TEXT)")
        revision, previous = _read_document(db, key)
        data = json.dumps(update(revision, previous), ensure_ascii=False, allow_nan=False)
        db.execute("INSERT OR REPLACE INTO documents VALUES (?, ?, ?)", (key, revision + 1, data))
    return revision + 1


def replace_state(path, key, revision, value):
    """Reject stale writes, including two concurrent first writes."""
    def replace(current, previous):
        if current != revision:
            raise ValueError("stale revision: read the latest state before updating")
        return value

    return update_state(path, key, replace)
