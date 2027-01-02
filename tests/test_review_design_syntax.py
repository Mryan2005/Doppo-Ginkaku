from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


if __package__:
    from .project_cli import safeguards, script_path
else:
    from project_cli import safeguards, script_path

with script_path():
    import review_design_syntax as reviewer
    import review_session
    import review_design_logic as logic
    from review_design_logic import PROFILE as LOGIC_PROFILE
    from review_dev_change import ROLES


class ReviewSyntaxTests(unittest.TestCase):
    def test_scoped_effort_keeps_the_reviewer_isolated(self):
        try:
            import tomllib
        except ModuleNotFoundError:
            import tomli as tomllib
        with patch.dict(os.environ, {}, clear=True):
            for effort in (None, "high", "xhigh"):
                if effort:
                    os.environ["SDF_REASONING_EFFORT"] = effort
                profile = tomllib.loads(review_session.reviewer_config(LOGIC_PROFILE).decode())
                self.assertEqual(profile.get("model_reasoning_effort"), effort)
                self.assertFalse(profile["memories"]["use_memories"])
                self.assertFalse(profile["features"]["shell_tool"])
            os.environ["SDF_REASONING_EFFORT"] = 'high"\nsandbox_mode = "unsafe'
            with self.assertRaises(ValueError):
                review_session.reviewer_config(LOGIC_PROFILE)

    def test_reviewer_uses_fresh_home_and_only_candidate_context(self):
        packet = {"format": "pseudocode", "content": "return x", "syntax_checker": {"passed": False}}
        launched_homes = []
        profiles = [reviewer.PROFILE, LOGIC_PROFILE, *ROLES.values()]

        def fake_codex(command, **kwargs):
            home = Path(kwargs["env"]["CODEX_HOME"])
            launched_homes.append(home)
            self.assertEqual(set(p.name for p in home.iterdir()), {"auth.json", "config.toml"})
            self.assertEqual((home / "auth.json").stat().st_mode & 0o777, 0o600)
            profile = (home / "config.toml").read_text()
            instructions = profiles[len(launched_homes) - 1].read_text().strip()
            self.assertTrue(profile.startswith(instructions))
            self.assertEqual(profile.count("developer_instructions ="), 1)
            for setting in ("shell_tool = false", "use_memories = false",
                            "generate_memories = false", 'persistence = "none"'):
                self.assertIn(setting, profile)
            self.assertEqual(list(kwargs["cwd"].iterdir()), [])
            self.assertEqual(kwargs["env"]["SDF_ISOLATED_REVIEW"], "1")
            self.assertNotIn("CODEX_THREAD_ID", kwargs["env"])
            self.assertNotIn("AUTHOR_MEMORY", kwargs["env"])
            self.assertNotIn("resume", command)
            self.assertNotIn("fork", command)
            self.assertIn("--ephemeral", command)
            self.assertEqual(json.loads(kwargs["input"]), packet)
            result_file = Path(command[command.index("--output-last-message") + 1])
            schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
            answer = dict(verdict="fail", diagnostics=[dict(line=1, message="invalid")])
            semantic = len(launched_homes) > 1
            self.assertEqual("safeguards" in schema["required"], semantic)
            if semantic:
                self.assertEqual(set(schema["properties"]["safeguards"]["required"]), {"privacy", "security"})
                self.assertIn("safeguards", profile)
                answer["safeguards"] = safeguards()
            result_file.write_text(json.dumps(answer))
            events = [
                {"type": "thread.started", "thread_id": f"new-thread-{len(launched_homes)}"},
                {"type": "turn.started"},
                {"type": "turn.completed"},
            ]
            return subprocess.CompletedProcess(
                command, 0, "\n".join(map(json.dumps, events)).encode(), b""
            )

        with TemporaryDirectory() as directory:
            origin = Path(directory)
            (origin / "auth.json").write_text("test auth only")
            (origin / "AGENTS.md").write_text("author-only instructions")
            (origin / "history.jsonl").write_text("author history")
            (origin / "memories").mkdir()
            with patch.dict(os.environ, {
                "CODEX_HOME": str(origin),
                "CODEX_THREAD_ID": "author-thread",
                "AUTHOR_MEMORY": "private",
            }), patch.object(review_session.shutil, "which", return_value="/local/codex"), patch.object(
                review_session.subprocess, "run", side_effect=fake_codex
            ):
                receipts = [review_session.run_reviewer(packet, profile=profile) for profile in profiles]
        self.assertTrue(all(result["verdict"] == "fail" for result in receipts))
        self.assertEqual(len({result["review_thread"] for result in receipts}), len(profiles))
        self.assertEqual(len(set(launched_homes)), len(profiles))
        self.assertTrue(all(not home.exists() for home in launched_homes))

    def test_reviewer_rejects_extra_threads_tools_and_malformed_events(self):
        start = {"type": "thread.started", "thread_id": "review"}
        begin = {"type": "turn.started"}
        end = {"type": "turn.completed"}
        for invalid in (
            start, begin, {"type": None},
            {"type": "item.completed", "item": {"type": "command_execution"}},
        ):
            with self.subTest(invalid=invalid):
                output = "\n".join(map(json.dumps, [start, begin, invalid, end]))
                with self.assertRaises(ValueError):
                    review_session.review_thread(output.encode())

    def test_reviewer_cannot_override_parser_failure(self):
        source = b"def broken()\n    return 1\n"
        output = io.StringIO()
        with patch.object(reviewer.sys, "argv", ["review_design_syntax.py", "--format", "pseudocode", "-"]), patch.object(
            reviewer.sys, "stdin", io.TextIOWrapper(io.BytesIO(source))
        ), patch.object(
            reviewer, "run_reviewer"
        ) as model, redirect_stdout(output):
            self.assertEqual(reviewer.main(), 1)
            model.assert_not_called()
        receipt = json.loads(output.getvalue())
        self.assertEqual(receipt["verdict"], "fail")
        self.assertEqual(receipt["sha256"], hashlib.sha256(source).hexdigest())
        self.assertIn("expected ':'", receipt["parser_error"])

    def test_blocked_logic_review_keeps_both_fingerprints(self):
        design = "## D1 R1\n保留输入"
        packet = dict(design=design, evidence=[], coverage={"R1": dict(section="D1", tests=[], verification="保留输入")},
                      requirements=[dict(id="R1", source="用户", text="保留输入", status="confirmed")])
        raw = json.dumps(packet).encode()
        output = io.StringIO()
        with (patch.object(reviewer.sys, "argv", ["review_design_logic.py", "-"]),
              patch.object(reviewer.sys, "stdin", io.TextIOWrapper(io.BytesIO(raw))),
              patch.object(logic, "run_reviewer", side_effect=ValueError("offline")), redirect_stdout(output)):
            self.assertEqual(logic.main(), 2)
        receipt = json.loads(output.getvalue())
        self.assertEqual(receipt["verdict"], "blocked")
        self.assertEqual(receipt["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(receipt["design_sha256"], hashlib.sha256(design.encode()).hexdigest())

    def test_unavailable_reviewer_keeps_save_blocked(self):
        output = io.StringIO()
        with patch.object(reviewer.sys, "argv", ["review_design_syntax.py", "--format", "python", "-"]), patch.object(
            reviewer.sys, "stdin", io.TextIOWrapper(io.BytesIO(b"x = 1\n"))
        ), patch.object(
            reviewer, "run_reviewer", side_effect=ValueError("missing reviewer")
        ), redirect_stdout(output):
            self.assertEqual(reviewer.main(), 2)
        self.assertEqual(json.loads(output.getvalue())["verdict"], "blocked")


if __name__ == "__main__":
    unittest.main()
