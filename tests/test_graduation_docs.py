"""Exercise the graduation outline renderer and plain-text readback checks."""

import json
import subprocess
import sys
import unittest

if __package__:
    from .project_cli import SKILLS, temp_root
else:
    from project_cli import SKILLS, temp_root


SKILL = SKILLS / "graduation-docs"
SCRIPT = SKILL / "scripts/plain_text.py"
FIRST = {"level": 1, "title": "研究内容"}
SECOND = {"level": 2, "title": "功能设计"}
INLINE = {"level": 3, "name": "任务管理", "detail": "支持设置截止时间。"}


class GraduationDocsTests(unittest.TestCase):
    def setUp(self):
        self.root = temp_root(self)

    def invoke(self, packet, *, error=False):
        source = packet if isinstance(packet, str) else json.dumps(packet, ensure_ascii=False)
        result = subprocess.run([sys.executable, "-B", SCRIPT], cwd=self.root, input=source,
                                capture_output=True, encoding="utf-8")
        self.assertEqual(list(self.root.iterdir()), [])
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(result.stdout, "")
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(result.stderr)
        return result.stdout

    def test_published_example_runs(self):
        guide = (SKILL / "references/plain-text.md").read_text(encoding="utf-8")
        packet = guide.split("```json\n")[1].split("```")[0]
        expected = guide.split("```text\n")[1].split("```")[0]
        self.assertEqual(self.invoke(packet), expected)

    def test_restart_after_each_parent_and_preserve_data(self):
        blocks = [FIRST, SECOND, INLINE, {"level": 3, "title": "如何更新提醒？"},
                  {"text": "1.5 秒后，12:30 的记录仍含（1）及 1）两种写法。"},
                  {"level": 2, "title": "边界"}, {"level": 3, "title": "时间"},
                  {"level": 1, "title": "测试"}, {"level": 2, "title": "通知"},
                  {"level": 3, "name": "观察", "detail": "12:30 记录 2.5 秒。"}]
        self.assertEqual(self.invoke({"blocks": blocks}),
                         "一、研究内容\n1. 功能设计\n（1）任务管理：支持设置截止时间。\n"
                         "（2）如何更新提醒？\n1.5 秒后，12:30 的记录仍含（1）及 1）两种写法。\n"
                         "2. 边界\n（1）时间\n二、测试\n1. 通知\n（1）观察：12:30 记录 2.5 秒。\n")

    def test_single_field_ancestors_and_unnumbered_paragraphs(self):
        self.assertEqual(self.invoke({"parents": ["研究内容"], "blocks": [SECOND, INLINE]}),
                         "1. 功能设计\n（1）任务管理：支持设置截止时间。\n")
        self.assertEqual(self.invoke({"parents": ["研究内容", "功能设计"], "blocks": [INLINE]}),
                         "（1）任务管理：支持设置截止时间。\n")
        self.assertEqual(self.invoke({"blocks": [{"text": "原样保留 3.2% 和 A B。"}]}),
                         "原样保留 3.2% 和 A B。\n")

    def test_no_skipping_levels_or_rewriting_field_heading(self):
        for packet in ({"blocks": [SECOND]}, {"blocks": [FIRST, {"text": "说明"}, INLINE]},
                       {"blocks": [FIRST, SECOND, FIRST, INLINE]},
                       {"parents": ["栏目"], "blocks": [FIRST]},
                       {"parents": ["栏目", "小节"], "blocks": [SECOND]},
                       {"parents": ["栏目", "小节", "细节"], "blocks": [INLINE]},
                       {"parents": [""], "blocks": [SECOND]}):
            with self.subTest(packet=packet):
                self.invoke(packet, error=True)

    def test_invalid_block_fails_without_partial_output(self):
        for bad in ({"text": ""}, {"text": "　缩进"}, {"text": "换\n行"}, {"text": "制\t表"},
                    {"text": "\u200b缩进"}, {"text": "文\u2028字"}, {"text": "（1）说明"},
                    dict(FIRST, level=True), dict(FIRST, level=1.0), dict(FIRST, level=4),
                    dict(INLINE, detail=""), dict(INLINE, detail="：说明"), dict(INLINE, name="名称:"),
                    dict(INLINE, name="名称 "), dict(INLINE, detail=" 说明"), dict(INLINE, title="重叠"),
                    {"level": 3, "name": "遗漏"}):
            with self.subTest(bad=bad):
                self.invoke({"blocks": [FIRST, SECOND, bad]}, error=True)
        for title in ("标题：", "标题:", "标题：说明", "标题: 说明", "一、标题", "1. 标题",
                      "（一）标题", "1）标题", "（1）标题", "(1)标题", "1)标题", "１．标题"):
            with self.subTest(title=title):
                self.invoke({"blocks": [dict(FIRST, title=title)]}, error=True)

    def test_compare_readback_without_repair_or_whitespace_trimming(self):
        packet = {"blocks": [FIRST, SECOND, INLINE]}
        expected = "一、研究内容\n1. 功能设计\n（1）任务管理：支持设置截止时间。"
        for actual in (expected, expected.replace("\n", "\r\n") + "\r\n"):
            self.assertEqual(self.invoke(dict(packet, actual=actual)), expected + "\n")
        for before, after in (("1. ", "1."), ("1. ", "1）"), ("（1）", "（一）"), ("（1）", "（2）"),
                              ("（1）", "（1） "), ("1. ", "  1. "), ("：", " "), ("：", "： "),
                              ("：", ":"), ("功能设计", "功能设计："), ("。", "。\n\n")):
            with self.subTest(after=after):
                self.invoke(dict(packet, actual=expected.replace(before, after)), error=True)
        self.invoke(dict(packet, actual=expected.split("\n")[0]), error=True)

    def test_invalid_input_or_ambiguous_structure(self):
        for packet in ("{", "null", '{"blocks":[],"blocks":[{"text":"覆盖"}]}',
                       {"blocks": []}, {"blocks": [FIRST], "actual": None},
                       {"blocks": [FIRST], "parent": "错误字段"}):
            with self.subTest(packet=packet):
                self.invoke(packet, error=True)

    def test_chinese_numbering_limits(self):
        lines = self.invoke({"blocks": [FIRST] * 99}).splitlines()
        self.assertEqual([lines[i - 1] for i in (10, 11, 20, 99)],
                         ["十、研究内容", "十一、研究内容", "二十、研究内容", "九十九、研究内容"])
        self.invoke({"blocks": [FIRST] * 100}, error=True)
