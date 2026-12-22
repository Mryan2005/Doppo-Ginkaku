"""Framework Approvals GitHub App. Serve application via WSGI, run a separate single worker."""
from contextlib import closing
import fcntl
from hashlib import sha256
import hmac
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
import uuid

import jwt

SCRIPTS = Path(__file__).resolve().parents[2] / "plugins/software-development-framework/skills/software-development-framework/scripts"
sys.path.insert(0, str(SCRIPTS))

from approvals import GATE
from approvals.github import GitHub, repository, request
from coordinator import process


def client(repo, installation):
    now = int(time.time())
    token = jwt.encode({"iat": now-60, "exp": now+480, "iss": os.environ["FRAMEWORK_APP_ID"]},
                       Path(os.environ["FRAMEWORK_KEY_FILE"]).read_bytes(), algorithm="RS256")
    access = request(token, f"app/installations/{int(installation)}/access_tokens", "POST",
                     {"repositories": [repo.split("/")[1]], "permissions": {
                         "checks": "write", "pull_requests": "read", "contents": "read", "actions": "write"}})
    return GitHub(repo, access["token"])


def allowed():
    rules = json.loads(os.environ["FRAMEWORK_TARGETS"])
    if not isinstance(rules, dict) or not all(
        isinstance(v, list) and v and all(isinstance(x, str) and x for x in v) for v in rules.values()
    ):
        raise ValueError("FRAMEWORK_TARGETS must map owner/repo to allowed base branches")
    return {repository(k).lower(): v for k, v in rules.items()}


