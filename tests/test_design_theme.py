import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


SCRIPTS = (Path(__file__).resolve().parents[1]
           / "plugins/software-development-framework/skills/software-development-framework/scripts")
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    from design_theme import contrast_ratio, validate_theme


LIGHT = {
    "background": "#FFFFFF", "surface": "#fafafa", "text": "#111111",
    "muted": "#555555", "accent": "#003399", "onAccent": "#FFFFFF",
}
DARK = {
    "background": "#000000", "surface": "#101010", "text": "#fEfEfE",
    "muted": "#BBBBBB", "accent": "#99CCFF", "onAccent": "#000000",
}


class DesignThemeTests(unittest.TestCase):
    def setUp(self):
        self.theme = {"name": "墨蓝", "default": "light", "modes": {"light": LIGHT}}

    def test_preserves_text_and_supports_shared_extra_roles(self):
        self.theme.update(
            default="system",
            modes={"dark": dict(DARK, border="#505050"), "light": dict(LIGHT, border="#cccccc")},
            tokens={"font.body": '"思源黑体", sans-serif', "space-2": " 8px ", "radius": "0.2rem"},
        )
        for default in ("system", "light", "dark"):
            with self.subTest(default=default):
                self.theme["default"] = default
                self.assertEqual(validate_theme(json.dumps(self.theme, ensure_ascii=False)), self.theme)

    def test_single_modes_and_name_limit(self):
        for mode, colors in (("light", LIGHT), ("dark", DARK)):
            self.theme.update(name="墨" * 80, default=mode, modes={mode: colors})
            self.assertEqual(validate_theme(json.dumps(self.theme)), self.theme)

    def test_invalid_json_and_duplicate_keys_report_source_line(self):
        for text, message, line in (
            ('{\n  "name": "Ink",\n}', "JSON", 3),
            ('{"name":"Ink",\n"name":"Paper"}', "duplicate", 2),
            ('{"tokens": {"space":"1",\n"space":"2"}}', "duplicate", 2),
            ('{"tokens":[{"x":"1",\n"x":"2"}]}', "duplicate", 2),
            (r'{"modes":{"light":{"text":"#000000","t\u0065xt":"#333333"}}}', "duplicate", 1),
            ('{"modes":{"light":{},\n"light":{}}}', "duplicate", 2),
        ):
            with self.subTest(text=text), self.assertRaisesRegex(SyntaxError, message) as error:
                validate_theme(text)
            self.assertEqual(error.exception.lineno, line)
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant), self.assertRaisesRegex(SyntaxError, "JSON"):
                validate_theme('{"name":' + constant + '}')

    def test_invalid_fields_and_missing_modes(self):
        for theme in (
            None, [], "plain", {}, {"name": "Ink"}, dict(self.theme, extra="x"),
            *(dict(self.theme, name=name) for name in (None, 1, {}, "", "  ", "x\ny", "x" * 81)),
            *(dict(self.theme, default=mode) for mode in (None, {}, "system", "dark", "auto")),
            *(dict(self.theme, modes=modes) for modes in
              (None, {}, [], {"light": None}, {"dark": DARK}, {"light": LIGHT, "sepia": DARK})),
        ):
            with self.subTest(theme=theme), self.assertRaises(SyntaxError):
                validate_theme(json.dumps(theme))

    def test_tokens_are_flat_printable_strings_with_short_keys(self):
        for tokens in (
            None, [], {" ": "serif"}, {"0font": "serif"}, {"x" * 65: "y"},
            *({"font": value} for value in (None, 8, {}, ["serif"], "", "  ", "a\nb", "x\x00")),
        ):
            with self.subTest(tokens=tokens), self.assertRaises(SyntaxError):
                validate_theme(json.dumps(dict(self.theme, tokens=tokens)))

    def test_all_roles_are_required_and_custom_roles_must_match(self):
        for role in LIGHT:
            colors = LIGHT.copy()
            del colors[role]
            with self.subTest(role=role), self.assertRaisesRegex(SyntaxError, role):
                validate_theme(json.dumps(dict(self.theme, modes={"light": colors})))
        self.theme["modes"]["dark"] = dict(DARK, border="#343434")
        with self.assertRaisesRegex(SyntaxError, "same color roles.*border"):
            validate_theme(json.dumps(self.theme))

    def test_custom_roles_use_the_same_key_format_as_tokens(self):
        self.theme["modes"]["light"] = {**LIGHT, "border-1.focus": "#AABBCC"}
        self.assertEqual(validate_theme(json.dumps(self.theme)), self.theme)
        self.theme["modes"]["light"]["border 2"] = "#AABBCC"
        with self.assertRaisesRegex(SyntaxError, "border 2"):
            validate_theme(json.dumps(self.theme))

    def test_requires_opaque_hex_even_for_extra_colors(self):
        for value in ("#fff", "#112233FF", "000000", "#12345g", "#ffffff ", None, 0):
            self.theme["modes"]["light"] = dict(LIGHT, border=value)
            with self.subTest(value=value), self.assertRaisesRegex(SyntaxError, "light.*border.*#RRGGBB"):
                validate_theme(json.dumps(self.theme))

    def test_contrast_is_symmetric_and_threshold_is_not_rounded(self):
        self.assertEqual(contrast_ratio("#ffffff", "#000000"), 21)
        self.assertEqual(contrast_ratio("#010101", "#010101"), 1)
        self.assertAlmostEqual(contrast_ratio("#ffffff", "#348800"), 4.49902631194)
        self.assertAlmostEqual(contrast_ratio("#348800", "#ffffff"), 4.49902631194)
        self.theme["modes"]["light"] = dict(LIGHT, accent="#348800")
        with self.assertRaisesRegex(SyntaxError, "light.*onAccent.*accent.*4.5"):
            validate_theme(json.dumps(self.theme))
        self.theme["modes"]["light"]["accent"] = "#338800"
        self.assertEqual(validate_theme(json.dumps(self.theme)), self.theme)

    def test_each_contrast_pair_in_nondefault_mode_reports_its_own_line(self):
        self.theme["name"] = 'Test "text": "quoted"'
        for foreground in ("text", "muted"):
            for background in ("background", "surface"):
                colors = dict(DARK, background="#000000", surface="#000000", **{foreground: "#777777"})
                colors[background] = "#222222"
                self.theme["modes"]["dark"] = colors
                text = json.dumps(self.theme, indent=2)
                line = text.count("\n", 0, text.rindex(f'"{foreground}"')) + 1
                with self.subTest(pair=(foreground, background)), self.assertRaisesRegex(
                    SyntaxError, f"dark.*{foreground}.*{background}"
                ) as error:
                    validate_theme(text)
                self.assertEqual(error.exception.lineno, line)


if __name__ == "__main__":
    unittest.main()
