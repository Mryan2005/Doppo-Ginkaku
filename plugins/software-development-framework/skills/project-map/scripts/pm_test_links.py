"""Static regression candidates for a changed language family. Never import project code."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import posixpath
import re

from pm_clients import parse_clients
from pm_languages import EXTENSIONS, NAME, declarations, import_variants, js_facts, masked
from pm_sources import CLIENTS, NATIVE
from pm_workspace import GO, JVM, language_test


def check_revision(index, file, raw):
    if index.fingerprints is not None and sha256(raw).hexdigest() != index.fingerprints.get(file):
        raise ValueError("project changed during regression planning; re-run context")


def read_code(index, files, gaps):
    for file in sorted(files):
        try:
            with (index.root / file).open("rb") as stream:
                raw = stream.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                gaps.add(file)
                continue
            check_revision(index, file, raw)
            lang = EXTENSIONS[Path(file).suffix]
            code, strings = masked(raw.decode("utf-8-sig"), lang)
            yield file, lang, code, strings
        except (OSError, UnicodeError):
            gaps.add(file)


def add_targets(reverse, file, targets, gaps):
    if len(targets) > 1:
        gaps.add(file)
    for target in targets:
        if target != file:
            reverse[target].add(file)


def relative_targets(file, name, files):
    variants = import_variants(file, name)
    # TS commonly spells a source import with the extension of its emitted JavaScript.
    stem, ext = posixpath.splitext(name)
    if variants and file.endswith(CLIENTS):
        replacements = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}
        variants.extend(stem + suffix for suffix in replacements.get(ext, ()))
    parent = posixpath.dirname(file)
    return {target for variant in variants if (target := posixpath.normpath(posixpath.join(parent, variant))) in files}


def script_links(index, files, reverse, gaps):
    def warning(file, *_):
        gaps.update([file] if file in files else files)

    for file, raw, tree in parse_clients(index.root, sorted(files), warning, modules=True):
        check_revision(index, file, raw)
        if tree is None:
            continue
        if tree.root_node.has_error:
            gaps.add(file)
        for kind, name, _ in js_facts(tree, imports_only=True):
            if kind == "import" and not name:
                gaps.add(file)
            if kind != "import" or not name.startswith(("./", "../")):
                continue
            targets = relative_targets(file, name, files)
            if not targets:
                gaps.add(file)
            add_targets(reverse, file, targets, gaps)


def header_links(index, files, reverse, gaps):
    for file, lang, code, strings in read_code(index, files, gaps):
        for kind, offset, _ in declarations(code, lang, lambda _: 0):
            if kind != "literal":
                continue  # Outside include paths need the build's own dependency information.
            targets = relative_targets(file, strings.get(offset, ""), files)
            if not targets:
                gaps.add(file)
            add_targets(reverse, file, targets, gaps)


def scope_of(file, lang, code):
    package = re.search(r"^\s*package\s+([\w.]+)", code, re.M)
    name = package[1] if package else ""
    return (posixpath.dirname(file), name) if lang == "Go" else name


def top_level(code):
    """Skip function bodies and arguments, while retaining grouped Go declarations."""
    depth, offset = 0, 0
    grouped = False
    # Declarations inside functions never open a package group. The inner expression
    # in const (A = int(1); B = 2) must not close the group before B.
    for match in re.finditer(r"(\b(?:const|type|var)\b\s*\()|[{}()]", code):
        token = match[0][-1]
        if not depth:
            yield grouped, code[offset:match.start()]
            if match[1] or (grouped and token == ")"):
                grouped = bool(match[1])
                offset = match.end()
                continue
        depth = max(0, depth + (1 if token in "{(" else -1))
        offset = match.end()
    if not depth:
        yield grouped, code[offset:]


def declared_names(lang, code, entries):
    for kind, symbol, _ in entries:
        if kind == "class":
            yield symbol
    if lang == "Java":
        return
    if lang == "Go":
        # Method values use a selector. Keep them distinct from local variables and functions.
        for method in re.findall(rf"\bfunc\s*\([^()]+\)\s*({NAME})\s*\(", code):
            yield "." + method
    names = rf"{NAME}(?:[ \t]*,[ \t]*{NAME})*"
    for grouped, header in top_level(code):
        if lang == "Kotlin":
            receiver = rf"(?:{NAME}(?:<[^>\n]*>)?\??\.)*"
            yield from re.findall(rf"\b(?:fun|val|var)\s+(?:<[^>\n]*>\s*)?{receiver}({NAME})", header)
            continue
        prefix = r"(?:^|[;\n])\s*" if grouped else r"\b(?:func|var|const|type)\s+"
        for group in re.findall(rf"{prefix}({names})", header):
            yield from re.findall(NAME, group)


def qualified_references(code):
    """Account for both java.util.List and its owner in java.util.List.of()."""
    for match in re.finditer(rf"\b{NAME}(?:[ \t]*\.[ \t]*{NAME})+", code):
        parts = re.split(r"[ \t]*\.[ \t]*", match[0])
        # The first component is the package root. Preserve nested type owners.
        for i in range(1, min(32, len(parts))):
            yield ".".join(parts[:i]), parts[i]


def package_references(scope, entries, code):
    scopes, ignored = {scope}, set()
    for kind, name, _ in entries:
        if kind == "import":
            package, _, symbol = name.rpartition(".")
            if symbol == "*":
                scopes.add(package)
            else:
                ignored.add(symbol)
    names = set(re.findall(NAME, code)) - ignored
    if isinstance(scope, str):
        return scopes, set(qualified_references(code)), names
    # Go package imports rely on module metadata, never guess them by basename.
    names.update("." + member for member in re.findall(rf"\.\s*({NAME})", code))
    return scopes, set(), names


def named_links(index, files, reverse, gaps):
    """Join declarations to imports and same-package uses, never to a global basename."""
    owners = defaultdict(set)
    references = {}
    uncertain = set()
    for file, lang, code, _ in read_code(index, files, gaps):
        scope = scope_of(file, lang, code)
        entries = list(declarations(code, lang, lambda _: 0))
        for symbol in declared_names(lang, code, entries):
            owners[scope, symbol].add(file)
        references[file] = package_references(scope, entries, code)
    for file, (scopes, direct, names) in references.items():
        for key in direct:
            add_targets(reverse, file, owners.get(key, ()), gaps)
        for package in scopes:
            for name in names:
                targets = owners.get((package, name), ())
                if targets and name.startswith("."):
                    # A selector alone does not establish the receiver's type.
                    uncertain.add(file)
                add_targets(reverse, file, targets, gaps)
    return uncertain


def extend_regression(index, changed, reverse, gaps):
    """Use only families in the diff. Unknown, deleted or untested paths remain visible."""
    extra, uncertain = set(), set()
    for family, link in ((JVM, named_links), (GO, named_links), (CLIENTS, script_links), (NATIVE, header_links)):
        if not any(file.endswith(family) for file in changed):
            continue
        files = {file for file in index.files if file.endswith(family)}
        uncertain.update(link(index, files, reverse, gaps) or ())
        extra.update(files)
    return extra, uncertain


def candidate_tests(files, changed, gaps):
    """Custom JVM layouts may contain specs, but a suffix alone must never prove coverage."""
    for file in files:
        if language_test(file):
            yield file
        elif file.endswith(JVM) and file not in changed and "/src/main/" not in "/" + file:
            if Path(file).stem.endswith(("Spec", "IT")):
                gaps.add(file)
