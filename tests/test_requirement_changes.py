"""Exercise the public intake across independent edits and resumptions."""
if __package__:
    from .project_cli import ProjectCliTests
else:
    from project_cli import ProjectCliTests

SCRIPT = "design_intake.py"


def new(key, text, status="confirmed", **kwargs):
    return dict(new_id=key, source=text, text=text, status=status, **kwargs)


class ChangeTests(ProjectCliTests):
    def setUp(self):
        super().setUp()
        self.task = self.invoke_json(SCRIPT, "new")["task"]

    def call(self, op, *args, **kwargs):
        return self.invoke_json(SCRIPT, op, self.task, *map(str, args), **kwargs)

    def update(self, rev, *rows, **kwargs):
        return self.call("update", rev, value=list(rows), **kwargs)

    def test_preliminary_is_a_revisable_plan_for_a_confirmed_need(self):
        plan = dict(flow="断网 → 保留输入 → 手动重试", modules="搜索页保留输入，查询服务执行重试")
        for invalid in ({}, dict(plan, flow=" "), dict(plan, approved=True), dict(plan, modules="```sql")):
            self.update(0, new("A", "保留输入", preliminary=invalid), error="preliminary")
        self.update(0, new("A", "自动重试", "pending", preliminary=plan), error="confirmed")
        item, = self.update(0, new("A", "保留输入", preliminary=plan))["items"]
        changed = dict(id="A", source="改成保留草稿", text="保留草稿", status="confirmed")
        self.update(1, changed, error="recheck")
        self.assertEqual(self.update(1, dict(changed, preliminary=None))["items"], [changed])
        self.assertEqual(self.call("undo", 2, "--change", 2)["items"], [item])
        retired = self.update(3, new("B", "改为保留草稿", supersedes=["A"], preliminary=plan))
        self.assertNotIn("preliminary", retired["items"][0])
        restored, removed = self.call("undo", 4, "--change", 4)["items"]
        self.assertEqual(restored, item)
        self.assertNotIn("preliminary", removed)

    def test_lineage(self):
        a, b, c, note = self.update(0, new("REQ-08", "retry"), new("B", "service", depends_on=["REQ-08"]),
                                    new("R001", "retain draft", kind="guard"),
                                    new("idea", "not agreed", "pending", kind="suggestion"))["items"]
        self.update(1, dict(a, text="retry twice"))
        self.update(2, dict(c, text="keep drafts for a day"))
        undo = self.call("undo", 3, "--change", 2)
        self.assertEqual(undo["items"], [a, b, dict(c, text="keep drafts for a day"), note])
        self.assertEqual(undo["revision"], 4)
        self.update(4, new("D", "first", supersedes=["REQ-08"]), new("E", "last", supersedes=["REQ-08"]),
                    dict(b, depends_on=["D", "E"]))
        joined = self.update(5, new("F", "together", supersedes=["D", "E"]), dict(b, depends_on=["F"]))
        self.assertEqual([i["id"] for i in joined["items"] if i["status"] == "excluded"], ["REQ-08", "D", "E"])
        before = self.call("impact", "--since", 5)
        self.assertIn("B", before["changed"])
        self.assertEqual(set(before["unaffected"]), {"REQ-08", "R001", "idea"})
        self.update(6, new("REQ-08", "reuse"), error="already")
        self.update(6, dict(joined["items"][-1], depends_on=["B"]), error="cycle")
        self.update(6, dict(note, status="confirmed"), error="pending")
        self.update(6, dict(b, depends_on=["missing"]), error="unknown")
        self.assertEqual(self.call("show"), joined)
        auto = self.update(6, dict(text="new", source="new", status="confirmed"))
        self.assertNotEqual(auto["items"][-1]["id"], "R001")

    def test_guards_and_outcomes_use_the_same_dependency_graph(self):
        a = new("A", "retrieve")
        b = new("B", "transport", depends_on=["A"])
        protection = new("P", "no writes", kind="guard", depends_on=["B"])
        self.update(0, a, b, protection, error="cycle")
        self.update(0, a, b, dict(protection, protects=["A"]), error="cycle")
        self.assertEqual(self.call("show")["revision"], 0)
        self.update(0, a, b, dict(protection, protects=["B"], depends_on=["A"], status="pending"))
        self.assertEqual(self.call("impact", "--since", 0)["blocked"], {"B": ["P"]})
        guard = self.call("show")["items"][-1]
        self.update(1, dict(guard, status="deferred"))
        self.assertEqual(self.call("impact", "--since", 1)["blocked"], {"B": ["P"]})
        self.update(2, dict(guard, status="excluded"))
        self.assertEqual(self.call("impact", "--since", 2)["blocked"], {})

    def test_change_back_still_invalidates_authorization(self):
        a, b = self.update(0, new("A", "value"), new("B", "related", depends_on=["A"]))["items"]
        self.update(1, dict(a, text="changed"))
        self.update(2, a)
        self.assertFalse(self.call("show", "--since", 1)["changes"])
        impact = self.call("impact", "--since", 1)
        self.assertTrue(impact["recheck_handoff"])
        self.assertEqual(set(impact["affected"]), {"A", "B"})
        self.update(3, dict(b, text="later"))
        self.call("undo", 4, "--change", 1, error="later")
        self.assertEqual(self.call("show")["revision"], 4)

    def test_dependency_propagation_and_design_links(self):
        import json
        keys = ["X", "Y", "Z", "W"]
        items = self.update(0, new("X", "storage"), *[
            new(key, key, depends_on=[parent]) for parent, key in zip(keys, keys[1:])], new("U", "other"))["items"]
        packet = self.home.parent / "baseline.json"
        packet.write_text(json.dumps(dict(task=self.task, intake_revision=1, requirements=items, coverage={
            k: dict(section="service." + k, tests=["case_" + k], files=[k + ".py"]) for k in keys
        })))
        self.update(1, dict(items[0], status="pending"))
        impact = self.call("impact", "--since", 1, "--packet", packet)
        self.assertEqual(impact["changed"], ["X"])
        self.assertEqual(impact["affected"], ["W", "Y", "Z"])
        self.assertEqual(impact["unaffected"], ["U"])
        self.assertEqual(impact["blocked"], dict(Y=["X"], Z=["X"], W=["X"]))
        self.assertEqual(impact["sections"], sorted("service." + k for k in keys))
        self.assertEqual(impact["tests"], sorted("case_" + k for k in keys))
        self.update(2, dict(items[1], depends_on=["U"]))
        impact = self.call("impact", "--since", 2)
        self.assertEqual(impact["changed"], ["Y"])
        self.assertEqual(impact["affected"], ["W", "Z"])
        self.assertEqual(impact["unaffected"], ["U", "X"])
        self.assertFalse(impact["blocked"])
        self.call("impact", "--since", 2, "--packet", packet, error="baseline")
        opaque = self.call("impact", "--since", 3, "--changed-file", "unmapped")
        self.assertFalse(opaque["unaffected"])
        self.assertTrue(opaque["recheck_handoff"])

    def test_incomplete_replacement_withdraw_and_undo(self):
        rows = self.update(0, new("A", "draft"), new("B", "save", depends_on=["A"]))["items"]
        self.update(1, new("C", "other", supersedes=["A"]), error="redirect")
        result = self.update(1, new("C", "other", supersedes=["A"]), dict(rows[1], depends_on=["C"]))
        self.assertEqual(result["items"][0]["status"], "excluded")
        undo = self.call("undo", 2, "--change", 2)
        self.assertEqual(undo["items"][:2], rows)
        self.assertEqual(undo["items"][2]["status"], "excluded")
        self.update(3, dict(op="withdraw", id="A", source="drop"), error="redirect")
        self.update(3, dict(op="withdraw", id="B", source="drop B"))
        self.assertEqual(self.call("undo", 4, "--change", 4)["items"], undo["items"])
        self.update(5, new("C", "reuse"), error="already")
        self.update(5, new("N", "nested", depends_on=["B", "B"]), error="distinct")

    def test_no_new_approval_is_implicit(self):
        self.update(0, new("option", "unselected", kind="inference"), error="pending")
        self.update(0, new("option", "unselected", "pending", kind="suggestion"))
        changed = self.update(1, dict(id="option", source="do this", text="selected", status="confirmed", kind="outcome"))
        self.assertEqual(changed["items"][0]["kind"], "outcome")
