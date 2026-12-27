"""Pin independent verification inputs, including transient writes followed by restoration."""
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
from stat import S_ISREG
from tempfile import TemporaryDirectory

from dev_snapshot import project_relative_file
from review_io import digest, fingerprint, local_path


@dataclass(frozen=True)
class FileState:
    sha256: str | None
    identity: tuple

    def record(self):
        return dict(identity=list(self.identity), sha256=self.sha256)


def _identity(info, path):
    # A content hash alone misses an in-place rewrite followed by a restore.
    fields = ("st_dev", "st_ino", "st_size", "st_ctime_ns", "st_mtime_ns")
    identity = tuple(getattr(info, field, None) for field in fields)
    if not identity[1] or not identity[3] or not all(type(value) is int for value in identity):
        raise ValueError(f"cannot establish file stability: {path}")
    return identity


def repository(project):
    """Inspect Git without refreshing the index. Non-Git projects use their file snapshot."""
    if not local_path(project / ".git").exists():
        return {"branch": None, "head": None}

    def git(*command):
        result = subprocess.run(["git", "--no-optional-locks", *command], cwd=project, capture_output=True)
        if result.returncode not in (0, 1):
            raise ValueError("cannot establish current project branch or revision")
        return result.stdout.decode().strip() or None

    return {"branch": git("symbolic-ref", "--quiet", "HEAD"), "head": git("rev-parse", "--verify", "--quiet", "HEAD")}


def _absent(path):
    """Observe the nearest existing parent. Creating then deleting an entry changes it."""
    for depth, parent in enumerate(path.parents, 1):
        try:
            info = parent.stat()
        except FileNotFoundError:
            continue
        if path.exists() or path.is_symlink() or not parent.is_dir():
            raise ValueError(f"cannot establish absence: {path}")
        return FileState(None, (depth, *_identity(info, parent)))
    raise ValueError(f"no stable directory for absent input: {path}")


def _state(path):
    if path.resolve() != path:
        raise ValueError(f"verification path changed or contains a symlink: {path}")
    try:
        info = path.stat()
    except FileNotFoundError:
        return _absent(path)
    if not S_ISREG(info.st_mode):
        raise ValueError(f"expected a regular verification input: {path}")
    before = _identity(info, path)
    fingerprint = digest(path.read_bytes())
    if _identity(path.stat(), path) != before:
        raise ValueError(f"file changed while computing verification fingerprint: {path}")
    return FileState(fingerprint, before)


def file_snapshot(project, names):
    """Same representation at verification, registration and subsequent status queries."""
    files = {}
    for name in names:
        relative = project_relative_file(name)
        if relative.as_posix() != name:
            raise ValueError(f"use a normalized project path: {name}")
        files[name] = _state(local_path(project / relative)).record()
    return files


def verification_basis(repo, files, report):
    return fingerprint([repo, files, report.get("project_context")])


def _verified_files(project, states, report):
    names = set(report.get("snapshot", {}))
    names.update(name for name in report.get("test_files", {}) if not name.startswith("@"))
    return {name: states[project / name].record() for name in names}


def _check(states, selected=()):
    for path in set(selected) if selected else states:
        if _state(path) != states[path]:
            raise ValueError(f"file changed during verification: {path}")


def _mirror_directories(root, states):
    """Do not copy unrelated data, follow links, or omit undeclared project inputs."""
    if os.name != "posix" or os.geteuid() == 0:
        return []
    directories = [root]
    for directory in directories:
        for path in directory.iterdir():
            if path.is_symlink():
                return []
            if path.is_dir():
                directories.append(path)
            elif path not in states:
                return []
    return directories


def _copy_inputs(root, target, states, directories):
    for directory in directories:
        (target / directory.relative_to(root)).mkdir(mode=0o700)
    absent = []
    for path, original in list(states.items()):
        if not path.is_relative_to(root):
            continue
        copy = target / path.relative_to(root)
        if original.sha256 is None:
            absent.append(copy)
            continue
        clone = shutil.copy2(path, copy)
        clone.chmod(clone.stat().st_mode & ~0o222)
        state = _state(copy)
        if os.access(copy, os.W_OK) or not state or state.sha256 != original.sha256:
            raise ValueError(f"cannot establish a read-only verification copy: {path}")
        states[copy] = state
    for directory in reversed(directories):
        (target / directory.relative_to(root)).chmod(0o500)
    for path in absent:
        states[path] = _absent(path)


def _restore_access(root):
    for folder, _, _ in os.walk(root):
        Path(folder).chmod(0o700)


@contextmanager
def stable_inputs(project, fingerprints, report):
    """Use a checked read-only mirror where complete; keep the original under observation too."""
    stability = report["stability"] = dict(status="unverified")
    repo = repository(project)
    states = {path: _state(path) for path in fingerprints}
    for path, expected in fingerprints.items():
        if states[path].sha256 != expected:
            raise ValueError(f"verification input differs from the pinned revision: {path}")
    with TemporaryDirectory(prefix="framework-rerun-") as temporary:
        target = Path(temporary).resolve() / project.name
        mirror = [] if target.is_relative_to(project) else _mirror_directories(project, states)
        try:
            if mirror:
                _copy_inputs(project, target, states, mirror)
            stability.update(mode="read-only-copy" if mirror else "in-place", inputs=len(states))
            # Check the executing test and its original on both sides of its run. Check the
            # entire input set before and after the suite, including metadata for restored files.
            # A per-test scan of the whole repository would read N copies for N test files.
            yield target if mirror else project, lambda *paths: _check(states, paths)
            _check(states)
            if repo != repository(project):
                raise ValueError("repository revision or branch changed during verification")
            files = _verified_files(project, states, report)
            stability.update(status="passed", basis_sha256=verification_basis(repo, files, report))
        finally:
            if mirror:
                _restore_access(target)
