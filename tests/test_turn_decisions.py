"""Round-trip local corrections, late answers and unaffected decisions through the intake CLI."""

if __package__:
    from .project_cli import ProjectCliTests
else:
    from project_cli import ProjectCliTests


class TurnDecisionTests(ProjectCliTests):
    def setUp(self):
        super().setUp()
        self.script = "design_intake.py"
        self.task = self.invoke_json(self.script, "new")["task"]

    def call(self, cmd, *args, **kwargs):
        return self.invoke_json(self.script, cmd, self.task, *map(str, args), **kwargs)

    def test_same_label_different_action_and_partial_correction(self):
        focus = dict(target="record", entry="open from results", artifact="web preview",
                     baseline="build 12", aspect="selection", keep=["return to filters"])
        a, b = self.call("update", 0, value=[
            dict(new_id="A", text="choose an item", source="let me select", status="confirmed",
                 focus=dict(focus, entry="new request")),
            dict(new_id="B", text="reuse selected item", source="go straight there", status="confirmed",
                 focus=focus)
        ])["items"]
        change = dict(id="B", source="only move it", text="reuse the item and move the link",
                      status="confirmed", focus={"aspect": "position"})
        delta = self.call("update", 1, "--delta", value=[change])
        edited = dict(b, source=change["source"], text=change["text"], focus=dict(focus, aspect="position"))
        self.assertEqual(delta["changes"], [dict(before=b, after=edited)])
        report = self.call("impact", "--since", 1)
        self.assertEqual(report["focus"], {"B": edited["focus"]})
        self.assertEqual(report["unaffected"], ["A"])
        self.assertEqual(self.call("status")["items"], [a, edited])
        updated = self.call("update", 2, value=[dict(id="B", text="new text", source="correct", status="confirmed")])
        self.assertEqual(updated["items"][1]["focus"], edited["focus"])
        self.assertEqual(self.call("undo", 3, "--change", 3)["items"], [a, edited])

    def test_focus_is_not_authorization_or_a_way_to_mix_targets(self):
        a = dict(text="read", source="preview", status="confirmed")
        for value in (None, {}, 1, {"entry": "web"}, {"target": " "}, {"target": "read", "entry": []},
                      {"target": "file", "keep": ["a", "a"]}, {"target": "x", "approve": True}):
            self.call("update", 0, value=[a, dict(a, focus=value)], error="focus")
        self.assertEqual(self.call("show")["items"], [])
        focus = dict(target="draft", artifact="cli", entry="preview", keep=["no changes"])
        item = self.call("update", 0, value=[dict(a, focus=focus)])["items"][0]
        self.call("update", 1, value=[dict(item, focus={"artifact": "service"})], error="focus")
        fresh = dict(target="record", artifact="service", entry="review", keep=[])
        self.assertEqual(self.call("update", 1, value=[dict(item, focus=fresh)])["items"][0]["focus"], fresh)

    def test_late_answer_is_local_and_cannot_overwrite_intervening_correction(self):
        a, b = self.call("update", 0, value=[
            dict(text="duration", source="how long", status="pending"),
            dict(text="format", source="which", status="pending")
        ])["items"]
        resolved = dict(b, source="csv", text="csv", status="confirmed")
        self.call("update", 1, value=[resolved])
        answer = dict(a, source="10 s", text="10 s", status="confirmed")
        latest = self.call("update", 2, "--answer-to", 1, value=[answer])
        self.assertEqual(latest["items"], [answer, resolved])
        self.call("update", 3, "--answer-to", 1, value=[dict(b, text="other")], error="R002")
        self.assertEqual(self.call("show"), latest)
        self.call("update", 3, "--answer-to", 4, value=[answer], error="revision")
        self.call("update", 3, "--answer-to", 1, value=[dict(text="extra", source="more", status="pending")],
                  error="existing")

    def test_late_answer_rechecks_dependencies_even_when_restored(self):
        p, a, b = self.call("update", 0, value=[
            dict(new_id="P", text="local", source="only local", kind="guard", protects=["A"], status="confirmed"),
            dict(new_id="A", text="upload", source="upload", status="confirmed"),
            dict(new_id="B", text="retry", source="retry", depends_on=["A"], status="pending")
        ])["items"]
        self.call("update", 1, value=[dict(p, text="private")])
        restored = self.call("undo", 2, "--change", 2)
        self.assertEqual(restored["items"], [p, a, b])
        self.call("update", 3, "--answer-to", 1, value=[dict(b, status="confirmed")], error="B")
        self.assertEqual(self.call("show"), restored)
        self.assertEqual(self.call("update", 3, "--answer-to", 3, value=[dict(b, status="confirmed")])["revision"], 4)

    def test_old_reply_cannot_remove_or_redirect_a_guard_after_its_target_changed(self):
        guard, a, _ = self.call("update", 0, value=[
            dict(new_id="P", text="read only", source="preview", kind="guard", protects=["A"], status="confirmed"),
            dict(new_id="A", text="import", source="import", status="confirmed"),
            dict(new_id="B", text="export", source="export", status="confirmed")
        ])["items"]
        current = self.call("update", 1, value=[dict(a, focus={"target": "shared store"})])
        drop = dict(id="P", op="withdraw", source="cancel")
        for change in [drop, dict(guard, protects=["B"])]:
            self.call("update", 2, "--answer-to", 1, value=[change], error="A")
            self.assertEqual(self.call("show"), current)
        self.call("update", 2, value=[dict(guard, protects=[])])
        self.call("update", 3, value=[dict(new_id="C", text="sync", source="sync", status="confirmed")])
        self.call("update", 4, "--answer-to", 3, value=[drop], error="C")
        self.assertEqual(self.call("show")["revision"], 4)
