"""Run local git, webhook, App and CLI paths without any GitHub or model credentials."""
from contextlib import closing, nullcontext
import copy
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
SERVICE = ROOT / "tools/framework-approvals"
sys.path.insert(0, str(SERVICE))
import app
import coordinator
import merge
import review
from approvals import GATE, POLICY, WORKFLOW, binding
from approvals.gate import gate, result
from approvals.policy import LABELS, categories, policy, requirement, voters
from approvals.repository import inspect_change


def person(number):
    return {"id": number, "login": f"user{number}", "type": "User"}


def approval(who, sha, choice="APPROVED"):
    return dict(user=person(who), state=choice, commit_id=sha)


def configuration(mode="team"):
    return policy(f"version: 1\nmode: {mode}\n")


class Policies(unittest.TestCase):
    def test_project_templates_and_matrix(self):
        team = policy((app.SCRIPTS.parent/"assets/approvals/team.yml").read_bytes())
        personal = policy((app.SCRIPTS.parent/"assets/approvals/personal.yml").read_bytes())
        for name, required, confirmation in (
            ("docs", 0, 0), ("feature", 1, 0), ("api", 1, 1), ("auth", 2, 1),
            ("architecture", 2, 1), ("database", 2, 1), ("policy", 2, 1)
        ):
            self.assertEqual(requirement(team, {name})[1], required)
            self.assertEqual(requirement(personal, {name})[1], confirmation)
        self.assertEqual(requirement(team, {"docs", "feature", "policy"}), ("high", 2))
        adjusted = policy("version: 1\nmode: team\nrisk: {normal: {approvals: 2}, high: {approvals: 3}}")
        self.assertEqual(requirement(adjusted, {"feature"})[1], 2)
        self.assertEqual(requirement(adjusted, {"auth"})[1], 3)

    def test_source_roles_and_permissions(self):
        for path, content, expected in [
            ("tests/test_widget.py", "class TestWidget: pass", "feature"),
            ("src/tasks.go", "func CreateItem() {}", "api"),
            ("src/tasks.go", "func (s Server) CreateItem() {}", "api"),
            ("handlers.py", "@requires_permission('member')", "auth"),
            ("views.py", "current_user.has_permission('admin')", "auth")
        ]:
            self.assertIn(expected, categories(path, content, False, configuration()))

    def test_invalid_configuration_never_silently_weakens_policy(self):
        for bad in ("mode: personal", "risk: {normal: {approvals: -1}}", "on_timeout: allow",
                    "checks: {privacy: advisory}", "checks: {security: advisory}",
                    "checks: {tests: ignored}", "auto_merge: true", "on_check_failure: merge",
                    "approvals: {exclude_authors: null}", "unknown: true"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                policy("version: 1\nmode: team\n"+bad)

    def test_latest_effective_decision_per_eligible_human(self):
        pr = {"user": person(1), "head": {"sha": "now"}}
        reviews = [approval(n, "now") for n in range(1, 8)] + [
            approval(2, "now"), approval(2, "now", "COMMENTED"), approval(3, "now", "DISMISSED"),
            approval(4, "now", "CHANGES_REQUESTED"), approval(8, "then")]
        reviews[4]["user"]["type"] = "Bot"
        self.assertEqual(voters(configuration(), pr, reviews, lambda u: u["id"] != 6),
                         (["user2", "user7"], ["user4"]))

    def test_any_required_failure_blocks_even_with_extra_approvals(self):
        cfg = configuration()
        change = dict(categories=["auth"], paths=["login.py"], base="old", head="new")
        checks = {k: result("passed", "") for k in LABELS}
        for key in LABELS:
            for state in ("timed_out", "failed", "blocked"):
                report = gate(cfg, change, {**checks, key: result(state, "fault")}, ["u", "v", "w"])
                self.assertEqual(report["conclusion"] == "success", key == "reuse")
        self.assertEqual(gate(cfg, change, checks, ["a", "a"])["conclusion"], "action_required")
        self.assertEqual(gate(cfg, change, checks, ["a", "b"], ["x"])["conclusion"], "failure")
        cfg["checks"]["reuse"] = "required"
        self.assertEqual(gate(cfg, change, {**checks, "reuse": result("failed", "")}, ["a","b"])["conclusion"], "failure")


class FakeHub:
    repo = "team/app"

    def __init__(self, base, head):
        self.pr = dict(number=4, base=dict(ref="main", sha=base, repo=dict(full_name=self.repo)),
                       user=person(1), head=dict(sha=head), draft=False, state="open", mergeable=True)
        self.calls, self.runs, self.reviews, self.others = [], [], [], []
        self.actions = dict(id=99, event="workflow_dispatch", run_attempt=1, path=WORKFLOW,
                            head_sha=base, head_branch="main", status="completed", conclusion="success")
        self.issuer = 73
        self.counts = "7/7"

    def writable(self, user):
        return user.get("type") == "User" and user["id"] in (1, 2, 3)

    def pages(self, route, field=None, **filters):
        if route == "pulls/4/reviews":
            return iter(self.reviews)
        if route == "actions/runs/99/jobs":
            return iter([{"conclusion": self.actions["conclusion"], "name": "Framework tests"},
                         {"conclusion": "success", "name": "Framework result "+self.counts}])
        if route == "pulls":
            return iter([self.pr, *self.others])
        if route == "rules/branches/main":
            return iter([dict(type="required_status_checks", parameters={"strict_required_status_checks_policy": True, "required_status_checks": [
                {"context": GATE, "integration_id": self.issuer}]})])
        if route.startswith("commits/"):
            return iter(self.runs)
        raise AssertionError(route)

    def call(self, route, method="GET", body=None):
        self.calls.append((route, method, body))
        if route == "pulls/4":
            return copy.deepcopy(self.pr)
        if route == "check-runs" and method == "POST":
            run = dict(body, id=len(self.runs)+1, app={"id": 73}, conclusion=None)
            self.runs.append(run)
            return run
        if route.startswith("check-runs/") and method == "PATCH":
            self.runs[int(route.split("/")[1])-1].update(body)
            return body
        if route == "actions/workflows/framework-tests.yml/dispatches" and method == "POST":
            return {"workflow_run_id": 99}
        if route == "actions/runs/99":
            return self.actions
        if route == "pulls/4/merge" and method == "PUT":
            return dict(merged=True, sha="merged")
        if route == "issues/4/comments" and method == "POST":
            return {}
        raise AssertionError((route, method))


class GitAndApp(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.write(POLICY, "version: 1\nmode: team\n")
        self.write("orders.py", "import store\n\ndef _limit(): return 2\n")
        self.write("store.py", "MAX = 3\n")
        self.write(".github/framework/requests/4.json", json.dumps({
            "requirements": [{"id": "R008", "source": "four", "text": "cap at four"}],
            "design": "return four", "context_files": ["orders.py"]}))
        self.base = self.commit()
        self.state = {}

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def write(self, name, data):
        p = self.root / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_text(data)

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=Tester", "-c", "user.email=testing@example.org", "commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def evaluate(self, api, event=None, fail=None, shared=False):
        packets = []

        def run(packet, *, profile, response_schema):
            packets.append(packet)
            rows = [{"id": key, "passed": key != fail, "detail": "failed" if key == fail else "ok"}
                    for key in packet["required_ids"]]
            return ("same" if shared else profile.stem), {"checks": rows}

        with patch.object(coordinator, "fetch", return_value=nullcontext(self.root)), patch.object(
                review, "run_structured", side_effect=run):
            coordinator.process(api, 4, event or dict(kind="refresh"), self.state, ["main"], lambda s: None)
        return packets

    def test_no_base_policy_is_not_a_gate_or_permission_to_merge(self):
        (self.root / POLICY).unlink()
        target = self.commit()
        self.write(POLICY, "version: 1\nmode: personal\n")
        proposed = self.commit()
        for command in ("policy", "check"):
            info = merge.local(self.root, target, command)
            self.assertFalse(info["policy_present"])
            self.assertTrue(info["preflight_only"])
            self.assertNotIn("required_approvals", info)
        self.assertEqual(merge.local(self.root, proposed, "policy")["policy"]["mode"], "personal")
        # A deployed App still requires the target branch policy.
        with self.assertRaises(ValueError):
            inspect_change(self.root, target, proposed)
        self.write(POLICY, "version: 1\nmode: invalid\n")
        with self.assertRaises(ValueError):
            merge.local(self.root, self.commit(), "policy")

    def test_proposed_policy_must_not_authorize_itself(self):
        self.write(POLICY, "version: 1\nmode: personal\npersonal_confirm: []")
        head = self.commit()
        local = merge.local(self.root, self.base, "check")
        self.assertEqual((local["mode"], local["required_approvals"]), ("team", 2))
        api = FakeHub(self.base, head)
        self.assertEqual(self.evaluate(api), [])
        self.assertEqual(api.runs[-1]["conclusion"], "action_required")
        api.reviews = [approval(2, head), approval(3, head)]
        self.evaluate(api)
        self.assertEqual(api.runs[-1]["conclusion"], "success")
        api.reviews.append(approval(2, head, "DISMISSED"))
        self.evaluate(api)
        self.assertEqual(api.runs[-1]["conclusion"], "action_required")

    def test_one_person_confirmation_is_bound_to_this_actor_check_and_commit(self):
        self.write(POLICY, "version: 1\nmode: personal\n")
        base = self.commit()
        self.write("api.py", "def submit(): return 4")
        head = self.commit()
        api = FakeHub(base, head)
        self.evaluate(api)
        run = api.runs[-1]
        self.assertEqual(run["actions"][0]["identifier"], "confirm-version")
        event = dict(kind="confirm", sha=head, check_id=run["id"], sender=person(1),
                     binding=binding(4, base, head, "main"), delivery="record")
        for bad in (dict(sha="a"*40), dict(sender=person(2)), dict(check_id=0),
                    dict(sender=dict(person(1), type="Bot")), dict(binding=binding(5, base, head, "main"))):
            self.evaluate(api, {**event, **bad})
            self.assertNotIn("confirmation", self.state)
        self.evaluate(api, event)
        self.assertEqual(run["conclusion"], "success")
        self.assertEqual(self.state["confirmation"]["actor"], 1)
        self.write("api.py", "def submit(): return 5")
        api.pr["head"]["sha"] = self.commit()
        self.evaluate(api)
        self.evaluate(api, event)
        self.assertNotIn("confirmation", self.state)
        self.assertEqual(api.runs[-1]["conclusion"], "action_required")

    def test_independent_evidence_and_review_failures(self):
        self.write("orders.py", "def _limit(): return 4\n")
        self.write(".github/framework/requests/4.json", "{}")
        api = FakeHub(self.base, self.commit())
        api.reviews = [approval(n, api.pr["head"]["sha"]) for n in (2, 3)]
        packets = self.evaluate(api, fail="R008")
        self.assertEqual(len(packets), 2)
        for packet in packets:
            self.assertIn("+def _limit(): return 4", packet["change"]["diff"])
            self.assertIn("return 4", packet["contract"]["context"]["orders.py"])
            self.assertEqual(packet["contract"]["design"], "return four")
        self.assertEqual(api.runs[-1]["conclusion"], "failure")
        self.assertIn("0/1 R008", api.runs[-1]["output"]["summary"])
        self.state = {}
        with self.assertRaises(ValueError):
            self.evaluate(api, shared=True)
        self.assertEqual(api.runs[-1]["conclusion"], "failure")

    def test_privacy_and_security_are_separate_required_results_and_invalidate_old_reviews(self):
        self.write("orders.py", "def _limit(): return 4\n")
        api = FakeHub(self.base, self.commit())
        api.reviews = [approval(n, api.pr["head"]["sha"]) for n in (2, 3)]
        for key in ("privacy", "security"):
            with self.subTest(check=key):
                self.state = {}
                packets = self.evaluate(api, fail=key)
                self.assertEqual(len(packets), 2)
                self.assertEqual(sum(key in p["required_ids"] for p in packets), 1)
                self.assertEqual(api.runs[-1]["conclusion"], "failure")
                self.assertIn(LABELS[key], api.runs[-1]["output"]["summary"])
                del self.state["reviews"][key]
                self.assertEqual(len(self.evaluate(api)), 2)
                self.assertEqual(api.runs[-1]["conclusion"], "success")

    def test_preflight_blocks_private_material_even_for_docs_without_model_or_echo(self):
        for path, key, sample in (("README.md", "privacy", "sample" + "@unit.example"),
                                  ("orders.py", "security", "api_key = " + repr("synthetic-only"))):
            with self.subTest(path=path):
                self.state = {}
                self.git("checkout", "-q", "--detach", self.base)
                self.write(path, sample + "\n")
                api = FakeHub(self.base, self.commit())
                local = merge.local(self.root, self.base, "check")
                self.assertEqual(local["local_checks"][key]["state"], "failed")
                self.assertEqual(self.evaluate(api), [])
                self.assertEqual(api.runs[-1]["conclusion"], "failure")
                self.assertNotIn(sample, json.dumps([api.runs, self.state, local]))

    def test_comment_only_and_new_python_cycle_and_reuse(self):
        self.write("store.py", "MAX = 3  # unchanged\n")
        cfg, change = inspect_change(self.root, self.base, self.commit())
        self.assertEqual(change["categories"], ["docs"])
        self.write("store.py", "# unchanged\nMAX = 3\n")
        self.assertEqual(inspect_change(self.root, self.base, self.commit())[1]["categories"], ["docs"])
        body = "    a = 1\n    b = 2\n    return a+b\n"
        self.write("store.py", "import orders\ndef _one():\n"+body+"def _two():\n"+body)
        api = FakeHub(self.base, self.commit())
        self.evaluate(api)
        self.assertTrue(self.state["change"]["cycles"])
        self.assertTrue(self.state["change"]["similar"])
        self.assertEqual(api.runs[-1]["conclusion"], "failure")

    def test_workflow_must_match_run_and_be_successful(self):
        self.write("README.md", "test")
        api = FakeHub(self.base, self.commit())
        api.actions.update(status="in_progress", conclusion=None)
        self.evaluate(api)
        self.assertEqual(api.runs[-1]["status"], "in_progress")
        self.state["started"] = time.time()-4000
        self.evaluate(api)
        self.assertEqual(api.runs[-1]["conclusion"], "timed_out")
        for change in (dict(head_sha="a"*40), dict(event="pull_request"), dict(run_attempt=2), dict(path="other.yml")):
            self.state = {}
            api = FakeHub(self.base, api.pr["head"]["sha"])
            api.actions.update(change)
            with self.assertRaises(ValueError):
                self.evaluate(api)
            self.assertEqual(api.runs[-1]["conclusion"], "failure")
        self.state = {}
        api = FakeHub(self.base, api.pr["head"]["sha"])
        api.actions["conclusion"] = "failure"
        self.evaluate(api)
        self.assertEqual(api.runs[-1]["conclusion"], "failure")

    def test_rejects_missing_zero_and_incomplete_test_counts_even_if_runner_is_green(self):
        self.write("README.md", "test")
        api = FakeHub(self.base, self.commit())
        for count in ("", "0/0", "1/0", "41/42"):
            api.counts = count
            self.evaluate(api)
            self.assertEqual(api.runs[-1]["conclusion"], "failure")
        self.assertIn("41/42", api.runs[-1]["output"]["summary"])

    def test_temporary_actions_failure_keeps_gate_closed_until_recovered(self):
        self.write("README.md", "new docs")
        api = FakeHub(self.base, self.commit())
        with patch.object(coordinator, "test_status", side_effect=coordinator.TemporaryFailure("503")):
            with self.assertRaises(coordinator.TemporaryFailure):
                self.evaluate(api)
        self.assertEqual(api.runs[-1]["conclusion"], "failure")
        self.assertIsNotNone(self.state["due"])
        self.evaluate(api)
        self.assertEqual(api.runs[-1]["conclusion"], "success")
        self.assertEqual([c[0] for c in api.calls].count("actions/workflows/framework-tests.yml/dispatches"), 1)

    def test_merge_needs_authorization_pinned_ruleset_and_exact_head(self):
        self.write("README.md", "documentation")
        head = self.commit()
        api = FakeHub(self.base, head)
        self.evaluate(api)
        self.assertEqual(merge.remote(api, 4, "status")["conclusion"], "success")
        with self.assertRaises(ValueError):
            merge.remote(api, 4, "review")
        self.assertTrue(merge.remote(api, 4, "review", post_request=True)["requested"])
        for expected, authorized, issuer in [(head, False, 73), ("a"*40, True, 73), (head, True, 900)]:
            api.issuer = issuer
            with self.assertRaises(ValueError):
                merge.remote(api, 4, "merge", expected, authorized)
        self.assertNotIn("PUT", [c[1] for c in api.calls])
        api.issuer = 73
        self.assertTrue(merge.remote(api, 4, "merge", head, True)["merged"])
        self.assertEqual(api.calls[-1], ("pulls/4/merge", "PUT", {"sha": head}))

    def test_retargeting_same_commit_requires_new_gate(self):
        self.write("README.md", "doc")
        head = self.commit()
        api = FakeHub(self.base, head)
        self.evaluate(api)
        api.pr["base"]["ref"] = "stable"
        with self.assertRaises(ValueError):
            merge.remote(api, 4, "status", app_id=73)
        old = self.state["key"]
        self.assertNotEqual(old, coordinator.identity(api.pr))

    def test_old_branch_cannot_skip_new_integration_risks(self):
        self.write("store.py", "import cache")
        main = self.commit()
        self.git("checkout", "-q", "--detach", self.base)
        self.write("cache.py", "import store")
        with self.assertRaisesRegex(ValueError, "最新目标分支"):
            inspect_change(self.root, main, self.commit())

    def test_same_head_in_two_prs_blocks_gate(self):
        self.write("docs/start.md", "start")
        api = FakeHub(self.base, self.commit())
        api.others = [dict(api.pr, number=23)]
        self.evaluate(api)
        self.assertEqual(api.runs[-1]["conclusion"], "failure")


class Webhooks(unittest.TestCase):
    def test_authentication_routing_replay_and_queue(self):
        with TemporaryDirectory() as root, patch.dict(os.environ, FRAMEWORK_WEBHOOK_SECRET="sample",
            FRAMEWORK_APP_ID="73", FRAMEWORK_DATABASE=str(Path(root)/"queue.db"),
            FRAMEWORK_TARGETS='{"team/app":["main"]}'):
            key = binding(4, "a"*40, "b"*40, "main")
            payload = dict(action="requested_action", repository=dict(full_name="team/app"),
                           installation=dict(id=9), sender=person(1), requested_action=dict(identifier="confirm-version"),
                           check_run=dict(id=8, app=dict(id=73), name=GATE, external_id=key, head_sha="b"*40))
            raw = json.dumps(payload).encode()

            def post(signature):
                return app.webhook(dict(REQUEST_METHOD="POST", PATH_INFO="/webhook", CONTENT_LENGTH=str(len(raw)),
                    HTTP_X_GITHUB_DELIVERY=str(uuid.uuid4()), HTTP_X_GITHUB_EVENT="check_run",
                    HTTP_X_HUB_SIGNATURE_256=signature, **{"wsgi.input": io.BytesIO(raw)}))

            self.assertEqual(post("no"), "401 Unauthorized")
            sig = "sha256=" + hmac.new(b"sample", raw, hashlib.sha256).hexdigest()
            self.assertEqual(post(sig), "202 Accepted")
            self.assertEqual(post(sig), "202 Accepted")
            with closing(app.open_db()) as db, patch.object(app, "handle") as handler:
                self.assertTrue(app.tick(db))
                self.assertFalse(app.tick(db))
                job = handler.call_args.args[1]
                self.assertEqual((job["kind"], job["number"], job["check_id"]), ("confirm", 4, 8))
            payload["check_run"]["app"]["id"] = 99
            self.assertIsNone(app.job("check_run", payload, "other"))
