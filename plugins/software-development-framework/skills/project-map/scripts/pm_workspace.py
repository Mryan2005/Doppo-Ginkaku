"""Portable source revision for project-map and pre-edit design handoff checks."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path

from pm_sources import CLIENTS, MANIFESTS, NATIVE, OTHER, SKIP, SOURCES

# Only file paths and digests are needed for source types without a semantic index.
EXTRA = (".pyi", *CLIENTS,
         ".css", ".scss", ".html", ".rs", ".go", ".cs", ".kt", ".swift", ".rb",
         ".php", ".scala", ".dart", ".lua", ".sh", ".proto", ".graphql")
BUILDS = {"Makefile", "CMakeLists.txt", "Cargo.toml", "Cargo.lock", "go.mod", "go.sum",
          "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "build.gradle", "build.gradle.kts",
          "Dockerfile", "composer.json", "Gemfile", "tsconfig.json", *MANIFESTS, *OTHER}
IGNORE = SKIP
JVM = (".java", ".kt")
GO = (".go",)
HEADERS = (".h", ".hpp", ".hh", ".hxx")


def jvm_test(path):
    # A model such as RuleSpec or AUDIT is not itself evidence of regression coverage.
    if "/src/main/" in "/" + path.as_posix():
        return False
    roots = {"test", "tests", "androidTest", "integrationTest", "testFixtures", "testIntegration", "testDebug"}
    return (path.stem.endswith(("Test", "Tests"))
            or (not roots.isdisjoint(path.parts[:-1]) and path.stem.endswith(("Spec", "IT"))))


def language_test(file):
    path = Path(file)
    if file.endswith(GO):
        return file.endswith("_test.go")
    if file.endswith(JVM):
        return jvm_test(path)
    if file.endswith(CLIENTS):
        return "__tests__" in path.parts or path.stem.endswith((".spec", ".test"))
    if file.endswith(NATIVE) and not file.endswith(HEADERS):
        return path.stem.startswith("test_") or path.stem.endswith(("_test", "_tests", "Test", "Tests"))
    return False


def test_path(file):
    path = Path(file)
    return (path.name.startswith("test_") or path.name.endswith("_test.py") or path.name == "conftest.py"
            or bool({"tests", "test"} & set(path.parts[:-1])))


def test_source(file):
    """Recognize common test paths without parsing the project or importing optional dependencies."""
    path = Path(file)
    return (test_path(file) or "__tests__" in path.parts
            or path.name in ("test.py", "tests.py", "acceptance.py")
            or path.stem.endswith(("_test", ".spec", ".test", "Test", "Tests")))


def sources(root, *, scopes=(), extra=()):
    """Prune unrelated subtrees for focused reads. Other callers keep the original inventory."""
    def fail(error):
        raise error

    def in_scope(path, directory=False):
        if not scopes:
            return True
        rel = path.relative_to(root)
        return any(rel.is_relative_to(p) or (directory and p.is_relative_to(rel)) for p in scopes)

    suffixes = SOURCES + EXTRA + (".csproj",) + extra
    for folder, dirs, files in os.walk(root, onerror=fail):
        folder = Path(folder)
        dirs[:] = [d for d in dirs if d not in IGNORE and in_scope(folder / d, directory=True)
                   and not (folder / d).is_symlink()]
        for name in files:
            path = folder / name
            if (name in BUILDS or name.endswith(suffixes)
                    or (name.startswith("requirements") and name.endswith(".txt"))):
                if in_scope(path) and not path.is_symlink() and path.is_file():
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
