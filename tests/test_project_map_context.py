"""Evidence and revision checks spanning wish, design, implementation and acceptance."""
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
MAP = SKILLS / "project-map/scripts/project_map.py"


class ProjectWorkflow(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        self.env = {**os.environ, "CODEX_HOME": str(self.root / "state")}
        self.save("orders.py", "def create(): return 1\n")
        self.save("api.py", 'from orders import create\n@app.post("/orders")\ndef submit(): return create()\n')
        self.save("test_api.py", "from api import submit\ndef test_order(): assert submit() == 1\n")
        self.save("ui/search.ts", "export const submit = 1;")
        self.save("config.toml", "key = 'do not print this'")

    def save(self, path, text):
        file = self.project / path
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(text)
        return file

    def call(self, tool, *args, ok=True, changes=None):
        result = subprocess.run([sys.executable, "-B", SCRIPTS / tool, "--project", self.project, *args],
                                capture_output=True, input=json.dumps(changes).encode(), env=self.env)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)
        return result.stderr.decode()

    def page(self, stage, *args, ok=True):
        return self.call(MAP, "context", "--stage", stage, "--file", "config.toml", *args, ok=ok)

    def test_wish_to_impact_does_not_execute_or_save_code(self):
        wish = self.page("wish", "--query", "/orders")
        self.assertEqual(wish["items"][0]["handler"], "submit")
        self.assertNotIn("impact", wish)
        self.assertNotIn("do not print", json.dumps(wish))
        self.assertEqual(wish["sourceFiles"], 5)
        design = self.page("design", "--query", "create")
        self.assertEqual(design["project_context"], wish["project_context"])
        self.assertEqual(design["impact"]["testCandidates"], 1)
        self.assertEqual(design["impact"]["apis"], 1)
        brief = self.page("dev", "--brief", "--query", "create")
        self.assertEqual(brief["impact"]["testCandidates"], 1)
        self.assertNotIn("items", brief["impact"])
        self.assertNotIn("ownerLinks", brief)
        self.assertEqual(design["sites"][0]["file"], "api.py")
        dev = self.page("dev", "--id", wish["items"][0]["id"], "--expect", design["project_context"]["revision"])
        self.assertEqual(dev["handlerId"], "function:api.py:3")
        self.assertEqual({x["kind"] for x in dev["impact"]["items"]}, {"api", "test"})
        self.assertEqual(self.page("verify", "--query", "search")["matchingFiles"], ["ui/search.ts"])
        self.assertFalse((self.root / "state").exists())
        self.assertFalse((self.project / "__pycache__").exists())

    def test_disambiguation_and_non_python_changes(self):
        self.save("other.py", "def create(): pass\n")
        page = self.page("design", "--query", "create", "--limit", "1")
        self.assertEqual(page["total"], 2)
        self.assertNotIn("impact", page)
        self.assertEqual(len(page["items"]), 1)
        self.assertIn("no static match", self.page("dev", "--query", "does_not_exist")["gap"])
        old = page["project_context"]["revision"]
        self.save("ui/search.ts", "export const submit = 2;")
        self.assertIn("context changed", self.page("dev", "--expect", old, ok=False))
        self.assertIn("project-relative", self.page("dev", "--file", "../config.toml", ok=False))

    def test_estimate_uses_only_task_evidence_and_keeps_the_pin_and_page_budget(self):
        self.save("unrelated.py", "".join(f"def other{i}(): pass\n" for i in range(50)))
        overview = self.page("dev")
        self.assertNotIn("tokenEstimate", overview)
        for option in ("--query", "--task", "--term"):
            page = self.page("dev", option, "create", "--no-save")
            estimate = page["tokenEstimate"]
            self.assertEqual(estimate["level"], "low")
            self.assertEqual(estimate["suggestedLimit"], 2)
            self.assertFalse(estimate["provisional"])
            self.assertTrue(estimate["reasons"])
            self.assertEqual(page["project_context"], overview["project_context"])
        self.assertEqual(self.page("dev", "--query", "search.ts")["tokenEstimate"]["level"], "low")
        self.assertFalse((self.root / "state").exists())
        for name in ("one", "two"):
            self.save(name + ".py", "def create(): pass\n")
        first = self.page("dev", "--term", "create", "--limit", "1", "--index")
        self.assertEqual(len(first["items"]), 1)
        self.assertEqual(first["tokenEstimate"]["level"], "high")
        self.assertEqual(first["tokenEstimate"]["suggestedLimit"], 4)
        self.assertFalse(first["tokenEstimate"]["provisional"])
        last = self.page("dev", "--task", "create", "--start", "2", "--brief", "--index")
        self.assertEqual(last["index"]["parsed"], 0)
        self.assertEqual(last["tokenEstimate"], first["tokenEstimate"])
        self.assertEqual(self.page("dev", "--query", "create")["tokenEstimate"]["level"], "high")

    def test_estimate_uses_full_upstream_counts_even_past_the_last_match(self):
        self.save("test_more.py", "from api import submit\ndef test_more(): submit()\n")
        page = self.page("dev", "--query", "create", "--limit", "1")
        self.assertEqual(page["impact"]["total"], 3)
        self.assertEqual(page["tokenEstimate"]["level"], "high")
        empty = self.page("dev", "--query", "create", "--start", "1", "--brief")
        self.assertEqual(empty["targets"], [])
        self.assertNotIn("impact", empty)
        self.assertEqual(empty["tokenEstimate"], page["tokenEstimate"])
        exact = self.page("dev", "--id", page["items"][0]["id"], "--brief")
        self.assertEqual(exact["tokenEstimate"]["level"], "high")
        for options in ((), ("--brief",), ("--start", "1")):
            task = self.page("dev", "--task", "create", *options)
            self.assertEqual(task["tokenEstimate"], page["tokenEstimate"])

    def test_estimate_counts_candidates_and_groups_before_slicing(self):
        self.save("labels.py", "".join(f"def caption{i}(): pass\n" for i in range(4)))
        args = ("dev", "--task", "caption", "--brief", "--limit", "1")
        self.assertEqual(self.page(*args)["tokenEstimate"]["level"], "low")
        self.save("labels.py", "".join(f"def caption{i}(): pass\n" for i in range(5)))
        self.assertEqual(self.page(*args)["tokenEstimate"]["level"], "high")
        self.save("labels.py", "class Caption: pass\n@app.get('/caption')\ndef caption(): pass\n")
        result = self.page(*args)
        self.assertEqual(result["total"], 3)
        self.assertEqual(result["tokenEstimate"]["level"], "high")

    def test_adding_a_candidate_does_not_hide_upstream_impact(self):
        self.save("shared.py", "def render_small(): pass\ndef render_wide(): pass\n")
        self.save("callers.py", "from shared import render_wide\n"
                  "def run(): render_wide()\ndef again(): render_wide()\ndef last(): render_wide()\n")
        single = self.page("dev", "--term", "render_wide")["tokenEstimate"]
        self.assertEqual(single["level"], "high")
        for options in (("--term", "render_small", "--term", "render_wide"),
                        ("--task", "render"), ("--query", "render")):
            for paging in (("--limit", "1"), ("--brief", "--start", "2")):
                page = self.page("dev", *options, *paging)
                self.assertEqual(page["total"], 2)
                self.assertEqual(page["tokenEstimate"], single)
                self.assertNotIn("impact", page)
                self.assertNotIn("owner", page)
        self.save("callers.py", "from shared import render_wide\ndef run(): render_wide()\n")
        self.save("test_more.py", "from callers import run\n" + "".join(f"def test_{i}(): run()\n" for i in range(3)))
        for option in ("--term", "--query"):
            page = self.page("dev", option, "render", "--limit", "1", "--brief")
            self.assertEqual(page["tokenEstimate"]["level"], "high")

    def test_estimate_distinguishes_unknown_scope_and_active_requirements(self):
        self.save("identity.py", "def current_user(): return 7\n")
        for option, task in (("--task", "收藏"), ("--query", "unmatched")):
            estimate = self.page("wish", option, task, "--brief")["tokenEstimate"]
            self.assertEqual(estimate["level"], "high")
            self.assertTrue(estimate["provisional"])
        checklist = self.root / "checklist.json"
        args = ("wish", "--task", "create", "--requirements", checklist, "--limit", "1")
        rows = [dict(id=str(i), text="private" + str(i), status=status)
                for i, status in enumerate(("confirmed", "excluded", "deferred"))]
        checklist.write_text(json.dumps(rows))
        alone = self.page("wish", "--requirements", checklist)["tokenEstimate"]
        self.assertTrue(alone["provisional"])
        self.assertEqual(alone["level"], "high")
        small = self.page(*args)
        self.assertEqual(small["tokenEstimate"]["level"], "low")
        rows[1]["status"] = "confirmed"
        checklist.write_text(json.dumps(dict(items=rows)))
        large = self.page(*args, "--brief")
        self.assertEqual(large["tokenEstimate"]["level"], "high")
        self.assertEqual(large["requirementSignals"], small["requirementSignals"])
        self.assertNotIn("private", json.dumps(large))

    def test_regression_estimate_ignores_browsing_results_and_test_limit(self):
        pair = self.page("verify", "--change", "orders.py", "--change", "test_api.py")
        self.assertEqual(pair["tokenEstimate"]["level"], "low")
        for name in ("one", "two"):
            self.save(f"test_{name}.py", "from orders import create\ndef test_more(): create()\n")
        args = ("verify", "--change", "orders.py")
        result = self.page(*args, "--test-limit", "1")
        self.assertTrue(result["regression"]["truncated"])
        self.assertEqual(result["tokenEstimate"]["level"], "high")
        self.assertEqual(result["tokenEstimate"], self.page(*args)["tokenEstimate"])
        missing = self.page("verify", "--change", "deleted.py")["tokenEstimate"]
        self.assertEqual(missing["level"], "high")
        self.assertTrue(missing["provisional"])

    def test_wish_checkpoint_preserves_original_words_separately(self):
        page = self.root / "wish"
        wish = self.page("wish")
        page.write_text(json.dumps(wish))
        task = self.call("design_intake.py", "new")["task"]
        items = [{"source": "new order", "text": "create an order", "status": "confirmed"}]
        first = self.call("design_intake.py", "update", task, "0", "--context", page, changes=items)
        self.assertEqual(first["items"], [dict(items[0], id="R001")])
        self.assertEqual(first["wish_context"], wish["project_context"])
        self.save("config.toml", "other = true")
        self.assertIn("context changed", self.call("design_intake.py", "update", task, "1", "--context", page,
                                                  changes=items, ok=False))
        self.assertEqual(first, self.call("design_intake.py", "show", task))

    def test_pre_edit_handoff_detects_new_consumer_and_rejects_stale_seal(self):
        stage = self.page("design")
        packet = {"design": "Order contract", "project_context": stage["project_context"]}
        design = self.root / "design"
        design.write_text(packet["design"])
        packet_file = self.root / "packet"
        packet_file.write_text(json.dumps(packet))

        def checksum(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        syntax, logic = self.root / "syntax", self.root / "logic"
        syntax.write_text(json.dumps(dict(verdict="pass", review_thread="syntax", sha256=checksum(design),
                                          checks=dict(format="markdown", dialect=None, require_tests=True,
                                                      require_behavior=True))))
        logic.write_text(json.dumps(dict(verdict="pass", review_thread="logic", sha256=checksum(packet_file),
                                         design_sha256=checksum(design), require_tests=True)))
        seal = ("prepare_dev_handoff.py", "seal", design, packet_file, syntax, logic, "--designer", "design",
                "--authorization-reference", "request", "--mode", "standard")
        handoff = self.root / "handoff"
        handoff.write_text(json.dumps(self.call(*seal)))
        verify = ("prepare_dev_handoff.py", "verify", handoff, "--expected", checksum(handoff), "--developer", "dev")
        self.assertEqual(self.call(*verify)["verdict"], "ready")
        self.save("retry.py", "from orders import create\ndef retry(): return create()\n")
        self.assertIn("context changed", self.call(*verify, ok=False))
        self.assertIn("context changed", self.call(*seal, ok=False))
        self.assertEqual(len(self.page("dev", "--query", "create")["sites"]), 2)
