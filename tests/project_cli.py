import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/software-development-framework"
SKILLS = PLUGIN / "skills"
SCRIPTS = SKILLS / "software-development-framework/scripts"


def script_path():
    return patch.object(sys, "path", [str(SCRIPTS), *sys.path])


def temp_root(case):
    directory = TemporaryDirectory()
    case.addCleanup(directory.cleanup)
    return Path(directory.name)


def run_script(script, *args, **kwargs):
    return subprocess.run([sys.executable, "-B", SCRIPTS / script, *args], capture_output=True, **kwargs)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safeguards():
    return {
        "privacy": {"status": "not_applicable", "evidence": "Fixture computes a local number without user data."},
        "security": {"status": "pass", "evidence": "Fixture preserves the input boundary and has no external writes."},
    }


def write_receipts(design, packet, syntax, logic, candidate, *, threads):
    design.write_bytes(candidate["design"].encode())
    packet.write_bytes(json.dumps(candidate).encode())
    checks = dict(format="markdown", dialect=None, require_behavior=True, require_tests=True)
    syntax.write_text(json.dumps(dict(verdict="pass", review_thread=threads[0], checks=checks,
                                      sha256=digest(design))))
    logic.write_text(json.dumps(dict(verdict="pass", review_thread=threads[1], require_tests=True, safeguards=safeguards(),
                                     sha256=digest(packet), design_sha256=digest(design))))


class ProjectCliTests(unittest.TestCase):
    def setUp(self):
        root = temp_root(self)
        self.home = root / "codex home"
        self.project = root / "first" / "app"
        self.other = root / "second" / "app"
        for project in (self.project, self.other):
            project.mkdir(parents=True)

    def invoke(self, script, *args, content="", error=None):
        result = run_script(
            script, *args,
            cwd=self.project, env={**os.environ, "CODEX_HOME": str(self.home)},
            input=content, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
        if error:
            self.assertIn(error, result.stderr)
            self.assertEqual(result.stdout, "")
        for project in (self.project, self.other):
            self.assertEqual(list(project.iterdir()), [])
        return result.stdout

    def invoke_json(self, script, *args, project=None, value=None, error=None):
        output = self.invoke(
            script, "--project", project or self.project, *args,
            content=json.dumps(value, ensure_ascii=False) if value is not None else "", error=error,
        )
        if not error:
            return json.loads(output)


class TrainingCliTests(unittest.TestCase):
    skill = SKILLS / "train"

    def training_command(self, script, *args, cwd, env, error, **options):
        result = run_script(self.skill / "scripts" / script, *args, cwd=cwd, env=env,
                            text=True, timeout=10, **options)
        self.assertEqual(list(cwd.iterdir()), [])
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        if error:
            self.assertEqual(result.stdout, "")
            return
        return json.loads(result.stdout)
