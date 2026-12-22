"""Disposable source trees and installed-style project map commands."""
import json
import os
import sys
import unittest

if __package__:
    from .project_cli import SKILLS, SCRIPTS as SCRIPTS, run_script, temp_root
else:
    from project_cli import SKILLS, SCRIPTS as SCRIPTS, run_script, temp_root

MAP = SKILLS / "project-map/scripts/project_map.py"
sys.path.insert(0, str(MAP.parent))


class MapCase(unittest.TestCase):
    def setUp(self, name="project", home="state"):
        self.work = temp_root(self)
        self.root = self.work / name
        self.root.mkdir(exist_ok=True)
        self.home = self.work / home
        self.env = dict(os.environ, CODEX_HOME=str(self.home))

    def save(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def invoke(self, *args, tool=MAP, projects=None, **options):
        roots = (self.root,) if projects is None else projects
        targets = [arg for root in roots for arg in ("--project", root)]
        return run_script(tool, *targets, *args, env=self.env, encoding="utf-8", **options)

    def output(self, *args, ok=True, **options):
        result = self.invoke(*args, **options)
        if not ok:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def read_json(self, *args, **options):
        return json.loads(self.output(*args, **options))


class PackageCase(MapCase):
    def setUp(self):
        super().setUp()
        self.save("pkg/__init__.py", "")

    def package(self):
        from pm_graph import graph

        self.data = graph(self.root)
        return next(n for n in self.data["nodes"] if n["id"] == "local:pkg")
