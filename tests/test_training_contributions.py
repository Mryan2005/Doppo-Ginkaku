"""Exercise contribution creation and PR delivery without contacting GitHub."""
from base64 import b64decode
import json
import os
from pathlib import Path
import shutil
import sys


if __package__:
    from .project_cli import TrainingCliTests, run_script, temp_root
else:
    from project_cli import TrainingCliTests, run_script, temp_root

REPO = "Mryan2005/Doppo-Ginkaku"
AREA = "plugins/software-development-framework/skills/train/assets/community/"
FIRST = {"stage": "wish", "title": "续写草稿", "tags": ["评论", "草稿"],
         "prompt": "我想在退出阅读页后继续写未发送的评论。"}
SECOND = {"stage": "design", "title": "恢复位置", "tags": ["阅读"],
          "prompt": "章节更新后如何恢复上次的阅读位置？", "exception": "原章节被删除了，要如何提示？"}


class ContributionTests(TrainingCliTests):
    def setUp(self):
        self.root = temp_root(self)
        self.project = self.root / "empty-project"
        self.project.mkdir()
        self.home = self.root / "codex"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.env = {**os.environ, "CODEX_HOME": str(self.home), "PATH": str(self.bin)}
        self.skill = shutil.copytree(self.skill, self.root / "plugin/skills/train")
        self.requests = self.root / "requests"

    def cli(self, script, *args, data=None, error=False):
        return self.training_command(script, *args, input=json.dumps(data), env=self.env,
                                     cwd=self.project, error=error)

    def create(self, row=FIRST, *args, **kwargs):
        return self.cli("cases.py", "create", *args, data=row, **kwargs)

    def test_local_creation_does_not_publish_or_create_feedback(self):
        self.assertFalse(self.create(FIRST, "--no-save")["saved"])
        self.assertEqual(self.cli("cases.py", "list", "--drafts"), {})
        self.assertFalse(self.home.exists())
        new = self.create()
        self.assertTrue(new["saved"])
        self.assertEqual(self.create(), new)
        key = new["id"]
        self.assertEqual(self.cli("cases.py", "list", "--drafts"), {key: FIRST["title"]})
        self.assertNotIn(key, self.cli("cases.py", "list"))
        self.assertEqual(self.cli("cases.py", "show", key, "--drafts")["prompt"], FIRST["prompt"])
        files = [p for p in self.home.rglob("*") if p.is_file()]
        self.assertEqual([p.name for p in files], [key + ".json"])
        self.assertEqual(json.loads(files[0].read_text()), FIRST)
        self.assertFalse(self.requests.exists())

    def test_local_wording_is_never_a_contribution(self):
        draft = self.create()["id"]
        before = self.cli("upload.py", "preview", draft)
        local = {"id": "dev-0123456789ab", "tags": ["sidebar"], "choice": "interpret",
                 "source": {"kind": "user", "ref": "R1"}, "outcome": "accepted", "evidence": "confirmed",
                 "applies_to": {"stage": "dev", "module": "sidebar", "phrase": "私有示例短语"},
                 "details": {"meaning": "折叠侧栏", "boundary": "保留内容"}}
        result = run_script("design_experience.py", "--project", self.project, "--scope", "wording",
                            "record", "0", env=self.env, input=json.dumps(local), text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.cli("cases.py", "list", "--drafts"), {draft: FIRST["title"]})
        self.create(local, error=True)
        self.cli("upload.py", "preview", local["id"], error=True)
        self.cli("upload.py", "plan", draft, local["id"], "--approved", before["digest"], error=True)
        self.assertEqual(self.cli("upload.py", "preview", draft), before)
        calls = self.cli("upload.py", "plan", draft, "--approved", before["digest"])
        self.assertEqual(json.loads(calls["create_file"]["content"]), [FIRST])
        self.assertNotIn(local["id"], json.dumps(calls))

    def test_fresh_inputs_only_and_no_secrets(self):
        for bad in (None, [], [FIRST, SECOND], {**FIRST, "source": "project"},
                    {**FIRST, "evidence": "private"}, {**FIRST, "stage": "../repo"},
                    {**FIRST, "choice": "ask"}, {**FIRST, "tags": ["*"]},
                    {**FIRST, "prompt": self.cli("cases.py", "show", "wish-01")["prompt"]},
                    {**FIRST, "variant": FIRST["prompt"]}, {**FIRST, "tags": ["name@example.org"]},
                    {**FIRST, "title": "/home/user/secret"}, {**FIRST, "exception": "token=abc"}):
            self.create(bad, error=True)
        for bad in ("wish-01", "../../private", "feedback-02"):
            self.cli("upload.py", "preview", bad, error=True)
        self.env["SDF_ISOLATED_REVIEW"] = "1"
        self.create(error=True)
        self.cli("cases.py", "list", "--drafts", error=True)
        self.assertFalse(self.home.exists())

    def test_selected_batch_reappears_only_when_packaged(self):
        a, b = self.create()["id"], self.create(SECOND)["id"]
        one = self.cli("upload.py", "preview", a)
        self.assertEqual(json.loads(one["content"]), [FIRST])
        both = self.cli("upload.py", "preview", a, b)
        self.assertEqual(both, self.cli("upload.py", "preview", b, a))
        self.assertEqual(both["repository"], REPO)
        self.assertTrue(both["path"].startswith(AREA))
        self.cli("upload.py", "plan", a, b, "--approved", one["digest"], error=True)
        self.cli("upload.py", "plan", a, "--fork", "tester", "--approved", one["digest"], error=True)
        commands = self.cli("upload.py", "plan", a, b, "--approved", both["digest"])
        self.assertEqual(commands["create_file"]["content"], both["content"])
        self.assertEqual(commands["create_pull_request"]["base"], "main")
        self.assertEqual(commands["create_pull_request"]["head"], both["branch"])
        self.assertNotEqual(both["branch"], "main")
        directory = self.skill / "assets/community"
        directory.mkdir(exist_ok=True)
        (directory / Path(both["path"]).name).write_text(both["content"])
        self.assertEqual(self.cli("cases.py", "show", b, "exception")["prompt"], SECOND["exception"])
        self.assertIsNone(self.cli("cases.py", "notes", a)["discussion"])
        self.cli("cases.py", "show", a, "variant", error=True)
        self.cli("upload.py", "preview", b, error=True)

    def fake_github(self):
        gh = self.bin / "gh"
        gh.write_text("#!" + sys.executable + "\n" + r'''
import json, os, sys
from pathlib import Path
assert sys.argv[1:5] == ["api", "--hostname", "github.com", "--method"]
method, path = sys.argv[5:7]
body = json.load(sys.stdin) if "--input" in sys.argv else {}
root = Path(__file__).parent.parent
with (root / "requests").open("a") as log:
    log.write(json.dumps([method, path, body]) + "\n")
mode = os.environ.get("MOCK_RESULT")
if "/pulls?" in path:
    result = [{"state":"open", "html_url":"existing"}] if mode == "existing" else []
elif path.endswith("/branches/main"):
    result = {"commit":{"sha":"base"}}
elif path.endswith("/git/refs"):
    result = {"object":{"sha":body["sha"]}, "ref":body["ref"]}
elif method == "PUT":
    (root / "pending").write_text(json.dumps([path.split("/contents/")[1],body["content"]]))
    result = {"commit":{"sha":"new"}}
elif "/compare/" in path:
    filename, content = json.loads((root / "pending").read_text())
    result = {"files":[{"filename":filename, "status":"added"}]}
elif "/contents/" in path:
    result = {"content":"" if mode == "mismatch" else json.loads((root / "pending").read_text())[1]}
elif path.endswith("/pulls"):
    result = {"head":{"sha":"new"}, "base":{"ref":"main","repo":{"full_name":path[6:-6]}},
              "html_url":"https://github.com/" + path[6:-6] + "/pull/1"}
else:
    raise AssertionError(path)
print(json.dumps(result))
''')
        gh.chmod(0o700)

    def test_approval_and_verified_pull_request(self):
        self.fake_github()
        key = self.create()["id"]
        info = self.cli("upload.py", "preview", key)
        self.cli("upload.py", "submit", key, error=True)
        self.cli("upload.py", "submit", key, "--approved", "wrong", error=True)
        self.assertFalse(self.requests.exists())
        send = ["upload.py", "submit", key, "--approved", info["digest"]]
        receipt = self.cli(*send)
        self.assertEqual(receipt["url"], f"https://github.com/{REPO}/pull/1")
        requests = [json.loads(line) for line in self.requests.read_text().splitlines()]
        writes = [r for r in requests if r[0] != "GET"]
        self.assertEqual([r[0] for r in writes], ["POST", "PUT", "POST"])
        self.assertTrue(all(r[1].startswith(f"repos/{REPO}/") for r in requests))
        self.assertEqual(writes[1][2]["branch"], info["branch"])
        self.assertEqual(b64decode(writes[1][2]["content"]).decode(), info["content"])
        self.assertEqual(writes[2][2]["base"], "main")
        self.env["MOCK_RESULT"] = "existing"
        self.assertEqual(self.cli(*send)["status"], "existing")
        self.env["MOCK_RESULT"] = "mismatch"
        self.cli(*send, error=True)
        sent = [json.loads(line) for line in self.requests.read_text().splitlines()]
        self.assertEqual(sum(r[1].endswith("/pulls") for r in sent), 1)
        draft, = self.home.rglob("*.json")
        draft.write_text(json.dumps(SECOND))
        self.cli(*send, error=True)