def open_db():
    path = Path(os.environ["FRAMEWORK_DATABASE"])
    db = sqlite3.connect(path, timeout=4, isolation_level=None)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            delivery TEXT PRIMARY KEY, fingerprint TEXT UNIQUE, data TEXT NOT NULL, due REAL NOT NULL,
            attempts INTEGER DEFAULT 0, done INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS gates (
            repo TEXT, number INTEGER, installation INTEGER, data TEXT NOT NULL, due REAL,
            PRIMARY KEY (repo, number));
        CREATE TABLE IF NOT EXISTS confirmations (
            delivery TEXT PRIMARY KEY, repo TEXT, number INTEGER, proof TEXT NOT NULL);
    """)
    return db


def check_request(data, action):
    check = data["check_run"]
    if (check["app"]["id"] != int(os.environ["FRAMEWORK_APP_ID"]) or check["name"] != GATE
            or action not in ("requested_action", "rerequested")):
        return
    match = re.fullmatch(r"fa:1:([1-9]\d*):[0-9a-f]{40}:([0-9a-f]{40}):[0-9a-f]{64}", check["external_id"])
    if not match or match[2] != check["head_sha"]:
        return
    if action == "requested_action" and data["requested_action"]["identifier"] != "confirm-version":
        return
    return dict(kind="confirm" if action == "requested_action" else "rerun",
                number=int(match[1]), sha=match[2], binding=match[0], check_id=check["id"])


def review_request(kind, data, action):
    if kind == "issue_comment":
        match = re.fullmatch(r"/framework review ([0-9a-f]{40})", data["comment"]["body"].strip())
        if action != "created" or "pull_request" not in data["issue"] or not match:
            return
        return dict(kind="comment", number=data["issue"]["number"], sha=match[1])
    if kind == "check_run":
        return check_request(data, action)
    if kind == "pull_request" and action not in {
        "opened", "reopened", "synchronize", "edited", "ready_for_review", "converted_to_draft", "closed"
    }:
        return
    result = dict(number=data["pull_request"]["number"])
    if action == "reopened":
        result["kind"] = "reopen"
    return result


def job(kind, data, delivery):
    if kind not in {"pull_request", "pull_request_review", "check_run", "issue_comment", "push"}:
        return
    repo = repository(data["repository"]["full_name"]).lower()
    if repo not in allowed():
        return
    action = data.get("action")
    record = dict(repo=repo, installation=int(data["installation"]["id"]), delivery=delivery, kind="refresh")
    if kind == "push":
        ref = data["ref"].removeprefix("refs/heads/")
        if not data["ref"].startswith("refs/heads/") or ref not in allowed()[repo]:
            return
        return dict(record, kind="push", branch=ref)
    request = review_request(kind, data, action)
    if not request:
        return
    record.update(request)
    if record["kind"] in ("comment", "confirm"):
        record["sender"] = {key: data["sender"][key] for key in ("id", "login", "type")}
    return record


def webhook(environ):
    if environ.get("REQUEST_METHOD") != "POST" or environ.get("PATH_INFO") != "/webhook":
        return "404 Not Found"
    length = int(environ.get("CONTENT_LENGTH") or 0)
    if not 0 < length <= 25 * 1024 * 1024:
        return "413 Payload Too Large"
    raw = environ["wsgi.input"].read(length)
    secret = os.environ["FRAMEWORK_WEBHOOK_SECRET"].encode()
    signature = "sha256=" + hmac.new(secret, raw, sha256).hexdigest()
    if not secret or not hmac.compare_digest(signature, environ.get("HTTP_X_HUB_SIGNATURE_256", "")):
        return "401 Unauthorized"
    delivery = str(uuid.UUID(environ["HTTP_X_GITHUB_DELIVERY"]))
    record = job(environ["HTTP_X_GITHUB_EVENT"], json.loads(raw), delivery)
    if record:
        with closing(open_db()) as db:
            db.execute("INSERT OR IGNORE INTO jobs(delivery,fingerprint,data,due) VALUES (?,?,?,?)",
                       (delivery, sha256(raw).hexdigest(), json.dumps(record), time.time()))
    return "202 Accepted"


def application(environ, start_response):
    try:
        status = webhook(environ)
    except (KeyError, ValueError, TypeError, AttributeError):
        status = "400 Bad Request"
    start_response(status, [("Content-Type", "text/plain")])
    return [status.encode()]


def handle(db, event):
    repo, install = event["repo"], event["installation"]
    targets = allowed().get(repo)
    if not targets:
        return
    api = client(repo, install)
    if event["kind"] == "push":
        for pr in api.pages("pulls", base=event["branch"], state="open"):
            message = dict(event, kind="refresh", number=pr["number"])
            db.execute("INSERT OR IGNORE INTO jobs(delivery,data,due) VALUES(?,?,?)",
                       (event["delivery"]+"-"+str(pr["number"]), json.dumps(message), time.time()))
        return
    number = int(event["number"])
    row = db.execute("SELECT data FROM gates WHERE repo=? AND number=?", (repo, number)).fetchone()
    state = json.loads(row[0]) if row else {}

    def save(value):
        if not value:
            db.execute("DELETE FROM gates WHERE repo=? AND number=?", (repo, number))
            return
        if value.get("confirmation"):
            proof = value["confirmation"]
            db.execute("INSERT OR IGNORE INTO confirmations VALUES (?,?,?,?)",
                       (proof["delivery"], repo, number, json.dumps(proof)))
        db.execute("INSERT OR REPLACE INTO gates VALUES(?,?,?,?,?)",
                   (repo, number, install, json.dumps(value), value.get("due")))

    process(api, number, event, state, targets, save)


def tick(db):
    now = time.time()
    row = db.execute("SELECT delivery,data,attempts FROM jobs WHERE done=0 AND due<=? ORDER BY due LIMIT 1",
                     (now,)).fetchone()
    if row:
        delivery, data, attempts = row
        event = json.loads(data)
    else:
        gate = db.execute("SELECT repo,number,installation FROM gates WHERE due<=? ORDER BY due LIMIT 1",
                          (now,)).fetchone()
        if not gate:
            return False
        event = dict(kind="poll", repo=gate[0], number=gate[1], installation=gate[2])
    try:
        handle(db, event)
    except Exception as exc:
        logging.error("Framework Approvals %s PR %s: %s", event.get("repo"), event.get("number"), type(exc).__name__)
        if row:
            db.execute("UPDATE jobs SET due=?,attempts=attempts+1,done=? WHERE delivery=?",
                       (now + min(300, 10 * 2 ** attempts), int(attempts >= 6), delivery))
        else:
            db.execute("UPDATE gates SET due=? WHERE repo=? AND number=? AND due IS NOT NULL",
                       (now+60, event["repo"], event["number"]))
    else:
        if row:
            db.execute("UPDATE jobs SET done=1 WHERE delivery=?", (delivery,))
    return True


if __name__ == "__main__":
    os.umask(0o077)
    allowed()
    with open(os.environ["FRAMEWORK_DATABASE"] + ".worker", "a") as lock, closing(open_db()) as store:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            if not tick(store):
                time.sleep(1)
