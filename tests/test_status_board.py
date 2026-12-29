"""The board consumes local progress, without turning historical evidence into approval."""
import json
from pathlib import Path
import re

from project_cli import ProjectCliTests, run_script
import test_progress as fixtures


class BoardTests(ProjectCliTests):
    def board(self, *args, **kwargs):
        return self.invoke_json("design_intake.py", "kanban", *args, **kwargs)

    def test_missing_is_unknown_and_no_save_never_writes(self):
        result = self.board("--no-save")
        self.assertIsNone(result["follow_up"])
        self.assertFalse(result["delivery_verified"])
        self.assertFalse(self.home.exists())
        self.board("", error="UUID")
        for flags in (["--no-save", "--inline-dir", self.home], ["--inline-dir", self.project],
                      ["--checklist", "../second/app/TASKS.md"]):
            p = run_script("design_intake.py", "--project", self.project, "kanban", *flags)
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn(b"Traceback", p.stderr)
        self.assertFalse(self.home.exists())
        self.assertFalse(list(self.project.iterdir()))

    def test_markdown_scope_provenance_and_inert_content(self):
        doc = self.project / "TODO.md"
        doc.write_text("""# Project
- [ ] First <!-- private annotation -->
<!--
hidden:
- [ ] not a task
-->
## 示例
### 待办
- [ ] placeholder
## 延期
- [ ] paused
## 有阻塞
### 登录
- [ ] Waiting
- [x] previously done
````markdown
- [ ] example
```
- [ ] still example
````
## 待复查
1. [ ] Check
## 待验收
- [ ] </script><script>throw 42</script>
""", encoding="utf-8")
        def call(*args):
            p = run_script("design_intake.py", "--project", self.project, "kanban", *args,
                           env={"CODEX_HOME": str(self.home)}, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)
        result = call("--no-save")
        self.assertEqual(result["counts"], dict(todo=1, blocked=1, recheck=1, review=1))
        self.assertEqual((result["follow_up"], result["outside"], result["recorded"]), (4, 1, 1))
        cards = result["groups"][0]["cards"]
        self.assertEqual((cards[0]["source"], cards[0]["text"]), ("TODO.md:2", "First"))
        self.assertEqual((cards[1]["section"], cards[1]["text"]), ("登录", "Waiting"))
        self.assertFalse(self.home.exists())
        result = call("--inline-dir", self.home)
        path = Path(result["inline"]["path"])
        self.assertEqual(path.parent, self.home)
        self.assertEqual(result["inline"]["mode"], "wide")
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        page = path.read_text(encoding="utf-8")
        for forbidden in ("<!doctype", "<body", "<script>throw", "private annotation", "previously done", "paused"):
            self.assertNotIn(forbidden, page)
        embedded = json.loads(re.search(r'<script type="application/json"[^>]*>(.+)</script>', page)[1])
        self.assertEqual(embedded["groups"][0]["cards"], cards)
        self.assertEqual(list(self.project.iterdir()), [doc])

    def test_read_only_snapshots_and_task_identity(self):
        a = fixtures.ProgressTests()
        a.setUp()
        self.addCleanup(a.doCleanups)
        a.check()
        other = a.call("new")["task"]
        a.call("update", other, "0", value=[
            dict(text="protected", source="a", status="confirmed"),
            dict(text="guard", source="b", kind="guard", status="confirmed", protects=["R001"], depends_on=["R003"]),
            dict(text="wait", source="c", status="deferred"),
            dict(text="do not include", source="d", status="pending", kind="suggestion"),
            dict(text="old request", source="e", status="excluded"),
            dict(text="ask", source="f", status="pending"),
        ])
        def timestamps():
            return {p: p.stat().st_mtime_ns for p in a.root.rglob("*")}
        before = timestamps()
        a.call("kanban", "", ok=False)
        a.call("kanban", a.task, project=self.other, ok=False)
        result = a.call("kanban", "--no-save")
        self.assertEqual(result["counts"], dict(todo=2, blocked=2, recheck=0, review=1))
        self.assertEqual(result["outside"], 3)
        self.assertNotIn("do not include", str(result))
        self.assertNotIn("old request", str(result))
        self.assertEqual({g["task"] for g in result["groups"]}, {a.task, other})
        blocked = a.call("kanban", other, "--lane", "blocked")
        self.assertEqual((blocked["shown"], blocked["follow_up"]), (2, 3))
        group, = blocked["groups"]
        self.assertEqual(group["cards"][0]["blocked"], ["R003"])
        self.assertEqual(group["cards"][0]["depends_on"], ["R002"])
        self.assertEqual(group["references"]["R003"]["reason"], "deferred")
        self.assertEqual(before, timestamps())
        (a.project / "a.py").write_text("changed")
        self.assertEqual(a.call("kanban", a.task)["groups"][0]["cards"][0]["reason"], "stale")
        a.env["SDF_ISOLATED_REVIEW"] = "1"
        a.call("kanban", "--inline-dir", self.home, ok=False)
        self.assertFalse(self.home.exists())

    def test_selected_checklist_is_never_replaced_by_a_different_source(self):
        private = self.root_file()
        script = ("design_intake.py", "--project", self.project, "kanban", "--checklist")
        linked = self.project / "one.md"
        linked.symlink_to(private)
        self.assertNotEqual(run_script(*script, linked).returncode, 0)
        self.assertNotEqual(run_script(*script, private).returncode, 0)
        result = run_script(*script, "-", input=b"## blocked\n- [ ] selected\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["counts"]["blocked"], 1)
        self.assertNotIn(b"outside target", result.stdout)

    def root_file(self):
        path = self.other / "other.md"
        path.write_text("- [ ] outside target")
        return path
