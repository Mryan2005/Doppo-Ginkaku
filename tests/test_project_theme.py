import hashlib
import json
import os
import unittest

if __package__:
    from .project_cli import ProjectCliTests, SCRIPTS
else:
    from project_cli import ProjectCliTests, SCRIPTS


THEME = {
    "name": "海蓝",
    "default": "light",
    "modes": {"light": {
        "background": "#FFFFFF", "surface": "#FFFFFF", "text": "#000000",
        "muted": "#333333", "accent": "#004466", "onAccent": "#FFFFFF",
    }},
}
LOW_CONTRAST = {**THEME, "modes": {"light": {**THEME["modes"]["light"], "text": "#FFFFFF"}}}


class ProjectThemeTests(ProjectCliTests):
    def theme(self, *args, **kwargs):
        return self.invoke_json("project_theme.py", *args, **kwargs)

    def test_show_before_first_write_creates_nothing(self):
        self.assertEqual(self.theme("show"), {"revision": 0, "theme": None})
        self.assertFalse(self.home.exists())

    def test_interrupted_first_write_allows_read_and_retry(self):
        key = hashlib.sha256(os.fsencode(self.project.resolve())).hexdigest()
        path = self.home / "software-development-framework/design" / key / "state.sqlite3"
        path.parent.mkdir(parents=True)
        path.touch()
        self.assertEqual(self.theme("show"), {"revision": 0, "theme": None})
        self.assertEqual(self.invoke_json("design_experience.py", "--scope", "design", "list"),
                         {"revision": 0, "records": []})
        self.assertEqual(path.stat().st_size, 0)
        self.assertEqual(self.theme("set", "0", value=THEME), {"revision": 1, "theme": THEME})

    def test_theme_persists_by_resolved_project_path(self):
        saved = {"revision": 1, "theme": THEME}
        self.assertEqual(self.theme("set", "0", value=THEME), saved)
        self.assertTrue(self.home.is_dir())
        self.assertEqual(self.theme("show", project="../app"), saved)
        self.assertEqual(self.theme("show", project=self.other), {"revision": 0, "theme": None})
        other_theme = {**THEME, "name": "晴天"}
        self.theme("set", "0", project=self.other, value=other_theme)
        self.assertEqual(self.theme("show"), saved)
        cleared = {"revision": 2, "theme": None}
        self.assertEqual(self.theme("reset", "1"), cleared)
        self.assertEqual(self.theme("show"), cleared)
        self.assertEqual(self.theme("show", project=self.other), {"revision": 1, "theme": other_theme})

    def test_reset_theme_and_clear_theme_feedback_are_independent(self):
        feedback = ("design_experience.py", "--scope", "theme")
        query = {"tags": ["mobile"], "context": {"app": "reader"}}
        record = dict(tags=query["tags"], id="a", choice="dark", outcome="accepted", evidence="用户确认",
                      source={"kind": "user", "ref": "reader/R2"}, applies_to=query["context"])
        self.theme("set", "0", value=THEME)
        self.invoke_json(*feedback, "record", "0", value=record)
        ranked = self.invoke_json(*feedback, "rank", value=query)
        self.assertEqual(ranked["matches"], 1)
        self.theme("reset", "1")
        self.assertEqual(self.invoke_json(*feedback, "rank", value=query), ranked)
        saved = self.theme("set", "2", value=THEME)
        self.invoke_json(*feedback, "clear", "1")
        self.assertEqual(self.theme("show"), saved)

    def test_invalid_and_stale_updates_preserve_theme_and_revision(self):
        saved = self.theme("set", "0", value=THEME)
        self.theme("set", "1", value=LOW_CONTRAST, error="contrast")
        self.assertEqual(self.theme("show"), saved)
        self.theme("set", "0", value={**THEME, "name": "过期"}, error="stale revision")
        self.theme("reset", "0", error="stale revision")
        self.assertEqual(self.theme("show"), saved)

    def test_theme_is_a_concept_design_but_does_not_supply_behavior(self):
        content = json.dumps(THEME)
        markdown = f"```theme\n{content}\n```\n"
        self.invoke("check_design_syntax.py", "--format", "theme", "-", content=content)
        self.invoke("check_design_syntax.py", "-", content=markdown)
        self.invoke("check_design_syntax.py", "--require-behavior", "-", content=markdown,
                    error="needs behavior")

    def test_theme_example_in_a_no_save_design_with_ui_and_acceptance(self):
        guide = (SCRIPTS.parent / "references/design-theme.md").read_text(encoding="utf-8")
        palette = guide.split("```theme\n", 1)[1].split("```", 1)[0]
        design = (
            f"## reader R001\n```theme\n{palette}```\n"
            "```ui\n<文本 绑定样式 definition>释义</文本>\n```\n"
            "```pseudocode\n系统明暗模式变化时，更新释义区主题。\n"
            "test switch_mode:\n    执行：\n        将系统切换为深色模式。\n"
            "    验证：\n        验证释义正文切换到深色主题的文字颜色。\n```\n"
        )
        candidate = {
            "design": design, "evidence": [],
            "requirements": [{"id": "R001", "source": "跟随系统", "text": "跟随系统明暗模式", "status": "confirmed"}],
            "coverage": {"R001": {"section": "reader", "tests": ["switch_mode"]}},
        }
        receipt = self.invoke("review_design_logic.py", "--check-coverage", "--require-behavior",
                              "--require-tests", "-", content=json.dumps(candidate))
        self.assertEqual(json.loads(receipt)["verdict"], "coverage-only")
        self.assertFalse(self.home.exists())

    def test_valid_ui_does_not_mask_invalid_theme(self):
        content = json.dumps(LOW_CONTRAST)
        markdown = f"```ui\n<main>Preview</main>\n```\n```theme\n{content}\n```\n"
        self.invoke("check_design_syntax.py", "-", content=markdown, error="-:5: light contrast")
        self.invoke("check_design_syntax.py", "--format", "theme", "-", content=content, error="contrast")


if __name__ == "__main__":
    unittest.main()
