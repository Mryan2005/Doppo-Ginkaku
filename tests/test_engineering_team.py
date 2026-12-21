import sys
import unittest
from unittest.mock import patch

if __package__:
    from .project_cli import SCRIPTS
else:
    from project_cli import SCRIPTS

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    from engineering_team import GROUPS, check_sessions, schedule


class TeamRouting(unittest.TestCase):
    def test_every_role_resolves_and_the_developer_cannot_accept(self):
        for mode in GROUPS:
            roles = schedule(mode)
            sessions = {role: f"worker-{i}" for i, group in enumerate(roles) for role in group}
            for group in roles:
                for path in group.values():
                    data = tomllib.loads((SCRIPTS.parent / path).read_text())
                    self.assertTrue(data["developer_instructions"].strip())
            self.assertEqual(check_sessions(mode, sessions), len(roles))
            with self.assertRaisesRegex(ValueError, "separate"):
                check_sessions(mode, dict(sessions, acceptance=sessions["development"]))
            with self.assertRaises(ValueError):
                check_sessions(mode, {"development": "worker-0"})

    def test_rigorous_handoff_and_verifier_roles_bound_without_self_certification(self):
        sessions = {key: key + "-id" for group in schedule("rigorous") for key in group}
        report = dict(verification="independent", mode="rigorous", developer=sessions["development"],
                      verifier=sessions["acceptance"], test_author=sessions["testing"],
                      design_sessions={role: sessions[role] for role in ("design", "syntax", "logic")},
                      reviews=dict(requirements=sessions["review"], code=sessions["code_review"]))
        self.assertEqual(check_sessions("rigorous", sessions, report), len(sessions))
        for fields in (dict(verification="replay"), dict(test_author="somebody"), dict(design_sessions={}),
                       dict(developer=sessions["review"]), dict(reviews={}), dict(verifier="nobody")):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                check_sessions("rigorous", sessions, {**report, **fields})


if __name__ == "__main__":
    unittest.main()
