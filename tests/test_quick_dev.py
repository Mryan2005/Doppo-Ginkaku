"""Exercise the quick-dev design boundary with local receipt fixtures, never a live reviewer."""
import json
import os
from pathlib import Path
import sys
import unittest


if __package__:
    from .project_cli import SCRIPTS, SKILLS, digest, run_script, temp_root, write_receipts
else:
    from project_cli import SCRIPTS, SKILLS, digest, run_script, temp_root, write_receipts

HANDOFF = SCRIPTS / "prepare_dev_handoff.py"
DRAFTS = SCRIPTS / "requirement_drafts.py"
DESIGN = """# 词典搜索
## search.retry R001
搜索失败时保留输入，沿用 search.py 的现有查询。
```pseudocode
def retry(query):
    重试查询，失败时保留输入。
test preserves_query:
    when:
        state = retry("词典")
    then:
        assert state.query == "词典"
```

```python
def retry(query: str):
    raise NotImplementedError
```
"""


class QuickDevelopmentTests(unittest.TestCase):
    def setUp(self):
        self.root = temp_root(self)
        self.project = self.root / "词典 project"
        self.project.mkdir()
        self.code = self.project / "search.py"
        self.code.write_text("def search(query): return []\n", encoding="utf-8")
        self.task = self.run_tool(SCRIPTS / "design_intake.py", "new")["task"]
        self.default = Path("docs/requirements") / self.task / "R001/design.md"
        self.items = self.update(0, "失败时保留输入")["items"]
        self.design, self.packet, self.syntax, self.logic, self.bundle = (
            self.root / file for file in ("draft.md", "packet", "syntax", "logic", "bundle")
        )
        self.candidate = {
            "design": DESIGN, "requirements": self.items, "evidence": [],
            "coverage": {"R001": {"section": "search.retry", "tests": ["preserves_query"]}},
        }
        self.receipts()

    def run_tool(self, script, *args, value=None, ok=True, incomplete=False, blocked=False):
        p = run_script(script, "--project", self.project, *args, input=json.dumps(value).encode(),
                       env={**os.environ, "CODEX_HOME": str(self.root / "home")})
        if incomplete or blocked:
            self.assertEqual(p.returncode, 2 if blocked else 1, p.stderr)
            return json.loads(p.stdout)
        if not ok:
            self.assertNotEqual(p.returncode, 0)
            self.assertEqual(p.stdout, b"")
            self.assertNotIn(b"Traceback", p.stderr)
            return
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def update(self, rev, text, status="confirmed"):
        item = {"source": text, "text": text, "status": status}
        if rev:
            item["id"] = "R001"
        return self.run_tool(SCRIPTS / "design_intake.py", "update", self.task, str(rev), value=[item])

    def receipts(self):
        write_receipts(self.design, self.packet, self.syntax, self.logic, self.candidate, threads=("syntax", "logic"))

    def seal(self, *args, ok=True, author="designer"):
        result = self.run_tool(HANDOFF, "--task", self.task, "seal", self.design, self.packet,
                               self.syntax, self.logic, "--mode", "standard", "--designer", author,
                               "--authorization-reference", "combined request", *args, ok=ok)
        if ok:
            self.bundle.write_bytes(json.dumps(result).encode())
        return result

    def verify(self, developer="developer", ok=True):
        return self.run_tool(HANDOFF, "verify", self.bundle, "--expected", digest(self.bundle),
                             "--developer", developer, ok=ok)

    def test_renamed_pdf_or_binary_cannot_be_saved_as_markdown(self):
        for header in ("%PDF-1.7", "\ufeff  %PDF-2.0", "draft\x00"):
            self.candidate["design"] = header + "\n" + DESIGN
            self.receipts()
            self.seal("--save-design", ok=False)
            self.assertFalse((self.project / self.default).exists())

    def test_design_saved_and_rechecked_before_development(self):
        stage = self.run_tool(SKILLS / "project-map/scripts/project_map.py", "context", "--stage", "design")
        self.candidate["project_context"] = stage["project_context"]
        self.receipts()
        original = self.code.read_bytes()
        handoff = self.seal("--save-design")
        self.assertEqual(handoff["intake_revision"], 1)
        self.assertNotIn("pre_edit_context", handoff)
        path = self.project / self.default
        self.assertEqual(path.read_bytes(), self.design.read_bytes())
        self.assertEqual(handoff["design_sha256"], digest(path))
        self.assertEqual(handoff, self.seal("--save-design"))
        ready = self.verify()
        self.assertEqual(ready["verdict"], "ready")
        for result in (handoff, ready):
            self.assertEqual(result["design_file"], self.default.as_posix())
            self.assertEqual(result["design_revision"], 1)
        self.assertEqual(self.code.read_bytes(), original)
        self.verify("designer", ok=False)
        self.verify("logic", ok=False)
        self.code.write_text("def search(query): return None\n")
        self.verify(ok=False)
        self.code.write_bytes(original)
        path.write_text("changed")
        self.verify(ok=False)
        path.unlink()
        self.verify(ok=False)

    def test_unindexed_project_still_detects_changes_before_development(self):
        handoff = self.seal("--save-design")
        self.assertIn("revision", handoff["pre_edit_context"])
        self.assertNotIn("project_context", json.loads(handoff["reviewed_packet"]))
        self.code.write_text("def search(query): return None\n")
        self.verify(ok=False)

    def test_reverted_requirement_still_invalidates_old_revision(self):
        self.seal("--save-design")
        self.update(1, "重试后保留输入")
        self.update(2, "失败时保留输入")
        self.verify(ok=False)

    def test_implementation_runs_against_saved_cases(self):
        self.code.write_text("from types import SimpleNamespace\ndef retry(query): return SimpleNamespace(query='')\n")
        self.seal("--save-design")
        self.assertEqual(self.verify()["verdict"], "ready")
        mapping = self.root / "cases.json"
        mapping.write_text(json.dumps({"R001": {"preserves_query": ["Search#retry"]}}))
        check = self.project / "test_search.py"
        check.write_text("""import sys
from pathlib import Path
from search import retry

assert retry("词典").query == "词典"
Path(sys.argv[1]).write_text('<testsuite><testcase classname="Search" name="retry"/></testsuite>')
""", encoding="utf-8")
        args = (SCRIPTS / "verify_dev_coverage.py", "--map", mapping, "--handoff", self.bundle,
                "--handoff-sha256", digest(self.bundle), "--developer", "developer",
                "--snapshot", "search.py", "--snapshot", "test_search.py",
                "--", sys.executable, "-B", "test_search.py", "{junit}")
        self.assertEqual(self.run_tool(*args, incomplete=True)["test_exit_code"], 1)
        self.code.write_text("""from types import SimpleNamespace

def search(query):
    raise TimeoutError

def retry(query: str):
    try:
        return search(query)
    except TimeoutError:
        return SimpleNamespace(query=query)
""", encoding="utf-8")
        tested = self.run_tool(*args)
        self.assertEqual(tested["status"], "passed")
        self.assertEqual(tested["requirements"]["R001"]["cases"]["preserves_query"]["Search#retry"], "passed")
        original = check.read_text()
        for path, label in ((self.default, "saved design"), (self.default.with_name("wish.md"), "requirement draft")):
            target = self.project / path
            before = target.read_bytes()
            self.assertEqual(tested["snapshot"][path.as_posix()], digest(target))
            check.write_text(original + f"Path({path.as_posix()!r}).write_text('draft changed during test')\n")
            changed = self.run_tool(*args, incomplete=True)
            self.assertEqual(changed["test_exit_code"], 0)
            self.assertIn("stale", changed["diagnostic"])
            stale = self.run_tool(*args, incomplete=True)
            self.assertIsNone(stale["test_exit_code"])
            self.assertIn(label, stale["diagnostic"])
            target.write_bytes(before)

    def test_invalid_reviews_and_unresolved_scope_leave_project_untouched(self):
        self.seal("--save-design", author="syntax", ok=False)
        self.design.write_bytes(b"unreviewed")
        self.seal("--save-design", ok=False)
        self.candidate["coverage"] = {}
        self.receipts()
        self.seal("--save-design", ok=False)
        self.candidate["requirements"] = self.update(1, "待确认", "pending")["items"]
        self.receipts()
        self.seal("--save-design", ok=False)
        self.assertEqual(list(self.project.iterdir()), [self.code])

    def test_project_path_never_overwrites_or_escapes(self):
        target = self.project / "设计 稿" / "搜索.md"
        self.seal("--save-design", "设计 稿/搜索.md")
        self.assertEqual(self.verify()["design_file"], "设计 稿/搜索.md")
        target.write_text("user draft")
        self.seal("--save-design", "设计 稿/搜索.md", ok=False)
        self.assertEqual(target.read_text(), "user draft")
        for arg in ("../out.md", str(self.root / "out.md"), "x.py", "docs/design/plan.pdf", ".git/out.md"):
            with self.subTest(path=arg):
                self.seal("--save-design", arg, ok=False)
        self.assertFalse((self.root / "out.md").exists())
        self.assertFalse((self.project / "x.py").exists())
        self.assertFalse((self.project / ".git").exists())

    def test_symlink_does_not_redirect_design(self):
        try:
            (self.project / "docs").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("cannot create a test symlink")
        self.seal("--save-design", ok=False)
        self.assertFalse((self.root / "design").exists())

    def test_plain_seal_has_no_design_write(self):
        handoff = self.seal()
        self.assertNotIn("design_file", handoff)
        self.assertEqual(handoff["intake_revision"], 1)
        self.assertEqual(self.update(1, "失败时保留输入")["revision"], 1)
        self.assertEqual(self.verify()["verdict"], "ready")
        self.assertEqual(list(self.project.iterdir()), [self.code])

    def test_design_only_revision_updates_original_and_rejects_stale_receipts(self):
        flags = ("--task", self.task, "--save-design")
        self.candidate.update(task=self.task, intake_revision=1)
        self.receipts()
        self.check_receipts(*flags)
        old = self.project / self.default
        wish = old.with_name("wish.md")
        stamp = wish.stat().st_mtime_ns
        update = self.run_tool("design_intake.py", "revise-design", self.task, "1")
        self.assertEqual(update["revision"], 2)
        self.assertEqual(update["changes"], [])
        self.check_receipts(*flags, error="revision")
        self.candidate.update(intake_revision=2, design=DESIGN.replace("词典搜索", "离线词典搜索"))
        self.receipts()
        self.check_receipts(*flags)
        self.assertEqual(wish.stat().st_mtime_ns, stamp)
        self.assertEqual(old.read_bytes(), self.design.read_bytes())
        self.assertEqual(set(old.parent.iterdir()), {old, wish})
        hit, = self.run_tool(DRAFTS, "search", "离线", "--stage", "design")["matches"]
        self.assertEqual((hit["file"], hit["revision"], hit["line"]), (self.default.as_posix(), 2, 1))

    def test_two_modules_are_sealed_together_and_second_design_is_checked(self):
        rows = self.run_tool("design_intake.py", "update", self.task, "1", value=[
            {"source": "取消收藏", "text": "取消收藏后可重试", "status": "confirmed"}])["items"]
        self.run_tool(DRAFTS, "save-wish", self.task, "2", "--module", "查词=R001", "--module", "收藏=R002")
        second = DESIGN.split("\n", 1)[1].replace("R001", "R002").replace("search.retry", "cancel.retry")
        second = second.replace("preserves_query", "preserves_cancel").replace("搜索失败", "取消失败")
        self.candidate.update(task=self.task, intake_revision=2, requirements=rows, design=DESIGN + second)
        self.candidate["coverage"]["R002"] = {"section": "cancel.retry", "tests": ["preserves_cancel"]}
        self.receipts()
        bundle = self.seal("--save-design")
        self.assertEqual(len(bundle["design_files"]), 2)
        folder = self.project / "docs/requirements" / self.task
        one = folder / "查词/R001/design.md"
        two = folder / "收藏/R002/design.md"
        self.assertEqual(one.read_text(), DESIGN)
        self.assertNotIn("preserves_query", two.read_text())
        self.assertIn("preserves_cancel", two.read_text())
        self.assertEqual(self.verify()["design_files"], bundle["design_files"])
        hit, = self.run_tool(DRAFTS, "search", "cancel.retry", "--module", "收藏")["matches"]
        self.assertEqual((hit["line"], hit["id"]), (2, "R002"))
        two.write_text("人工修订")
        self.verify(ok=False)
        self.seal("--save-design", ok=False)
        self.assertEqual(two.read_text(), "人工修订")

    def test_wish_lifecycle_is_local_searchable_and_revision_safe(self):
        item = dict(source="需要导出原文", text="允许上传换行，保留 join_team\n## 不是标题", status="pending")
        self.run_tool("design_intake.py", "update", self.task, "1",
                      value=[dict(item, new_id="R0010"), dict(item, new_id="F/002")])
        save = (DRAFTS, "save-wish", self.task, "2", "--module", "财务  报销=R0010")
        self.assertEqual(len(self.run_tool(*save, "--no-save")["preview"]), 3)
        self.assertEqual(self.run_tool(DRAFTS, "search", "R001")["matches"], [])
        self.assertFalse((self.project / "docs").exists())
        self.run_tool(*save)
        self.assertEqual(self.run_tool(*save)["updated"], 0)
        first, = self.run_tool(DRAFTS, "search", "r001")["matches"]
        self.assertEqual(first["file"], self.default.with_name("wish.md").as_posix())
        hit, = self.run_tool(DRAFTS, "search", "上传", "--module", "财务  报销")["matches"]
        self.assertEqual((hit["id"], hit["line"]), ("R0010", 7))
        for flags in ((), ("--text",)):
            self.assertEqual(len(self.run_tool(DRAFTS, "search", "join_team", *flags)["matches"]), 2)
        self.assertEqual(self.run_tool(DRAFTS, "search", "换行", "--limit", "1")["next_offset"], 1)
        self.assertEqual(self.run_tool(DRAFTS, "reindex")["updated"], 0)
        entry = self.project / hit["file"]
        self.assertIn("待确认", entry.read_text())
        self.assertNotIn("\n## 不是标题", entry.read_text())
        before = (self.project / first["file"]).read_bytes()
        entry.write_text("人工补充")
        self.update(2, "新要求")
        self.run_tool(*save, ok=False)
        self.run_tool(DRAFTS, "save-wish", self.task, "3", ok=False)
        self.assertEqual(entry.read_text(), "人工补充")
        self.assertEqual((self.project / first["file"]).read_bytes(), before)
        self.run_tool(DRAFTS, "search", "R0010", "--text", ok=False)

    def test_reference_gap_follows_the_requirement_and_invalidates_old_design(self):
        intake = SCRIPTS / "design_intake.py"
        comparison = dict(current=dict(source="search.py:1", text="重试前清空关键词"),
                          references=[dict(source="旧版规范 §4", text="失败保留输入"),
                                      dict(source="原型 A", text="仅显示重试入口")],
                          gap="断网后必须重输", direction="先保留输入，避免重填")
        plan = dict(flow="提交 → 断网保留关键词 → 手动重试", modules="搜索页保留输入，查询服务执行重试",
                    rationale="沿用手动重试，避免自动重复提交")
        item = dict(self.items[0], focus=dict(target="搜索", aspect="重试", comparison=comparison), preliminary=plan)
        self.candidate["requirements"] = self.run_tool(intake, "update", self.task, "1", value=[item])["items"]
        preview = self.run_tool(DRAFTS, "save-wish", self.task, "2", "--no-save")["preview"]["R001"]["wish"]
        self.assertFalse((self.project / "docs").exists())
        self.run_tool(DRAFTS, "save-wish", self.task, "2")
        hit, = self.run_tool(DRAFTS, "search", "旧版规范")["matches"]
        wish = self.project / self.default.with_name("wish.md")
        self.assertEqual(hit["file"], self.default.with_name("wish.md").as_posix())
        self.assertEqual(wish.read_text(), preview)
        self.assertFalse((self.project / self.default).exists())
        analysis, proposal = preview.split("## 初步设计")
        for phrase in ("## 需求分析", "搜索", "重试", "search.py:1", "原型 A", comparison["gap"], comparison["direction"]):
            self.assertIn(phrase, analysis)
        for phrase in plan.values():
            self.assertIn(phrase, proposal)
            self.assertNotIn(phrase, analysis)
        self.candidate["design"] = DESIGN.replace("搜索失败时", "**建模** 查询失败后回到可重试状态。\n"
                                                            "**详细设计** 先保留输入，避免重填。搜索失败时")
        self.receipts()
        self.seal("--save-design")
        self.assertEqual(self.verify()["verdict"], "ready")
        self.assertEqual(wish.read_text(), preview)
        detail = (self.project / self.default).read_text()
        self.assertEqual(detail, self.candidate["design"])
        self.assertIn(comparison["direction"], detail)
        wish.write_text(preview.replace("手动重试", "自动重试"))
        self.verify(ok=False)
        wish.write_text(preview)
        self.assertEqual(self.verify()["verdict"], "ready")
        for stage, body, term in (("wish", preview, "查询服务"), ("design", detail, "可重试状态")):
            match, = self.run_tool(DRAFTS, "search", term, "--stage", stage)["matches"]
            self.assertIn(term, body.splitlines()[match["line"] - 1])
        # Changing a reference alone must not reuse the old evidence or approval.
        updated = dict(comparison, references=[dict(source="规范 B", text="失败保留输入")])
        self.run_tool(intake, "update", self.task, "2", value=[dict(item, focus=dict(comparison=updated))])
        self.verify(ok=False)
        self.run_tool(DRAFTS, "save-wish", self.task, "3")
        self.assertIn("规范 B", wish.read_text())
        self.assertNotIn("旧版规范", wish.read_text())
        self.assertEqual(self.run_tool(DRAFTS, "search", "旧版规范")["matches"], [])

    def test_comparison_requires_both_sides_and_does_not_confirm_a_suggestion(self):
        update = ("design_intake.py", "update", self.task)
        evidence = dict(source="旧稿", text="## 仅对比\n保留输入")
        comparison = dict(current=dict(source="search.py:1", text="清空输入"), references=[evidence],
                          gap="重填成本", direction="建议保留输入")
        note = dict(source="对照旧稿", text="考虑保留输入", kind="suggestion", status="pending")
        for patch in (dict(references=[]), dict(references=[dict(text="推断")]), dict(current=None),
                      dict(references=[dict(evidence, text="损坏\x00")]),
                      dict(gap=" "), dict(direction=""), dict(approved=True)):
            focus = dict(target="搜索", comparison={**comparison, **patch})
            self.run_tool(*update, "1", value=[dict(note, focus=focus)], ok=False)
        pending = dict(note, focus=dict(target="搜索", comparison=comparison))
        saved = self.run_tool(*update, "1", value=[pending])["items"][-1]
        self.assertEqual((saved["status"], saved["kind"]), ("pending", "suggestion"))
        self.run_tool(*update, "2", value=[dict(saved, status="confirmed")], ok=False)
        self.run_tool(*update, "2", value=[dict(saved, focus=dict(aspect="排序"))], ok=False)
        self.run_tool(*update, "2", value=[dict(id=saved["id"], source="换成 B", text="清空输入",
                                                kind="outcome", status="confirmed")], ok=False)
        self.run_tool(DRAFTS, "save-wish", self.task, "2")
        path = self.project / self.default.parent.parent / "R002" / "wish.md"
        self.assertNotIn("\n## 仅对比", path.read_text())
        self.run_tool(*update, "2", value=[dict(saved, focus=dict(target="其他", comparison=None))])
        self.run_tool(DRAFTS, "save-wish", self.task, "3")
        self.assertIn("对照旧稿", path.read_text())
        self.assertNotIn("重填成本", path.read_text())

    def test_compare_before_selecting_only_one_reference_feature(self):
        def option(source, feature):
            evidence = dict(current=dict(source="search.py:1", text="失败清空输入"),
                            references=[dict(source=source, text=feature)], gap="用户必须重输或重试",
                            direction="借鉴" + feature)
            return dict(source="对照 A 和 B", text=feature, kind="suggestion", status="pending",
                        focus=dict(target="搜索", keep=["成功路径"], comparison=evidence))

        update = ("design_intake.py", "update", self.task)
        result = self.run_tool(*update, "1", value=[option("A | 手册", "保留输入"), option("B", "自动重试")])
        _, first, second = result["items"]
        compare = (DRAFTS, "compare", self.task)
        table = self.run_tool(*compare, "2", "R003", "R002")["markdown"]
        self.assertLess(table.index("R003"), table.index("R002"))
        for phrase in (r"A \| 手册", "借鉴保留输入", "借鉴自动重试", "search.py:1", "成功路径", "待确认 · 建议"):
            self.assertIn(phrase, table)
        self.assertFalse((self.project / "docs").exists())
        chosen = dict(first, kind="outcome", status="confirmed", source="只选 R002 的保留输入")
        revised = self.run_tool(*update, "2", "--answer-to", "2", value=[chosen])
        self.assertEqual(revised["items"][1:], [chosen, second])
        self.run_tool(*compare, "2", "R002", ok=False)
        self.run_tool(*compare, "3", "R001", ok=False)
        selected = self.run_tool(*compare, "3", "R002")["markdown"]
        self.assertIn("已确认 · 结果", selected)
        self.assertNotIn("自动重试", selected)

    def test_index_pin_and_partial_updates_do_not_hide_changes(self):
        self.run_tool(DRAFTS, "save-wish", self.task, "1")
        index = "docs/requirements/INDEX.md"
        stage = self.run_tool(SKILLS / "project-map/scripts/project_map.py", "context",
                              "--stage", "design", "--file", index)
        self.candidate["project_context"] = stage["project_context"]
        self.receipts()
        self.seal("--save-design")
        self.assertEqual(self.verify()["verdict"], "ready")
        self.code.write_text("def search(query): return None\n")
        self.verify(ok=False)
        self.update(1, "新的失败行为")
        self.run_tool(DRAFTS, "save-wish", self.task, "2")
        old, = self.run_tool(DRAFTS, "search", "R001", "--stage", "design")["matches"]
        self.assertTrue(old["outdated"])
        self.assertEqual((self.project / old["file"]).read_text(), DESIGN)
        self.assertIn("新的失败行为", (self.project / self.default.with_name("wish.md")).read_text())
        (self.project / index).write_text("人工目录")
        self.run_tool(DRAFTS, "reindex", ok=False)
        self.assertEqual((self.project / index).read_text(), "人工目录")

    def handoff_flags(self):
        return ("--handoff", self.bundle, "--handoff-sha256", digest(self.bundle), "--developer", "developer")

    def coverage(self, *, stale=False):
        mapping = self.root / "mapping"
        mapping.write_text(json.dumps({"R001": {"preserves_query": ["retry"]}}))
        runner = "import sys,pathlib;pathlib.Path(sys.argv[1]).write_text('<testsuite><testcase name=\"retry\"/></testsuite>')"
        return self.run_tool("verify_dev_coverage.py", *self.handoff_flags(), "--map", mapping,
                             "--snapshot", "search.py", "--", sys.executable, "-c", runner, "{junit}", incomplete=stale)

    def test_reverted_requirement_blocks_plain_handoff_at_every_stage(self):
        self.seal()
        acceptance = self.coverage()
        self.assertEqual(acceptance["status"], "passed")
        self.update(1, "更改需求")
        self.update(2, "失败时保留输入")
        self.verify(ok=False)
        rejection = self.coverage(stale=True)
        self.assertIsNone(rejection["test_exit_code"])
        self.assertIn("intake revision", rejection["diagnostic"])
        packet = self.root / "change"
        packet.write_text(json.dumps(dict(mode="standard", requirements=self.items, diff="", acceptance=acceptance,
                                          evidence=[dict(source="search.py", text="search")])))
        flags = (*self.handoff_flags(), "--mode", "standard")
        review = self.run_tool("review_dev_change.py", *flags, packet, blocked=True)
        self.assertEqual(review["reviews"], {})
        audit = self.run_tool("verify_delivery.py", *flags, "--packet", packet, blocked=True)
        for result in (review, audit):
            self.assertIn("intake revision", result["diagnostics"][0])
        self.assertEqual(self.seal()["intake_revision"], 3)
        self.assertEqual(self.verify()["verdict"], "ready")

    def test_legacy_and_current_handoffs_recheck_the_full_intake(self):
        handoff = self.seal()
        legacy = dict(handoff)
        legacy.pop("intake_revision", None)
        self.bundle.write_text(json.dumps(legacy))
        self.assertEqual(self.verify()["verdict"], "ready")
        self.assertEqual(self.coverage()["status"], "passed")
        self.run_tool("design_intake.py", "update", self.task, "1",
                      value=[dict(source="取消", text="取消", status="excluded"),
                             dict(source="延期", text="延期", status="deferred")])
        for bundle in (legacy, handoff):
            self.bundle.write_text(json.dumps(bundle))
            self.verify(ok=False)
            rejection = self.coverage(stale=True)
            self.assertIsNone(rejection["test_exit_code"])
            self.assertIn("missing checkpoint requirements: R002, R003", rejection["diagnostic"])

    def test_duplicate_ids_keys_and_noninteger_revisions_are_rejected(self):
        handoff = self.seal()
        for value in (True, None, 1.0, "1"):
            self.bundle.write_text(json.dumps(dict(handoff, intake_revision=value)))
            self.verify(ok=False)
        self.bundle.write_text('{"task": null,' + json.dumps(handoff)[1:])
        self.verify(ok=False)
        self.candidate["requirements"] = self.items * 2
        self.receipts()
        self.seal(ok=False)
        self.candidate["requirements"] = self.items
        self.receipts()
        self.packet.write_bytes(b'{"requirements":[],' + self.packet.read_bytes()[1:])
        logic = json.loads(self.logic.read_bytes())
        self.logic.write_text(json.dumps(dict(logic, sha256=digest(self.packet))))
        self.seal(ok=False)

    def check_receipts(self, *flags, error=None):
        result = run_script("verify_design_receipts.py", self.packet, self.logic, self.syntax, self.design,
                            "--require-tests", "--require-behavior", "--project", self.project, *flags,
                            env={**os.environ, "CODEX_HOME": str(self.root / "home")})
        self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
        if error:
            self.assertIn(error, result.stderr.decode())
            self.assertEqual(result.stdout, b"")
        return result.stdout

    def test_save_complete_design_without_development(self):
        outline = "\n## 页面导图\n- 搜索\n  - 查询失败 → 留在搜索页，保留输入\n"
        self.candidate.update(task=self.task, intake_revision=1, design=DESIGN + outline)
        self.receipts()
        task = ("--task", self.task)
        self.check_receipts(*task)
        self.check_receipts(*task, "--no-save")
        self.assertEqual(list(self.project.iterdir()), [self.code])
        saved = json.loads(self.check_receipts(*task, "--save-design"))
        self.assertEqual(saved, {"design_file": self.default.as_posix(), "design_revision": 1})
        path = self.project / self.default
        self.assertEqual(path.read_bytes(), self.design.read_bytes())
        self.assertEqual({p for p in self.project.rglob("*") if p.is_file()},
                         {self.code, path, path.with_name("wish.md"), self.project / "docs/requirements/INDEX.md"})
        stamp = path.stat().st_mtime_ns
        self.assertEqual(json.loads(self.check_receipts(*task, "--save-design")), saved)
        self.assertEqual(path.stat().st_mtime_ns, stamp)
        path.write_bytes(b"manual edit")
        self.check_receipts(*task, "--save-design", error="saved design differs")
        self.assertEqual(path.read_bytes(), b"manual edit")
        self.assertFalse(self.bundle.exists())

    def test_save_design_stdin_and_explicit_project_path(self):
        self.candidate.update(task=self.task, intake_revision=1)
        self.receipts()
        name = "设计 稿/搜索.md"
        result = run_script("verify_design_receipts.py", self.packet, self.logic, self.syntax, "-",
                            "--project", self.project, "--task", self.task, "--format", "markdown",
                            "--require-behavior", "--require-tests", "--save-design", name,
                            input=self.design.read_bytes(), env={**os.environ, "CODEX_HOME": str(self.root / "home")})
        self.assertEqual(result.returncode, 0, result.stderr)
        saved = json.loads(result.stdout)
        self.assertEqual(saved["design_file"], name)
        self.assertEqual(set(saved["design_files"]), {name, self.default.as_posix()})
        self.assertEqual((self.project / name).read_bytes(), self.design.read_bytes())
        self.assertEqual((self.project / self.default).read_bytes(), self.design.read_bytes())

    def test_design_only_save_rejects_incompatible_flags(self):
        project, task = ("--project", self.project), ("--task", self.task)
        checks = ("--require-tests", "--require-behavior")
        full = (*project, *task, *checks)
        for flags in ((*project, *checks), (*task, *checks), (*project, *task, "--require-tests"),
                      (*project, *task, "--require-behavior"), (*full, "--format", "pseudocode"),
                      (*full, "--dialect", "sqlite"),
                      (*full, "--scope", "section"), (*full, "--artifact", "search.py"), (*full, "--no-save")):
            with self.subTest(flags=flags):
                result = run_script("verify_design_receipts.py", self.packet, self.logic, self.syntax,
                                    self.design, *flags, "--save-design",
                                    env={**os.environ, "CODEX_HOME": str(self.root / "home")})
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, b"")
        self.assertEqual(list(self.project.iterdir()), [self.code])

    def test_design_only_save_needs_bound_current_reviewed_bytes(self):
        save = ("--task", self.task, "--save-design")
        self.check_receipts(*save, error="task and intake_revision")
        self.candidate.update(task=self.task, intake_revision=1)
        self.receipts()
        self.syntax.unlink()
        self.check_receipts(*save, error=self.syntax.name)
        self.receipts()
        self.logic.write_text(json.dumps(dict(json.loads(self.logic.read_bytes()), verdict="coverage-only")))
        self.check_receipts(*save, error="logic review")
        self.receipts()
        self.design.write_bytes(self.design.read_bytes() + b"\n")
        self.check_receipts(*save, error="syntax review")
        self.candidate["design"] = DESIGN + "```pseudocode\n"
        self.receipts()
        self.check_receipts(*save, error="unclosed Markdown")
        self.candidate["design"] = DESIGN
        self.receipts()
        self.update(1, "更改需求")
        self.update(2, "失败时保留输入")
        self.check_receipts(*save, error="intake revision does not match")
        self.assertEqual(list(self.project.iterdir()), [self.code])

    def test_pinned_packet_cannot_be_resealed_after_reverting_or_for_an_identical_task(self):
        self.candidate.update(task=self.task, intake_revision=1)
        self.receipts()
        self.check_receipts("--task", self.task)
        self.seal()
        self.assertEqual(self.verify()["verdict"], "ready")
        original = self.task
        self.task = self.run_tool("design_intake.py", "new")["task"]
        self.assertEqual(self.update(0, "失败时保留输入")["items"], self.items)
        self.check_receipts("--task", self.task, error="task does not match")
        self.seal(ok=False)
        self.task = original
        self.update(1, "更改需求")
        self.update(2, "失败时保留输入")
        self.check_receipts("--task", self.task, "--scope", "section", error="intake revision does not match")
        self.seal("--save-design", ok=False)
        self.assertFalse((self.project / "docs").exists())
        self.candidate["intake_revision"] = 3
        self.receipts()
        self.assertEqual(self.seal()["intake_revision"], 3)

    def test_pinned_packet_requires_both_fields_and_explicit_task(self):
        original = self.candidate
        for pin in (dict(task=self.task), dict(intake_revision=1), dict(task=self.task, intake_revision=True)):
            self.candidate = {**original, **pin}
            self.receipts()
            self.seal(ok=False)
        self.candidate.update(task=self.task, intake_revision=1)
        self.receipts()
        self.check_receipts(error="provide --project and --task")
        self.run_tool(HANDOFF, "seal", self.design, self.packet, self.syntax, self.logic,
                      "--designer", "designer", "--authorization-reference", "combined request", ok=False)
