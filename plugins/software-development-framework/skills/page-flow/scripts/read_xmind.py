#!/usr/bin/env python3
"""Read a modern XMind file or a transcript (-) without writing files or following links."""

import argparse
import json
from pathlib import Path
import sys
import zipfile
import zlib

LIMIT = 8 * 1024 * 1024
ARROWS = ("arrow-begin-class", "arrow-end-class")
GROUPS = {"attached": "子主题", "detached": "自由主题", "summary": "概要", "callout": "标注"}
ESCAPES = {
    n: f"\\u{n:04x}"
    for n in (*map(ord, "`<>"), 0x85, *range(0x2028, 0x202F), *range(0x2066, 0x206A))
}


def archive_content(path):
    if not path.is_file():
        raise ValueError("Expected an existing, regular .xmind file.")
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("XMind archive exceeds the 32 MiB limit.")
    with zipfile.ZipFile(path) as archive:
        entries = [e for e in archive.infolist() if e.orig_filename == "content.json"]
        if len(entries) != 1:
            raise ValueError("Expected one root content.json. Export as modern .xmind (not XML).")
        entry = entries[0]
        supported = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
        if entry.flag_bits & 1 or entry.compress_type not in supported:
            raise ValueError("Export an unencrypted .xmind with stored or deflated content.json.")
        if entry.file_size > LIMIT:
            raise ValueError("Uncompressed content.json exceeds the 8 MiB limit.")
        with archive.open(entry) as data:
            raw = data.read(LIMIT + 1)
        if len(raw) != entry.file_size:
            raise ValueError("Invalid content.json size.")
    return raw


def read_content(path):
    if path == Path("-"):
        raw = sys.stdin.buffer.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("Transcript exceeds the 8 MiB limit.")
        data = json.loads(raw.decode("utf-8-sig"))
        sheets = checked(data, dict, "transcript").get("sheets")
    else:
        sheets = json.loads(archive_content(path).decode("utf-8-sig"))
    if not isinstance(sheets, list) or not sheets:
        raise ValueError("Expected a nonempty sheet array.")
    return sheets


def checked(value, kind, field):
    if not isinstance(value, kind):
        raise ValueError(f"Invalid {field} in mind map JSON.")
    return value


def identifier(item, field="id"):
    value = item.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or invalid {field} in mind map JSON.")
    return value


def span_text(spans):
    return "".join(span.get("text", "") + span_text(span.get("spans", [])) for span in spans)


def note_text(notes):
    if isinstance(notes, str):
        return notes
    plain = notes.get("plain", {}).get("content")
    if plain:
        return checked(plain, str, "notes.plain.content")
    paragraphs = notes.get("html", {}).get("content", {}).get("paragraphs", [])
    if paragraphs:
        return "\n".join(span_text(p.get("spans", [])) for p in paragraphs)
    ops = notes.get("ops", {}).get("ops", [])
    return "".join(op["insert"] for op in ops if isinstance(op.get("insert"), str))


def component(item):
    checked(item, dict, "sheet, topic or relationship")
    result = {"id": identifier(item), "title": checked(item.get("title", ""), str, "title")}
    labels = item.get("labels", [])
    if isinstance(labels, str):
        labels = [labels]
    if labels:
        result["labels"] = [checked(s, str, "label") for s in checked(labels, list, "labels")]
    if notes := note_text(item.get("notes", {})):
        result["notes"] = notes
    if "evidence" in item:
        result["evidence"] = checked(item["evidence"], str, "evidence")
    if "uncertain" in item:
        result["uncertain"] = checked(item["uncertain"], (str, bool), "uncertain")
    return result


def topic(item, depth=0):
    if depth > 64:
        raise ValueError("Topic hierarchy exceeds 64 levels below the root.")
    result = component(item)
    href = checked(item.get("href", ""), str, "href")
    if href.startswith(("xmind:", "#")):
        result["href"] = href
    groups = checked(item.get("children", {}), dict, "children")
    if groups:
        result["children"] = {
            kind: [topic(child, depth + 1) for child in checked(items, list, "child group")]
            for kind, items in groups.items()
        }
    return result


