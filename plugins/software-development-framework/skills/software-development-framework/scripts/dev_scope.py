"""Check edits against a private, pre-edit baseline outside the project."""

from base64 import b64decode, b64encode
from difflib import unified_diff
import hashlib
import json
import os
from pathlib import Path
import stat

from dev_snapshot import check_snapshot, git_output, git_revision, project_relative_file, tracked_change
from project_state import project_id, project_parser
from review_io import digest, fingerprint, json_command, local_path, nonempty, run_cli, unique_keys


def _file(project, name):
    relative = project_relative_file(name)
    if (name.endswith(("/", "/.")) or any(c in name for c in "\\:*?")
            or any(part.rstrip(" .").lower() == ".git" for part in relative.parts)):
        raise ValueError(f"expected an exact project file outside .git: {name}")
    path = local_path(project / relative)
    if (path.resolve() != path or (path.exists() and not path.is_file())
            or any(p.exists() and not p.is_dir() for p in path.parents)):
        raise ValueError(f"expected a regular project file: {name}")
    return relative.as_posix()


def _design(path):
    if path is None:
        return None, None
    source = local_path(Path(path))
    if source.suffix.lower() not in (".md", ".markdown") or not source.is_file():
        raise ValueError(f"expected a Markdown design file: {path}")
    raw = source.read_bytes()
    if not raw.strip():
        raise ValueError(f"empty design: {path}")
    return digest(raw), raw


def _state(path, status, capture):
    """Include the index entry and actual bytes, even for an already dirty file."""
    local_path(path.parent)
    try:
        mode = path.lstat().st_mode
    except (FileNotFoundError, NotADirectoryError):
        return fingerprint([status, None]), None
    content = hashlib.sha256()
    original = None
    if capture:
        if not stat.S_ISREG(mode):
            raise ValueError(f"expected a regular project file: {path}")
        data = local_path(path).read_bytes()
        content.update(data)
        original = [mode, b64encode(data).decode("ascii")]
    elif stat.S_ISLNK(mode):
        content.update(os.fsencode(os.readlink(path)))
    elif stat.S_ISDIR(mode) and local_path(path / ".git").exists():
        # The parent's gitlink status can stay dirty while files inside the module change.
        nested = _snapshot(local_path(path), [], nested=True)
        content.update(fingerprint(nested).encode("ascii"))
    elif stat.S_ISREG(mode):
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                content.update(block)
    return fingerprint([status, mode, content.hexdigest()]), original


def _git_status(project, root, files):
    """One read covers both sides of moves, staging, deletions and non-ignored untracked files."""
    raw = git_output(root, ["--no-optional-locks", "status", "--porcelain=v2", "-z", "--branch",
                            "--no-ahead-behind", "--no-renames", "--untracked-files=all",
                            "--ignore-submodules=none"])
    revision, staged, unstaged = [], {}, set()
    for entry in filter(None, raw.split(b"\0")):
        if entry.startswith(b"# "):
            if entry.startswith((b"# branch.oid ", b"# branch.head ")):
                revision.append(digest(entry))
            continue
        fields = {b"1": 8, b"u": 10, b"?": 1}.get(entry[:1])
        if not fields:
            raise ValueError(f"unexpected Git status in {project}")
        *header, name = entry.split(b" ", fields)
        # Only Git's repository inventory may name siblings. Writable paths never accept '..'.
        entry_path = root / project_relative_file(os.fsdecode(name))
        key = Path(os.path.relpath(entry_path, project)).as_posix()
        # A staged deletion and an untracked replacement can share one path.
        files[key] = files.get(key, "") + b" ".join(header).decode("ascii") + "\n"
        if header[0] == b"u":
            staged[key] = digest(b" ".join(header))
        elif header[0] == b"1" and header[1][:1] != b".":
            staged[key] = digest(header[4] + header[7])  # index mode and object id
        if header[0] != b"1" or header[1][1:] != b".":
            unstaged.add(key)
    return revision, staged, unstaged


def _tree_files(project):
    # Do not assume a source language, file extension or ignore convention outside Git.
    def fail(error):
        raise error

    for folder, dirs, names in os.walk(project, onerror=fail):
        for name in [*names, *dirs]:
            path = Path(folder) / name
            if path.is_symlink() or not path.is_dir():
                yield path.relative_to(project).as_posix()


def _git_root(project):
    return next((p for p in (project, *project.parents) if (p / ".git").exists()), None)


