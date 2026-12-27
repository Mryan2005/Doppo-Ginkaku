"""Publish reviewed Markdown without replacing an existing project file."""

from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import stat
from uuid import uuid4

from dev_snapshot import project_relative_file
from review_io import digest


def design_path(task, revision):
    return f"docs/design/{task}-r{revision}.md"


def save_reviewed_design(project, checkpoint, packet, source, name=None):
    """Common post-review save for a detailed design, independent of dev authorization."""
    from review_design_logic import validate_candidate

    if errors := validate_candidate(packet, require_tests=True, require_behavior=True):
        raise ValueError("\n".join(errors))
    if not any(item["status"] == "confirmed" for item in checkpoint["items"]):
        raise ValueError("--save-design requires at least one confirmed requirement")
    if source != packet["design"].encode("utf-8"):
        raise ValueError("design differs from the reviewed bytes")
    revision = checkpoint["revision"]
    if name is None or name is True:
        name = design_path(checkpoint["task"], revision)
        if "delivery_scope" in packet:
            key = digest("\0".join(sorted(packet["delivery_scope"])).encode())[:16]
            name = name.removesuffix(".md") + f"-{key}.md"
    check_design_file(project, name, source, create=True)
    return {"design_file": name, "design_revision": revision}


def design_target(project, name, create):
    if project_relative_file(name).suffix.lower() != ".md":
        raise ValueError("design file must be a project-relative .md path outside .git")
    return project_target(project, name, create)


@contextmanager
def project_target(project, name, create):
    """Pin a normalized project's parent directory for local artifacts."""
    relative = project_relative_file(name)
    if (relative.as_posix() != name or "\\" in name or ":" in name
            or any(part.rstrip(" .").lower() == ".git" for part in relative.parts)):
        raise ValueError("use a normalized project-relative path outside .git")
    root = project.resolve(strict=True)
    if project.is_symlink() or not root.is_dir():
        raise ValueError("--project must be a directory, not a symlink")

    if os.open not in os.supports_dir_fd:
        # On platforms without directory descriptors check the resolved path, including junctions.
        target = root / relative
        if target.resolve() != target:
            raise ValueError("project path must not contain symlinks")
        if create:
            target.parent.mkdir(parents=True, exist_ok=True)
        yield target, None
        return

    # Pin each component so a concurrent symlink replacement cannot redirect a write.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        directory = os.open(root, flags)
        stack.callback(os.close, directory)
        for part in relative.parts[:-1]:
            if create:
                try:
                    os.mkdir(part, dir_fd=directory)
                except FileExistsError:
                    pass
            directory = os.open(part, flags, dir_fd=directory)
            stack.callback(os.close, directory)
        yield Path(relative.name), directory


def publish(target, directory, source):
    temporary = target.with_name(f".{uuid4()}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(source)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, target, src_dir_fd=directory, dst_dir_fd=directory)
        except FileExistsError:
            pass  # Another writer won. Check its bytes before accepting this revision.
    finally:
        os.unlink(temporary, dir_fd=directory)


def check_design_file(project, name, source, *, create=False):
    with design_target(project, name, create) as (target, directory):
        try:
            info = os.stat(target, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            if not create:
                raise
            publish(target, directory, source)
            info = os.stat(target, dir_fd=directory, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"{name}: expected a regular design file without symlinks")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(target, flags, dir_fd=directory), "rb") as stream:
            if stream.read(len(source) + 1) != source:
                raise ValueError(f"{name}: saved design differs from the reviewed bytes")
