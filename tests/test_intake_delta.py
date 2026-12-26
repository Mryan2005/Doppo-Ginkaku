"""Exercise the revision history through the public CLI and an isolated CODEX_HOME."""
from io import BytesIO
import json
from types import SimpleNamespace
from unittest.mock import patch

if __package__:
    from .project_cli import ProjectCliTests, SKILLS, script_path
else:
    from project_cli import ProjectCliTests, SKILLS, script_path


INTAKE = "design_intake.py"
ITEM = dict(source="保留查询", text="重试后保留查询", status="confirmed")


class IntakeDeltaTests(ProjectCliTests):
    def setUp(self):
        super().setUp()
        self.task = self.invoke_json(INTAKE, "new")["task"]
        self.history = next(self.home.rglob(self.task))

    def update(self, revision, changes, *args, error=None):
        return self.invoke_json(INTAKE, "update", self.task, str(revision), *args, value=changes, error=error)

    def show(self, *args, **kwargs):
        return self.invoke_json(INTAKE, "show", self.task, *args, **kwargs)

    def delta(self, start, end, *pairs, context=False):
        changes = [dict(before=before, after=after) for before, after in pairs]
        return dict(task=self.task, from_revision=start, revision=end, changes=changes, context_changed=context)

    def test_diff_uses_endpoints_and_current_item_order(self):
        first = self.update(0, [ITEM, dict(ITEM, status="pending"), dict(ITEM, status="excluded")])
        a, b, c = first["items"]
        self.assertEqual(self.show("--since", "0"), self.delta(0, 1, (None, a), (None, b), (None, c)))
        new_a, new_b = dict(a, source="更新原话"), dict(b, status="deferred")
        added = dict(ITEM, text="新增需求")
        d = dict(added, id="R004")
        partial = self.update(1, [new_b, added, c, new_a], "--delta")
        self.assertEqual(partial, self.delta(1, 2, (a, new_a), (b, new_b), (None, d)))
        self.assertEqual(self.show("--since", "1"), partial)
        self.assertEqual(self.update(2, [a])["items"], [a, new_b, c, d])
        self.assertEqual(self.show("--since", "1"), self.delta(1, 3, (b, new_b), (None, d)))
        self.assertEqual(self.show("--since", "3"), self.delta(3, 3))

    def test_unchanged_updates_keep_revision_and_old_writers_still_conflict(self):
        first = self.update(0, [ITEM])
        self.assertEqual(first, self.update(1, first["items"]))
        self.assertEqual(self.update(1, first["items"], "--delta"), self.delta(1, 1))
        self.update(0, first["items"], "--delta", error="checkpoint changed")
        self.assertEqual(self.show(), first)
        self.assertEqual(len(list(self.history.iterdir())), 2)

    def test_context_only_change_and_duplicate_context_key(self):
        page = self.home.parent / "wish.json"
        wish = self.invoke_json(SKILLS / "project-map/scripts/project_map.py", "context", "--stage", "wish")
        page.write_text(json.dumps(wish), encoding="utf-8-sig")
        items = self.update(0, [ITEM])["items"]
        args = ("--context", page, "--delta")
        self.assertEqual(self.update(1, items, *args), self.delta(1, 2, context=True))
        self.assertEqual(self.show("--since", "1"), self.delta(1, 2, context=True))
        self.assertEqual(self.show()["wish_context"], wish["project_context"])
        self.assertEqual(self.update(2, items, *args), self.delta(2, 2))
        page.write_text('{"stage":"verify",' + json.dumps(wish)[1:])
        self.update(2, items, *args, error="duplicate key")
        self.assertEqual(self.show()["revision"], 2)

    def test_concurrent_write_between_read_and_noop_is_not_acknowledged(self):
        with script_path():
            from design_intake import update_checkpoint
        first = self.update(0, [ITEM])
        winner = self.update(1, [dict(first["items"][0], text="更新查询")])
        args = SimpleNamespace(revision=1, context=None, delta=True)
        source = SimpleNamespace(buffer=BytesIO(json.dumps(first["items"]).encode()))
        with patch("sys.stdin", source), self.assertRaisesRegex(ValueError, "checkpoint changed"):
            update_checkpoint(args, self.history, first)
        self.assertEqual(self.show(), winner)

    def test_unavailable_revisions_and_foreign_projects_are_read_only(self):
        self.update(0, [ITEM])
        (self.history / "000000000000.json").unlink()
        original = {p: p.read_bytes() for p in self.history.iterdir()}
        for revision in ("-1", "0", "2"):
            self.show("--since", revision, error="revision")
        self.show("--since", "1", project=self.other, error="task not found")
        self.assertEqual({p: p.read_bytes() for p in self.history.iterdir()}, original)

    def test_duplicate_updates_and_json_keys_never_advance_revision(self):
        first = self.update(0, [ITEM])
        item = first["items"][0]
        self.update(1, [item, dict(item, text="修改")], error="occur once")
        self.invoke(INTAKE, "--project", self.project, "update", self.task, "1", "--delta",
                    content='[{"id":"R404",' + json.dumps(item)[1:] + ']', error="duplicate key")
        self.assertEqual(self.show(), first)

    def test_invalid_history_rejected_for_current_and_previous_revisions(self):
        first = self.update(0, [ITEM])
        self.update(1, [dict(first["items"][0], status="pending")])
        for revision, flags in ((1, ("--since", "1")), (2, ())):
            path = self.history / f"{revision:012}.json"
            original = path.read_text(encoding="utf-8")
            path.write_text('{"revision":0,' + original[1:], encoding="utf-8")
            self.show(*flags, error="duplicate key")
            record = json.loads(original)
            record["items"] *= 2
            path.write_text(json.dumps(record))
            self.show(*flags, error="duplicate requirement")
            path.write_text(original, encoding="utf-8")
