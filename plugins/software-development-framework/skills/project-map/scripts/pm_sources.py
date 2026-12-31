"""Discover Python import sites without loading modules or evaluating project code."""
import ast
import os
from pathlib import Path
import re

SKIP = {".git", ".hg", ".svn", "__pycache__", "node_modules", "build", "dist", ".tox",
        ".cache", ".venv", "venv", ".mypy_cache", ".pytest_cache", ".ruff_cache",
        "target", ".next", ".nuxt", ".gradle", "coverage", ".turbo"}
NATIVE = (".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx")
SOURCES = (".py", ".java", ".sql", *NATIVE)
CLIENTS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts", ".vue", ".svelte")
OTHER_SOURCES = (".kt", ".kts", ".go", ".cs", ".rs", ".php", ".swift", ".rb", ".dart")
MANIFESTS = {"pyproject.toml", "uv.lock", "poetry.lock", "setup.py"}
OTHER = {"package.json": "JS / TS", "pom.xml": "Java"}


def add_environment_metadata(root, folder, result):
    for env in (".venv", "venv"):
        base = folder / env
        if not base.is_dir() or base.is_symlink():
            continue
        for pattern in ("Lib/site-packages/*.dist-info", "lib/python*/site-packages/*.dist-info"):
            for info in base.glob(pattern):
                if info.is_symlink() or not info.resolve().is_relative_to(base.resolve()):
                    continue
                for name in ("METADATA", "top_level.txt", "RECORD"):
                    add_file(root, info / name, result)


def inventory(root, *, exclude=()):
    result = {}
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not (Path(folder) / d).is_symlink()
                         and (not exclude or Path(folder) / d not in exclude))
        for name in files:
            if (name in MANIFESTS or name in OTHER or name.endswith(SOURCES + CLIENTS + OTHER_SOURCES)
                    or (name.startswith("requirements") and name.endswith(".txt"))):
                add_file(root, Path(folder) / name, result)
        add_environment_metadata(root, Path(folder), result)
    return dict(sorted(result.items()))


def add_file(root, path, result):
    try:
        if path.is_file() and not path.is_symlink():
            stat = path.stat()
            result[path.relative_to(root).as_posix()] = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        pass


def index_sources(paths):
    sources = {p[:-3] for p in paths if p.endswith(".py")}
    units = {}
    for module in sorted(sources):
        folder, _, name = module.rpartition("/")
        packaged = folder + "/__init__" in sources
        units[module] = folder if packaged and name not in {"__main__", "main"} else module
    return units


def resolve(module, target, level, units):
    return units.get(resolve_module(module, target, level, units))


def resolve_module(module, target, level, units):
    """Resolve against the source directory, its ancestors and a src layout."""
    folder = Path(module).parent
    parts = target.split(".") if target else []
    if level:
        if level > len(folder.parts) + 1:
            return None
        roots = [Path(*folder.parts[:len(folder.parts) + 1 - level])]
    else:
        roots = [folder, *folder.parents, Path("src")]
    for parent in roots:
        path = parent.joinpath(*parts).as_posix()
        for item in (path, path + "/__init__"):
            if item in units:
                return item
    return None


def read_imports(tree, warn, file):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            target = node.func
            if getattr(target, "attr", getattr(target, "id", None)) == "spec_from_file_location":
                # A loader's module name need not match its file or the runtime working directory.
                warn(file, node.lineno, "按文件路径动态加载模块，需核对关联测试")
                continue
            if not ((isinstance(target, ast.Attribute) and target.attr == "import_module"
                     and getattr(target.value, "id", "") == "importlib")
                    or getattr(target, "id", "") in ("__import__", "import_module")):
                continue
            arg = node.args[0] if node.args else None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and re.fullmatch(r"[\w.]+", arg.value):
                yield arg.value, 0, "", node.lineno
            else:
                warn(file, node.lineno, "动态导入目标在运行时确定")
            continue
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        for alias in node.names:
            if isinstance(node, ast.Import):
                name, level, member = alias.name, 0, ""
            else:
                name, level, member = node.module or "", node.level, alias.name
            yield name, level, member, node.lineno
