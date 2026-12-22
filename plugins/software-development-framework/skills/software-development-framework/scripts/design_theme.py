"""Validate a JSON theme as data, without resolving or executing token values."""

import json
import re

from syntax_options import syntax_error

KEY = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}")
COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
ROLES = {"background", "surface", "text", "muted", "accent", "onAccent"}
PAIRS = (
    ("text", "background"), ("text", "surface"),
    ("muted", "background"), ("muted", "surface"),
    ("onAccent", "accent"),
)


def _luminance(color):
    if not isinstance(color, str) or not COLOR.fullmatch(color):
        raise ValueError("expected #RRGGBB")

    def linear(start):
        channel = int(color[start:start + 2], 16) / 255
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    return 0.2126 * linear(1) + 0.7152 * linear(3) + 0.0722 * linear(5)


def contrast_ratio(first: str, second: str) -> float:
    """Return the unrounded WCAG 2.2 contrast ratio of two opaque sRGB colors."""
    dark, light = sorted((_luminance(first), _luminance(second)))
    return (light + 0.05) / (dark + 0.05)


def _plain(value):
    return isinstance(value, str) and bool(value.strip()) and value.isprintable()


def _reject_constant(value):
    raise SyntaxError(f"invalid JSON constant {value}")


def validate_theme(text: str) -> dict:
    """Return the original theme data, rejecting duplicate keys and invalid roles."""
    if not isinstance(text, str):
        raise SyntaxError("expected decoded JSON theme text")
    offsets = {}

    def fail(message, *path):
        line = text.count("\n", 0, offsets.get(path, 0)) + 1
        raise syntax_error(message, line)

    theme = _decode_theme(text, offsets, fail)
    modes = _validate_modes(theme, fail)
    _validate_tokens(theme, fail)
    _validate_colors(modes, fail)
    return theme


def _decode_theme(text, offsets, fail):
    # JSONDecoder provides positions for parse errors only. Match complete strings
    # in source order to locate keys, including escaped names and repeated roles.
    keys = (m.start() for m in re.finditer(r'"[^"\\]*(?:\\.[^"\\]*)*"(\s*:)?', text) if m[1])

    def unpack(value, path=()):
        if isinstance(value, list):
            return [unpack(child, (*path, index)) for index, child in enumerate(value)]
        if not isinstance(value, tuple):
            return value
        result = {}
        for key, child in value:
            child_path = (*path, key)
            offsets[child_path] = next(keys)
            if key in result:
                fail(f"duplicate theme key {key!r}", *child_path)
            result[key] = unpack(child, child_path)
        return result

    try:
        # Preserve object pairs until duplicate checking. Arrays remain lists.
        return unpack(json.loads(text, object_pairs_hook=tuple, parse_constant=_reject_constant))
    except json.JSONDecodeError as error:
        raise SyntaxError(f"invalid theme JSON: {error.msg}", ("", error.lineno, error.colno, "")) from error
    except (ValueError, RecursionError) as error:
        raise SyntaxError(f"invalid theme JSON: {error}") from error


def _validate_modes(theme, fail):
    if not isinstance(theme, dict):
        fail("theme must be a JSON object")
    for key in theme:
        if key not in {"name", "default", "modes", "tokens"}:
            fail(f"unknown theme field {key!r}", key)
    if not _plain(theme.get("name")) or len(theme["name"]) > 80:
        fail("theme name must be 1 to 80 printable characters", "name")
    default = theme.get("default")
    if default not in ("light", "dark", "system"):
        fail("theme default must be light, dark, or system", "default")
    modes = theme.get("modes")
    if not isinstance(modes, dict) or not modes or modes.keys() - {"light", "dark"}:
        fail("theme modes must contain light and/or dark only", "modes")
    required = {"light", "dark"} if default == "system" else {default}
    if not required <= modes.keys():
        fail(f"default {default} requires modes: {', '.join(sorted(required))}", "default")
    return modes


def _validate_tokens(theme, fail):
    tokens = theme.get("tokens", {})
    if not isinstance(tokens, dict):
        fail("theme tokens must be an object", "tokens")
    for key, value in tokens.items():
        if not KEY.fullmatch(key) or not _plain(value):
            fail(f"invalid token {key!r}, expected a short key and nonblank printable text", "tokens", key)


def _validate_colors(modes, fail):
    roles = None
    for mode, colors in modes.items():
        if not isinstance(colors, dict):
            fail(f"{mode} must be an object of color roles", "modes", mode)
        missing = ROLES - colors.keys()
        if missing:
            fail(f"{mode} missing color roles: {', '.join(sorted(missing))}", "modes", mode)
        if roles is not None and roles != colors.keys():
            different = ", ".join(sorted(roles ^ colors.keys()))
            fail(f"light and dark need the same color roles, differing: {different}", "modes", mode)
        roles = colors.keys()
        for key, color in colors.items():
            if not KEY.fullmatch(key) or not isinstance(color, str) or not COLOR.fullmatch(color):
                fail(f"invalid {mode} color {key!r}, expected a role and #RRGGBB", "modes", mode, key)
        for foreground, background in PAIRS:
            if contrast_ratio(colors[foreground], colors[background]) < 4.5:
                fail(f"{mode} contrast for {foreground} against {background} must be at least 4.5:1",
                     "modes", mode, foreground)
