"""Bounded static discovery of native handle APIs. No preprocessing, loading or execution."""
from pathlib import PurePosixPath
import re

from pm_messages import CUSTOM, native_receivers

# Keep line numbers stable and never copy literal values or bodies into the viewer.
TOKENS = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|R"(\w{0,16})\([\s\S]*?\)\1"|"(?:\\.|[^"\\])*"|'
                    r"'(?:\\.|[^'\\])*'")
EXPORT = (r"(?:\bQ_DECL_EXPORT\b|\b__declspec\s*\(\s*dllexport\s*\)|"
          r"__attribute__\s*\(\s*\(\s*visibility\s*\(\s*default\s*\)\s*\)\s*\))")
DECLARATION = re.compile(r"\s*([\w\s*&:]{1,160}?)\b([a-zA-Z_]\w*)\s*\(([^(){};]{0,1000})\)"
                         r"\s*(?:noexcept\s*)?[;{]")
CREATE = re.compile(r"create|open|new|init|acquire|alloc", re.I)
RELEASE = re.compile(r"destroy|close|delete|release|free|dispose|shutdown", re.I)


def source(text):
    includes = set()

    def mask(token):
        start = text.rfind("\n", 0, token.start()) + 1
        before = text[start:token.start()]
        if token[0].startswith('"') and re.fullmatch(r"\s*#\s*include\s*", before):
            includes.add(token[0][1:-1])
        if token[0] == '"default"' and re.search(r"visibility\s*\(\s*$", before):
            return " default "
        return re.sub(r"[^\n]", " ", token[0])

    return TOKENS.sub(mask, text), includes


def declarations(file, text, macros):
    """Only explicit exports and aliases whose expansion is visible to this source file."""
    tags = [EXPORT] + [rf"\b{re.escape(name)}\b" for name in sorted(macros)]
    for marker in re.finditer("|".join(tags), text):
        if text[text.rfind("\n", 0, marker.start())+1:marker.start()].lstrip().startswith("#"):
            continue
        decl = DECLARATION.match(text, marker.end())
        if not decl:
            continue
        result, name, args = decl.groups()
        result = re.sub(r"\b(?:extern|inline|__cdecl|__stdcall|WINAPI|APIENTRY|CALLBACK)\b", "", result)
        result = " ".join(result.split())
        if not result or re.search(r"\b(?:class|struct\s+\w+\s*:|static|namespace)\b", result):
            continue
        params = [" ".join(a.split("=", 1)[0].split()) for a in args.split(",") if a.strip() not in ("", "void")]
        yield dict(file=file, function=name, result=result, parameters=params,
                   line=text.count("\n", 0, marker.start())+1)


def base_type(text):
    text = re.sub(r"\b(?:struct|const|volatile)\b", "", text)
    return re.sub(r"\s+", "", text)


def parameter(raw):
    match = re.fullmatch(r"(.+?[\s*&])([a-zA-Z_]\w*)", raw)
    return (base_type(match[1]), match[2]) if match else (base_type(raw), "")


def _index_exports(entries, imported):
    factories, releases, signatures = {}, {}, set()
    operations = []
    for i, fn in enumerate(imported + entries):
        signature = fn["function"], tuple(parameter(arg)[0] for arg in fn["parameters"])
        if signature in signatures:
            continue
        signatures.add(signature)
        if i >= len(imported):
            operations.append(fn)
        if CREATE.search(fn["function"]):
            factories.setdefault(base_type(fn["result"]), []).append(fn)
        if RELEASE.search(fn["function"]):
            for arg in fn["parameters"]:
                releases.setdefault(parameter(arg)[0], []).append(fn)
    return operations, factories, releases


def objects(entries, imported, aliases):
    """Prefer the public declaration when the same export also appears in its source."""
    operations, factories, releases = _index_exports(entries, imported)
    for fn in operations:
        for arg in fn["parameters"]:
            typ, name = parameter(arg)
            explicit = re.fullmatch(r"\w*handle(?:_t)?|HWND|HINSTANCE|HMODULE", typ, re.I)
            pointer = typ.endswith("*") and typ not in ("char*", "wchar_t*", "void*")
            opaque = typ in factories and (pointer or typ in aliases)
            generic = typ in ("void*", "uintptr_t", "intptr_t", "size_t")
            named = re.fullmatch(r"\w*handle|h", name, re.I)
            created = typ in factories and re.fullmatch(r"instance|context|ctx|object|self|session", name, re.I)
            if not (explicit or opaque or (generic and (named or created))):
                continue

            def related(by_type):
                candidates = by_type.get(typ, [])
                if generic and len(candidates) > 1:
                    return []
                return [dict(file=item["file"], line=item["line"], function=item["function"])
                        for item in candidates]

            info = dict(mode="object", type=typ, argument=arg, handler=fn["function"],
                        parameters=fn["parameters"], result=fn["result"],
                        factories=related(factories), releases=related(releases))
            yield dict(name=fn["function"]+"()", line=fn["line"], handle=info)
            break


def _included_headers(file, includes, files):
    local = PurePosixPath(file).parent
    result = []
    for header in sorted(includes):
        candidate = str(local / header)
        if candidate not in files:
            matches = [p for p in files if p == header or p.endswith("/"+header)]
            if len(matches) != 1:
                continue
            candidate = matches[0]
        if candidate != file:
            result.append(candidate)
    return result


def _native_definitions(file, headers, files):
    macros, constants = set(), {}
    for path in [file] + headers:
        part = files[path][0]
        macros.update(re.findall(rf"(?m)^\s*#\s*define\s+(\w+)\s+{EXPORT}", part))
        for name, value in re.findall(rf"(?:#\s*define\s+(\w+)\s+)\(?\s*({CUSTOM}|WM_COPYDATA)\b", part):
            constants[name] = value
        for name, value in re.findall(rf"\b(\w+)\s*=\s*\(?\s*({CUSTOM}|WM_COPYDATA|RegisterWindowMessage[WA]?)\b", part):
            constants[name] = value
    return macros, constants


def native_interfaces(documents):
    """Only use headers already in the inventory. Never follow an arbitrary #include path."""
    files = {file: source(raw) for file, raw in documents.items()}
    exports, headers, aliases = {}, {}, {}
    for file, (text, includes) in files.items():
        headers[file] = _included_headers(file, includes, files)
        macros, constants = _native_definitions(file, headers[file], files)
        aliases[file] = set(re.findall(r"\btypedef\s+(?:struct\s+)?\w+\s*\*\s*(\w+)\s*;", text))
        aliases[file].update(re.findall(r"\busing\s+(\w+)\s*=\s*(?:struct\s+)?\w+\s*\*\s*;", text))
        for entry in native_receivers(text, constants):
            yield file, entry
        exports[file] = list(declarations(file, text, macros))
    for file, entries in exports.items():
        if not entries:
            continue
        imported = [decl for h in headers[file] for decl in exports[h]]
        types = aliases[file].union(*(aliases[h] for h in headers[file]))
        for entry in objects(entries, imported, types):
            yield file, entry