def _snapshot(project, allowed, *, capture=False, nested=False):
    if not project.is_dir():
        raise ValueError(f"expected a project directory: {project}")
    root = _git_root(project)
    if nested and (root != project or git_output(project, ["rev-parse", "--show-prefix"]).strip()):
        raise ValueError(f"expected an independent Git worktree: {project}")
    files = dict.fromkeys(allowed, "")
    if root:
        revision, staged, unstaged = _git_status(project, root, files)
        if capture and allowed:
            # Status omits ignored files. A forced add would stage the user's existing copy.
            paths = [f":(literal){name}" for name in allowed]
            others = git_output(project, ["--no-optional-locks", "ls-files", "--others", "-z", "--", *paths])
            unstaged.update(map(os.fsdecode, filter(None, others.split(b"\0"))))
    else:
        revision, staged, unstaged = None, {}, set()
        files.update(dict.fromkeys(_tree_files(project), ""))
    originals = dict.fromkeys(allowed) if capture else {}
    for name, status in files.items():
        files[name], data = _state(project / name, status, name in originals)
        if name in originals:
            originals[name] = data
    index = {name: staged[name] for name in allowed if name in staged}
    return dict(revision=revision, files=files, originals=originals, index=index,
                unstaged=sorted(unstaged.intersection(allowed)))


def _allowed(project, basis, names):
    if not nonempty(basis) or not isinstance(names, list) or not names:
        raise ValueError("provide the approved design section or explicit request and exact allowed files")
    return sorted({_file(project, name) for name in names})


def _baseline(project, path, expected):
    raw = local_path(path).read_bytes()
    if digest(raw) != expected:
        raise ValueError(f"edit scope SHA-256 mismatch: {path}")
    scope = json.loads(raw, object_pairs_hook=unique_keys)
    if not isinstance(scope, dict) or scope.get("project_id") != project_id(project):
        raise ValueError(f"edit scope belongs to another project: {project}")
    design = scope.get("design")
    if design is not None and (not nonempty(design) or not Path(design).is_absolute()):
        raise ValueError(f"invalid design path in edit scope: {path}")
    signature, content = _design(design)
    if signature != scope.get("design_sha256"):
        raise ValueError(f"design changed since edit scope was recorded: {design}")
    return scope, content


def scope_design(project: Path, path: Path, expected: str) -> str | None:
    """Return only the verified original bytes as UTF-8 for the reviewer, preserving line endings."""
    try:
        scope, content = _baseline(local_path(project), path, expected)
    except OSError as error:
        raise ValueError(str(error)) from error
    try:
        return content.decode("utf-8") if content is not None else None
    except UnicodeDecodeError as error:
        raise ValueError(f"expected a UTF-8 design: {scope['design']}") from error


def _check_staging(scope, current, changed):
    """A whole-file add must not include edits that predate this task."""
    for name in changed:
        if scope["index"].get(name) == current["index"].get(name):
            continue
        if name in scope["index"]:
            raise ValueError(f"pre-existing staged change was modified: {name}")
        if name in scope["unstaged"]:
            raise ValueError(f"pre-existing unstaged or untracked edits were staged: {name}")
        if name in current["unstaged"]:
            raise ValueError(f"new staged change differs from the reviewed worktree: {name}")


def _changes(project, scope, allowed):
    before = scope.get("files")
    if (not isinstance(before, dict) or not set(allowed) <= before.keys()
            or not isinstance(scope.get("index"), dict) or not isinstance(scope.get("unstaged"), list)):
        raise ValueError(f"incomplete edit scope baseline for {project}")
    current = _snapshot(project, allowed)
    if current["revision"] != scope.get("revision"):
        raise ValueError(f"branch or HEAD changed since edit scope was recorded: {project}")
    after = current["files"]
    changed = sorted(name for name in before.keys() | after if before.get(name) != after.get(name))
    if outside := set(changed) - set(allowed):
        raise ValueError("changed outside edit scope: " + ", ".join(sorted(outside)))
    _check_staging(scope, current, changed)
    return changed, fingerprint({name: after[name] for name in changed})


def check_scope(project: Path, path: Path, expected: str, targets=()) -> dict:
    """Check prospective writes and the net worktree/index change without restoring anything."""
    try:
        project = local_path(project)
        scope, _ = _baseline(project, path, expected)
        allowed = _allowed(project, scope.get("basis"), scope.get("allowed"))
        outside = {_file(project, os.fspath(name)) for name in targets} - set(allowed)
        if outside:
            raise ValueError("target outside edit scope: " + ", ".join(sorted(outside)))
        changed, state = _changes(project, scope, allowed)
        return dict(basis=scope["basis"], allowed=allowed, changed=changed,
                    design_sha256=scope.get("design_sha256"), sha256=expected, state_sha256=state)
    except (OSError, TypeError) as error:
        raise ValueError(str(error)) from error


def _unified(old, new, source, target):
    if old == new:
        return ""
    try:
        if b"\0" in old or b"\0" in new:
            raise ValueError("binary")
        left, right = (data.decode("utf-8").splitlines(keepends=True) for data in (old, new))
    except ValueError:
        return f"Binary or non-UTF-8 files differ: {digest(old)} -> {digest(new)} (SHA-256)\n"
    lines = unified_diff(left, right, fromfile=source, tofile=target)
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n" for line in lines)


