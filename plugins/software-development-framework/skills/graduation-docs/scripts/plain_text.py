"""Render one Chinese outline or compare it to a plain-text field. No file I/O."""

import json
import re
import sys
from typing import NamedTuple
import unicodedata


DIGITS = "零一二三四五六七八九"
ORDINAL = rf"[{DIGITS}十百千万〇两\d]+"
# A decimal at the beginning of an observation is data, not a list marker.
PREFIX = re.compile(rf"(?:{ORDINAL}(?:[、）)]|[.．](?!\d))|[（(]{ORDINAL}[）)])")


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON 字段重复")
        result[key] = value
    return result


def clean(value, where, *, title=False):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{where} 需要非空文本，首尾不能有空白")
    if any(unicodedata.category(ch) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for ch in value):
        raise ValueError(f"{where} 不能含换行、制表符或隐藏控制字符")
    if PREFIX.match(value):
        raise ValueError(f"{where} 请移除手写编号")
    if value.startswith(("：", ":")) or (title and re.search(r"：|(?<!\d):|:(?!\d)", value)):
        raise ValueError(f"{where} 请移除多余冒号，同行说明分列 name 和 detail")
    return value


def marker(level, n):
    if level == 2:
        return f"{n}. "
    if level == 3:
        return f"（{n}）"
    if n >= 100:
        raise ValueError("一次最多处理 99 个一级标题")
    tens, ones = divmod(n, 10)
    prefix = "" if tens == 0 else "十" if tens == 1 else DIGITS[tens] + "十"
    return prefix + (DIGITS[ones] if ones else "") + "、"


def compare(actual, lines):
    if not isinstance(actual, str):
        raise ValueError("actual 需要纯文本")
    observed = actual.replace("\r\n", "\n").removesuffix("\n").split("\n")
    for index, (expected, found) in enumerate(zip(lines, observed), 1):
        if found != expected:
            raise ValueError(f"第 {index} 段与预期不符")
    if len(lines) != len(observed):
        raise ValueError(f"段数不符，预期 {len(lines)} 段，实际 {len(observed)} 段")


class Paragraph(NamedTuple):
    text: str
    level: int = 0
    prefix: str = ""
    heading: bool = False


def validate_structure(packet):
    if not isinstance(packet, dict) or packet.keys() - {"parents", "blocks", "actual"}:
        raise ValueError("只接受含 blocks 及可选 parents、actual 的 JSON 对象")
    parents = packet.get("parents", [])
    if not isinstance(parents, list) or len(parents) > 2:
        raise ValueError("parents 需按顺序提供零至两个已存在的父标题")
    for index, parent in enumerate(parents, 1):
        clean(parent, f"第 {index} 级父标题", title=True)
    blocks = packet.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise ValueError("blocks 需要非空数组")

    return len(parents), blocks


def paragraphs(packet):
    parent_depth, blocks = validate_structure(packet)
    depth = parent_depth
    counts = [0, 0, 0]
    result = []
    for index, block in enumerate(blocks, 1):
        where = f"第 {index} 段"
        if not isinstance(block, dict):
            raise ValueError(f"{where} 需要对象")
        if block.keys() == {"text"}:
            result.append(Paragraph(clean(block["text"], where)))
            continue

        level = block.get("level")
        if type(level) is not int or not parent_depth < level <= min(3, depth + 1):
            raise ValueError(f"{where} 层级不合法，不能跳级或重写父层")
        if block.keys() == {"level", "title"}:
            content = clean(block["title"], where, title=True)
        elif block.keys() == {"level", "name", "detail"}:
            name = clean(block["name"], where, title=True)
            content = name + "：" + clean(block["detail"], where)
        else:
            raise ValueError(f"{where} 应使用 text、level 与 title 或 level 与 name 和 detail")

        counts[level - 1] += 1
        counts[level:] = [0] * (3 - level)
        depth = level
        result.append(Paragraph(content, level, marker(level, counts[level - 1]), "title" in block))

    if "actual" in packet:
        compare(packet["actual"], [p.prefix + p.text for p in result])
    return result


def render(packet):
    return "\n".join(p.prefix + p.text for p in paragraphs(packet))


def read_packet():
    return json.loads(sys.stdin.buffer.read().decode("utf-8"), object_pairs_hook=unique_fields)


if __name__ == "__main__":
    try:
        data = read_packet()
        sys.stdout.buffer.write((render(data) + "\n").encode("utf-8"))
    except (ValueError, RecursionError) as error:
        sys.exit(f"检查失败，{error}")
