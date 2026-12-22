"""Execute one isolated Codex review with a role-specific prompt."""

import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from review_io import digest, emit_verdict, has_text_fields, nonempty, read_source, reject_experience


AGENTS = Path(__file__).resolve().parents[1] / "agents"
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdict", "diagnostics"],
    "properties": {
        "verdict": {"type": "string", "enum": ["pass", "fail"]},
        "diagnostics": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["line", "message"],
                "properties": {"line": {"type": "integer"}, "message": {"type": "string"}},
            },
        },
    },
}


def reviewer_environment(home):
    env = {
        key: os.environ[key] for key in (
            "PATH", "LANG", "LC_ALL", "SYSTEMROOT", "OPENAI_API_KEY",
            "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR",
        ) if key in os.environ
    }
    # Use only authentication from the invoking installation, never its config or state.
    auth_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    auth = auth_home / "auth.json"
    if auth.is_file():
        with auth.open("rb") as source:
            fd = os.open(home / "auth.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as target:
                shutil.copyfileobj(source, target)
    elif not env.get("OPENAI_API_KEY"):
        raise ValueError("isolated review needs Codex file login or OPENAI_API_KEY")
    env["CODEX_HOME"] = str(home)
    env["SDF_ISOLATED_REVIEW"] = "1"
    return env


def reviewer_config(profile):
    """Apply the coordinator's effort to this temporary home only."""
    config = profile.read_bytes() + b"\n"
    effort = os.environ.get("SDF_REASONING_EFFORT")
    if effort is not None:
        if effort not in ("high", "xhigh"):
            raise ValueError("SDF_REASONING_EFFORT must be high or xhigh")
        config += f'model_reasoning_effort = "{effort}"\n'.encode()
    return config + (AGENTS / "isolation.toml").read_bytes()


def run_structured(candidate, *, profile, response_schema):
    reject_experience(candidate)
    executable = shutil.which("codex")
    if executable is None:
        raise ValueError("Codex CLI is unavailable")
    with TemporaryDirectory(prefix="framework-review-") as location:
        root = Path(location)
        home = root / "codex-home"
        workspace = root / "workspace"
        home.mkdir(mode=0o700)
        workspace.mkdir(mode=0o700)
        # Role instructions are a root key and must precede the isolation tables.
        (home / "config.toml").write_bytes(reviewer_config(profile))
        schema = root / "schema.json"
        schema.write_text(json.dumps(response_schema), encoding="utf-8")
        verdict = root / "verdict.json"
        review = subprocess.run(
            [
                executable, "exec", "--json", "--ephemeral", "--ignore-rules",
                "--skip-git-repo-check", "--sandbox", "read-only", "--strict-config",
                "--output-schema", str(schema), "--output-last-message", str(verdict), "-",
            ],
            cwd=workspace,
            env=reviewer_environment(home),
            input=json.dumps(candidate, ensure_ascii=False).encode("utf-8"),
            capture_output=True,
            check=False,
            timeout=180,
        )
        if review.returncode:
            raise ValueError(f"isolated Codex review failed (exit {review.returncode})")
        thread = review_thread(review.stdout)
        result = json.loads(verdict.read_text(encoding="utf-8"))
        return thread, result


def run_reviewer(candidate, *, profile):
    thread, result = run_structured(candidate, profile=profile, response_schema=SCHEMA)
    return {"verdict": validated_verdict(result), "review_thread": thread,
            "diagnostics": result["diagnostics"]}


def review_thread(output):
    """A receipt can only represent one tool-free review turn."""
    starts, turns = [], []
    for line in output.splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if not has_text_fields(event, "type"):
            raise ValueError("invalid reviewer event")
        kind = event["type"]
        if kind == "thread.started":
            starts.append(event.get("thread_id"))
        elif kind.startswith("turn."):
            turns.append(kind)
        elif kind.startswith("item."):
            item = event.get("item")
            if not isinstance(item, dict) or item.get("type") not in ("agent_message", "reasoning"):
                raise ValueError("reviewer used a tool or another excluded capability")
    if len(starts) != 1 or not nonempty(starts[0]) or turns != ["turn.started", "turn.completed"]:
        raise ValueError("expected exactly one independent review turn")
    return starts[0]


def validated_verdict(result):
    if not isinstance(result, dict) or set(result) != {"verdict", "diagnostics"}:
        raise ValueError("invalid reviewer result")
    verdict = result["verdict"]
    diagnostics = result["diagnostics"]
    if (verdict not in ("pass", "fail") or not isinstance(diagnostics, list)
            or (verdict == "pass") == bool(diagnostics)):
        raise ValueError("invalid reviewer verdict or diagnostics")
    for entry in diagnostics:
        if (not isinstance(entry, dict) or set(entry) != {"line", "message"}
                or type(entry["line"]) is not int or entry["line"] < 0
                or not nonempty(entry["message"])):
            raise ValueError("invalid reviewer diagnostic")
    return verdict


def run_design_review(file, receipt, review):
    """Bind both design reviewers to the exact input, including failed reviews."""
    try:
        raw = read_source(file)
        receipt["sha256"] = digest(raw)
        review(raw, receipt)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        receipt["diagnostics"] = [{"line": 0, "message": str(error)}]
    return emit_verdict(receipt)
