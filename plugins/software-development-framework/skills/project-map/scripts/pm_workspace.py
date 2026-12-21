"""Portable source revision for project-map and pre-edit design handoff checks."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path

from pm_sources import MANIFESTS, OTHER, SKIP, SOURCES

# Only file paths and digests are needed for source types without a semantic index.
EXTRA = (".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".vue", ".svelte",
         ".css", ".scss", ".html", ".rs", ".go", ".cs", ".kt", ".swift", ".rb",
         ".php", ".scala", ".dart", ".lua", ".sh", ".proto", ".graphql")
BUILDS = {"Makefile", "CMakeLists.txt", "Cargo.toml", "Cargo.lock", "go.mod", "go.sum",
          "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "build.gradle", "build.gradle.kts",
          "Dockerfile", "composer.json", "Gemfile", "tsconfig.json", *MANIFESTS, *OTHER}
IGNORE = SKIP


def sources(root):
    def fail(error):
        raise error

    for folder, dirs, files in os.walk(root, onerror=fail):
        dirs[:] = [name for name in dirs if name not in IGNORE and not (Path(folder) / name).is_symlink()]
        for name in files:
            path = Path(folder) / name
            if (name in BUILDS or name.endswith(SOURCES + EXTRA + (".csproj",))
                    or (name.startswith("requirements") and name.endswith(".txt"))):
                if not path.is_symlink() and path.is_file():
                    yield path.relative_to(root).as_posix()


def source_revision(fingerprints):
    return sha256(json.dumps(fingerprints, sort_keys=True).encode()).hexdigest()


def manifest(root, extra=()):
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("project must be an existing directory")
    paths = set(sources(root))
    for name in extra:
        path = root / name
        if (not name or Path(name).is_absolute() or ".." in Path(name).parts or Path(name).as_posix() != name
                or path.resolve() != path or not path.is_file()):
            raise ValueError(f"expected a regular project-relative file: {name}")
        paths.add(name)
    fingerprints = {}
    for name in sorted(paths):
        signature = sha256()
        with (root / name).open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                signature.update(block)
        fingerprints[name] = signature.hexdigest()
    return {"revision": source_revision(fingerprints), "files": sorted(set(extra))}, fingerprints


def workspace(root, extra=()):
    pin, fingerprints = manifest(root, extra)
    return pin, list(fingerprints)


def overview(paths, limit):
    top = Counter(path.split("/", 1)[0] if "/" in path else "." for path in paths)
    extensions = Counter(Path(p).suffix for p in paths if Path(p).suffix)
    manifests = [p for p in paths if Path(p).name in BUILDS or Path(p).name.startswith("requirements")]
    return dict(sourceFiles=len(paths), roots=dict(top.most_common(limit)),
                extensions=dict(extensions.most_common(limit)), manifests=manifests[:limit],
                manifestCount=len(manifests))


def check_context(root, pin):
    if (root is None or not isinstance(pin, dict) or not isinstance(pin.get("files"), list)
            or any(not isinstance(name, str) for name in pin["files"])):
        raise ValueError("project_context needs --project and the project-map context pin")
    if pin != workspace(root, pin["files"])[0]:
        raise ValueError("project context changed since design; refresh the map and recheck affected contracts")