def arrows(style, compact):
    props = checked(style.get("properties", compact), dict, "arrow properties")
    return {key: checked(props[key], str, key) for key in ARROWS if key in props}


def sheet(item):
    result = component(item)
    result["rootTopic"] = topic(checked(item.get("rootTopic"), dict, "rootTopic"))
    # Endpoint order alone is not direction. Keep explicit and inherited styles separate.
    style = item.get("theme", {}).get("relationship", {})
    if defaults := arrows(style, item.get("relationshipDefaults", {})):
        result["relationshipDefaults"] = defaults
    result["relationships"] = []
    for rel in checked(item.get("relationships", []), list, "relationships"):
        edge = component(rel)
        edge["end1Id"] = identifier(rel, "end1Id")
        edge["end2Id"] = identifier(rel, "end2Id")
        edge.update(arrows(rel.get("style", {}), rel))
        result["relationships"].append(edge)
    return result


def literal(text):
    # Keep untrusted text inside a single inline code span, even for embedded fences.
    value = json.dumps(text, ensure_ascii=False)[1:-1].translate(ESCAPES)
    return f"`{value}`" if value else "（空）"


def describe(item):
    title = literal(item["title"]) if item["title"] else "（无标题）"
    parts = [f"{title}（ID {literal(item['id'])}）"]
    if item.get("labels"):
        parts.append("标签 " + "、".join(map(literal, item["labels"])))
    for key, name in (("notes", "备注"), ("href", "图内引用"), ("evidence", "原图依据")):
        if item.get(key):
            parts.append(f"{name} {literal(item[key])}")
    if reason := item.get("uncertain"):
        parts.append("**待核对**" if reason is True else f"**待核对** {literal(reason)}")
    return " · ".join(parts)


def outline(item, group="中心主题", depth=0):
    yield f"{'  ' * depth}- {group} {describe(item)}"
    for kind, children in item.get("children", {}).items():
        level = depth + 1
        if kind not in GROUPS:
            # An arbitrary attachment-supplied group name must not multiply per child.
            yield f"{'  ' * level}- 分组 {literal(kind)}"
            level += 1
        for child in children:
            yield from outline(child, GROUPS.get(kind, "主题"), level)


def arrow_text(item):
    return " · ".join(f"{key} {literal(item[key])}" for key in ARROWS if key in item)


def markdown(sheets):
    lines = ["## 思维导图", "", "原图转写仅供核对。单凭层级、连线或端点顺序无法确定页面跳转及其方向。"]
    for i, item in enumerate(sheets, 1):
        lines.extend(["", f"### 工作表 {i} · {describe(item)}", ""])
        lines.extend(outline(item["rootTopic"]))
        if item["relationships"] or item.get("relationshipDefaults"):
            lines.extend(["", "#### 原图关系", ""])
        if defaults := item.get("relationshipDefaults"):
            lines.append(f"- 工作表默认样式 · {arrow_text(defaults)}")
        for rel in item["relationships"]:
            ends = f"端点 1 {literal(rel['end1Id'])} · 端点 2 {literal(rel['end2Id'])}"
            style = arrow_text(rel)
            lines.append(f"- {describe(rel)} · {ends}" + (f" · {style}" if style else ""))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--markdown", action="store_true", help="Print a Markdown section instead of JSON.")
    parser.add_argument("path", type=Path, metavar="PATH", help="XMind file, or - for compact JSON on stdin.")
    args = parser.parse_args()
    try:
        sheets = [sheet(item) for item in read_content(args.path)]
        text = markdown(sheets) if args.markdown else json.dumps(
            {"sheets": sheets}, ensure_ascii=False, separators=(",", ":"))
        output = text.encode("utf-8")
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, OSError, OverflowError):
        parser.error("Cannot read XMind ZIP. Check access, file integrity and compression.")
    except json.JSONDecodeError as exc:
        parser.error(f"Invalid JSON at line {exc.lineno}, column {exc.colno}.")
    except (AttributeError, TypeError, RecursionError, UnicodeError):
        parser.error("Invalid structure, nesting or UTF-8 in mind map JSON.")
    except ValueError as exc:
        parser.error(str(exc))
    sys.stdout.buffer.write(output + b"\n")


if __name__ == "__main__":
    main()
