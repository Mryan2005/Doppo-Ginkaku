import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPTS = (Path(__file__).resolve().parents[1]
           / "plugins/software-development-framework/skills/software-development-framework/scripts")


class ProjectCliTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.home = root / "codex home"
        self.project = root / "first" / "app"
        self.other = root / "second" / "app"
        for project in (self.project, self.other):
            project.mkdir(parents=True)

    def invoke(self, script, *args, content="", error=None):
        result = subprocess.run(
            [sys.executable, "-B", SCRIPTS / script, *args],
            cwd=self.project, env={**os.environ, "CODEX_HOME": str(self.home)},
            input=content, encoding="utf-8", capture_output=True,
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