def _file_diff(project, name, original):
    path = project / _file(project, name)
    old_mode, encoded = original if original is not None else (None, "")
    old = b64decode(encoded, validate=True)
    new_mode = path.stat().st_mode if path.exists() else None
    new = path.read_bytes() if new_mode is not None else b""
    header = f"diff --git a/{name} b/{name}\n"
    if old_mode != new_mode:
        if old_mode is None:
            header += f"new file mode {new_mode:o}\n"
        elif new_mode is None:
            header += f"deleted file mode {old_mode:o}\n"
        else:
            header += f"old mode {old_mode:o}\nnew mode {new_mode:o}\n"
    elif old == new:
        return header + "Index/status changed. Working tree bytes and mode are unchanged.\n"
    return header + _unified(old, new, f"a/{name}" if old_mode else "/dev/null",
                             f"b/{name}" if new_mode else "/dev/null")


def scope_diff(project: Path, path: Path, expected: str, changed: list[str]) -> str:
    """Compare only checked paths against actual pre-edit bytes, including uncommitted work."""
    try:
        project = local_path(project)
        scope, _ = _baseline(project, path, expected)
        allowed = _allowed(project, scope.get("basis"), scope.get("allowed"))
        originals = scope.get("originals")
        if not isinstance(originals, dict) or set(allowed) != originals.keys():
            raise ValueError(f"incomplete private edit scope: {path}")
        if outside := set(changed) - set(allowed):
            raise ValueError("diff outside edit scope: " + ", ".join(sorted(outside)))
        return "".join(_file_diff(project, name, originals[name]) for name in sorted(set(changed)))
    except (OSError, TypeError) as error:
        raise ValueError(str(error)) from error


def add_edit_scope(cli):
    cli.add_argument("--edit-scope", nargs=2, metavar=("BASELINE", "SHA256"),
                     help="check the coordinator's pre-edit file scope, separate from read/test dependencies")


def current_edit_scope(args, snapshot):
    if not getattr(args, "edit_scope", None):
        return None
    if not args.project:
        raise ValueError("--edit-scope requires --project")
    path, pin = args.edit_scope
    scope = check_scope(args.project, Path(path), pin)
    missing = set(scope["changed"]) - set(snapshot or {})
    if missing:
        raise ValueError("snapshot omits edits: " + ", ".join(sorted(missing)))
    return scope


def approved_edit_scope(args, snapshot, approved):
    scope = current_edit_scope(args, snapshot)
    if scope and approved and "design" in approved:
        design = approved["design"]
        if not isinstance(design, str) or scope["design_sha256"] != digest(design.encode("utf-8")):
            raise ValueError("edit scope must match the original approved Markdown design")
    return scope


def reviewed_change(args, base, acceptance):
    """Compare with the actual starting files, even for pre-existing local edits."""
    snapshot = acceptance["snapshot"]
    if "edit_scope" not in acceptance:
        return tracked_change(args.project, base, snapshot)
    check_snapshot(args.project, snapshot)
    path, pin = args.edit_scope
    commit = git_revision(args.project, base) if base else None
    return commit, scope_diff(args.project, Path(path), pin, acceptance["edit_scope"]["changed"])


def _save(args):
    project = local_path(args.project)
    path = local_path(args.save)
    if path.resolve().is_relative_to(_git_root(project) or project):
        raise ValueError(f"save the private edit scope outside the project: {path}")
    allowed = _allowed(project, args.basis, args.allow)
    design = str(local_path(args.design)) if args.design else None
    design_sha256, _ = _design(design)
    snapshot = _snapshot(project, allowed, capture=True)
    scope = dict(project_id=project_id(project), basis=args.basis, allowed=allowed, design=design,
                 design_sha256=design_sha256, **snapshot)
    raw = json.dumps(scope, sort_keys=True, separators=(",", ":")).encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as stream:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        stream.write(raw)
    return dict(sha256=digest(raw))


@json_command()
def main():
    cli = project_parser(__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    start = commands.add_parser("start")
    start.add_argument("--basis", required=True)
    start.add_argument("--allow", action="append", required=True)
    start.add_argument("--design", type=Path)
    start.add_argument("--save", type=Path, required=True,
                       help="new local file outside the repository containing pre-edit bytes of allowed files")
    check = commands.add_parser("check")
    check.add_argument("scope", type=Path)
    check.add_argument("--expected", required=True)
    check.add_argument("--target", action="append", default=[])
    check.add_argument("--diff", action="store_true", help="show the local pre-edit diff and its fingerprint for review")
    args = cli.parse_args()
    if args.action == "check":
        scope = check_scope(args.project, args.scope, args.expected, args.target)
        if args.diff:
            diff = scope_diff(args.project, args.scope, args.expected, scope["changed"])
            return dict(diff=diff, diff_sha256=digest(diff.encode("utf-8")))
        return scope
    return _save(args)


if __name__ == "__main__":
    run_cli(main, stderr=True)
