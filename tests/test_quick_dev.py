"""Exercise the quick-dev design boundary with local receipt fixtures, never a live reviewer."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SKILLS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills"
SCRIPTS = SKILLS / "software-development-framework/scripts"
HANDOFF = SCRIPTS / "prepare_dev_handoff.py"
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


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class QuickDevelopmentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "词典 project"
        self.project.mkdir()
        self.code = self.project / "search.py"
        self.code.write_text("def search(query): return []\n", encoding="utf-8")
        self.task = self.run_tool(SCRIPTS / "design_intake.py", "new")["task"]
        self.default = Path("docs/design") / f"{self.task}-r1.md"
        self.items = self.update(0, "失败时保留输入")["items"]
        self.design, self.packet, self.syntax, self.logic, self.bundle = (
            self.root / file for file in ("draft.md", "packet", "syntax", "logic", "bundle")
        )
        self.candidate = {
            "design": DESIGN, "requirements": self.items, "evidence": [],
            "coverage": {"R001": {"section": "search.retry", "tests": ["preserves_query"]}},
        }
        self.receipts()

    def run_tool(self, script, *args, value=None, ok=True, incomplete=False):
        p = subprocess.run([sys.executable, "-B", script, "--project", self.project, *args],
                           env={**os.environ, "CODEX_HOME": str(self.root / "home")},
                           capture_output=True, input=json.dumps(value).encode())
        if incomplete:
            self.assertEqual(p.returncode, 1, p.stderr)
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
        self.design.write_bytes(self.candidate["design"].encode())
        self.packet.write_bytes(json.dumps(self.candidate).encode())
        checks = dict(format="markdown", dialect=None, require_behavior=True, require_tests=True)
        self.syntax.write_text(json.dumps(dict(verdict="pass", review_thread="syntax", checks=checks,
                                               sha256=digest(self.design))))
        self.logic.write_text(json.dumps(dict(verdict="pass", review_thread="logic", require_tests=True,
                                              sha256=digest(self.packet), design_sha256=digest(self.design))))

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

    def test_design_saved_and_rechecked_before_development(self):
        stage = self.run_tool(SKILLS / "project-map/scripts/project_map.py", "context", "--stage", "design")
        self.candidate["project_context"] = stage["project_context"]
        self.receipts()
        original = self.code.read_bytes()
        handoff = self.seal("--save-design")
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
        self.assertEqual(tested["snapshot"][self.default.as_posix()], digest(self.design))
        with check.open("a") as script:
            script.write(f"Path({self.default.as_posix()!r}).write_text('different design')\n")
        changed = self.run_tool(*args, incomplete=True)
        self.assertEqual(changed["test_exit_code"], 0)
        self.assertIn("stale", changed["diagnostic"])
        stale = self.run_tool(*args, incomplete=True)
        self.assertIsNone(stale["test_exit_code"])
        self.assertIn("saved design", stale["diagnostic"])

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
        for arg in ("../out.md", str(self.root / "out.md"), "x.py", ".git/out.md"):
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
        self.assertNotIn("design_file", self.seal())
        self.assertEqual(self.verify()["verdict"], "ready")
        self.assertEqual(list(self.project.iterdir()), [self.code])
