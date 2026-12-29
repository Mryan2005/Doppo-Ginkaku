"""Check the actual DOCX package, style links, content and non-overwriting export."""

import json
from pathlib import Path
import subprocess
import sys
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

if __package__:
    from .project_cli import SKILLS, temp_root
else:
    from project_cli import SKILLS, temp_root


SKILL = SKILLS / "graduation-docs"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def val(element, name):
    return element.find(W + name).get(W + "val")


class GraduationWordTests(unittest.TestCase):
    def setUp(self):
        self.root = temp_root(self)

    def export(self, packet, target="正文.docx", *, error=False):
        source = packet if isinstance(packet, str) else json.dumps(packet, ensure_ascii=False)
        command = [sys.executable, "-B", SKILL / "scripts/word_body.py", "--out", target]
        proc = subprocess.run(command, input=source, capture_output=True, encoding="utf-8", cwd=self.root)
        if error:
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(proc.stdout, "")
            return proc.stderr
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with ZipFile(self.root / target) as package:
            self.assertIsNone(package.testzip())
            self.assertEqual(set(package.namelist()), {
                "[Content_Types].xml", "_rels/.rels", "word/_rels/document.xml.rels",
                "word/document.xml", "word/numbering.xml", "word/styles.xml",
            })
            parts = {name: ET.fromstring(package.read(name)) for name in package.namelist()}
        for name in ("_rels/.rels", "word/_rels/document.xml.rels"):
            for rel in parts[name]:
                self.assertIsNone(rel.get("TargetMode"))
                self.assertIn(("word/" if name.startswith("word") else "") + rel.get("Target"), parts)
        return [parts[f"word/{part}.xml"] for part in ("document", "numbering", "styles")]

    def test_documented_example_has_native_numbering_and_linked_styles(self):
        guide = (SKILL / "references/format.md").read_text(encoding="utf-8")
        doc, numbering, styles = self.export(guide.split("<<'JSON'\n")[1].split("\nJSON")[0])
        paragraphs = doc.findall(f".//{W}p")
        self.assertEqual([p.find(f".//{W}t").text for p in paragraphs],
                         ["研究内容", "功能设计", "任务管理：支持设置截止时间。", "提醒设置",
                          "学生可以在截止前调整提醒时间。"])
        self.assertEqual([p.find(f"{W}pPr/{W}keepNext") is not None for p in paragraphs],
                         [True, True, False, True, False])
        self.assertEqual([val(p.find(W+"pPr"), "pStyle") for p in paragraphs],
                         ["Heading1", "Heading2", "Heading3", "Heading3", "Body"])
        self.assertIsNone(paragraphs[-1].find(f".//{W}numPr"))
        self.assertEqual(val(numbering.find(f'{W}num[@{W}numId="1"]'), "abstractNumId"), "0")
        levels = numbering.findall(f'{W}abstractNum[@{W}abstractNumId="0"]/{W}lvl')
        self.assertEqual([val(level, "numFmt") for level in levels], ["chineseCountingThousand", "decimal", "decimal"])
        self.assertEqual([val(level, "lvlText") for level in levels], ["%1、", "%2.", "（%3）"])
        self.assertEqual([val(level, "suff") for level in levels], ["nothing", "space", "nothing"])
        self.assertEqual([val(level, "lvlRestart") for level in levels[1:]], ["1", "2"])
        for i, level in enumerate(levels):
            style_id = val(level, "pStyle")
            self.assertEqual(style_id, f"Heading{i + 1}")
            self.assertEqual(level.get(W+"ilvl"), str(i))
            self.assertEqual(val(level, "start"), "1")
            indent = level.find(f".//{W}ind")
            self.assertEqual(indent.get(W+"left"), indent.get(W+"hanging"))
            self.assertEqual(indent.get(W+"left"), ["420", "210", "525"][i])
            style = styles.find(f'{W}style[@{W}styleId="{style_id}"]')
            self.assertEqual(val(style.find(W+"pPr"), "outlineLvl"), str(i))
            self.assertEqual(style.find(f".//{W}b") is not None, i == 1)
            self.assertIsNotNone(style.find(W+"qFormat"))
            self.assertIsNotNone(style.find(f".//{W}keepLines"))
            num = style.find(f".//{W}numPr")
            self.assertEqual((val(num, "numId"), val(num, "ilvl")), ("1", str(i)))

    def test_changing_heading_style_also_changes_the_numbering_level(self):
        blocks = [{"level": n, "title": t} for n, t in (
            (1, "研究内容"), (2, "功能设计"), (3, "任务管理"), (2, "改为一级标题"), (3, "改为二级标题"))]
        doc, numbering, styles = self.export({"blocks": blocks})
        self.assertIsNone(doc.find(f".//{W}numPr"), "direct numbering overrides a changed paragraph style")
        for i, p in enumerate(doc.findall(f".//{W}p")[-2:]):
            style_id = f"Heading{i + 1}"
            p.find(f"{W}pPr/{W}pStyle").set(W+"val", style_id)
            style = styles.find(f'{W}style[@{W}styleId="{val(p.find(W+"pPr"), "pStyle")}"]')
            index = val(style.find(f".//{W}numPr"), "ilvl")
            level = numbering.find(f'.//{W}lvl[@{W}ilvl="{index}"]')
            self.assertEqual((val(level, "pStyle"), val(level, "lvlText")), (style_id, ["%1、", "%2."][i]))

    def test_wide_numbering_adjusts_wrapping_only_until_the_next_restart(self):
        first = {"level": 1, "title": "研究内容"}
        second = {"level": 2, "title": "研究方法"}
        third = {"level": 3, "name": "操作步骤", "detail": "记录不同场景下的预约状态。" * 5}
        blocks = [first] * 11 + [second] * 10 + [third] * 10 + [second, third, first, second, third]
        doc, _, _ = self.export({"blocks": blocks})
        self.assertIsNone(doc.find(f".//{W}numPr"))
        overrides = []
        for p in doc.findall(f".//{W}p"):
            indent = p.find(f"{W}pPr/{W}ind")
            if indent is not None:
                self.assertEqual(indent.get(W+"left"), indent.get(W+"hanging"))
            overrides.append(int(indent.get(W+"left")) if indent is not None else None)
        self.assertEqual(overrides, [None] * 10 + [630] + [None] * 9 + [315] + [None] * 9 +
                         [630, 315, None, 630, None, None])

    def test_prose_only_preserves_data_and_escapes_markup(self):
        text = '1.5 秒，A & B < C，</w:t> "原始值" 42。'
        doc, _, styles = self.export({"blocks": [{"text": text}]})
        self.assertEqual(doc.find(f".//{W}t").text, text)
        self.assertIsNone(doc.find(f".//{W}numPr"))
        size = doc.find(f".//{W}pgSz")
        self.assertEqual((size.get(W+"w"), size.get(W+"h")), ("11906", "16838"))
        body = styles.find(f'{W}style[@{W}styleId="Body"]/{W}pPr')
        self.assertIsNotNone(styles.find(f'{W}style[@{W}styleId="Body"]/{W}qFormat'))
        self.assertEqual(val(body, "jc"), "both")
        self.assertEqual(body.find(W+"ind").get(W+"firstLineChars"), "200")
        normal = styles.find(f'{W}style[@{W}styleId="Normal"]')
        self.assertEqual(val(normal.find(W+"pPr"), "overflowPunct"), "1")
        self.assertEqual(normal.find(f".//{W}spacing").get(W+"line"), "360")
        self.assertEqual(val(normal.find(W+"rPr"), "sz"), "21")

    def test_rejected_input_leaves_no_files(self):
        for packet in ("{", {"blocks": [{"text": "无效\ufffe字符"}]},
                       {"parents": ["栏目"], "blocks": [{"level": 2, "title": "部分"}]},
                       {"blocks": [{"level": 1, "title": "独立标题："}]},
                       {"blocks": [{"level": 1, "title": "标题"}, {"level": 3, "title": "跳级"}]},
                       {"blocks": [{"text": "正文"}], "actual": "不同"}):
            with self.subTest(packet=packet):
                self.export(packet, error=True)
        self.export({"blocks": [{"text": "正文"}]}, "原件.doc", error=True)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_existing_file_and_dangling_symlink_remain_untouched(self):
        packet = {"blocks": [{"text": "正文"}]}
        original = self.root / "原件.docx"
        original.write_bytes(b"original")
        self.export(packet, original, error=True)
        self.assertEqual(original.read_bytes(), b"original")
        link = self.root / "快捷方式.docx"
        try:
            link.symlink_to(Path("未创建.docx"))
        except OSError:
            self.skipTest("Symlinks unavailable")
        self.export(packet, link, error=True)
        self.assertTrue(link.is_symlink())
        self.assertEqual(set(self.root.iterdir()), {original, link})
