"""Only routine success rows can disappear from the default view of public output."""
import json
import unittest

if __package__:
    from .project_cli import digest, run_script, temp_root
else:
    from project_cli import digest, run_script, temp_root


class PublicOutput(unittest.TestCase):
    def setUp(self):
        self.log = temp_root(self) / "tests.log"
        self.log.write_bytes(("test_one (test_s.Module) ... ok\n" * 450 +
                              "src/test_x.py::test_ok PASSED   [100%]\n"
                              "before\ncustom format\nextra\n"
                              "test_missing (test_s.Module) ... skipped 'optional'\n"
                              "test_two (test_s.Module) ... FAIL\n"
                              "UserWarning: 系统过期\n"
                              "Traceback (most recent call last):\n"
                              "AssertionError: 保留换行\n"
                              "错误：" + "汉" * 800 + "\n").encode())
        self.revision = digest(self.log)

    def view(self, *args, ok=True):
        page = run_script("brief_output.py", self.log, *map(str, args))
        self.assertEqual(page.returncode == 0, ok, page.stderr)
        if ok:
            return json.loads(page.stdout)

    def test_errors_have_a_separate_page_even_after_hundreds_of_successes(self):
        first = self.view("--limit", 2)
        self.assertEqual(first["sha256"], self.revision)
        self.assertEqual(first["success_rows"], 451)
        self.assertEqual(first["alerts"], 6)
        self.assertEqual(first["next"], 2)
        self.assertEqual([i for i, _ in first["attention"]], [455, 456])
        self.assertEqual([i for i, _ in first["other"]], [452, 453])
        later = self.view("--start", 2, "--expect", self.revision)
        self.assertEqual([i for i, _ in later["attention"]], [457, 458, 459, 460])
        self.assertEqual(later["other"], [[454, "extra"]])
        self.assertIsNone(later["next"])
        self.assertLess(len(later["attention"][-1][1]), 361)
        self.assertEqual(self.view("--line", 460, "--expect", self.revision)["line"], [460, "错误：" + "汉"*800])
        self.assertEqual(digest(self.log), self.revision)

    def test_search_includes_hidden_success_rows_and_rejects_stale_cursors(self):
        self.assertEqual(self.view("--find", "test_ok")["other"][0][0], 451)
        self.view("--line", 1, ok=False)
        self.view("--start", 1, ok=False)
        self.log.write_text("test_two (test_s.Module) ... ok but with a warning\n")
        self.view("--line", 1, "--expect", self.revision, ok=False)
        self.view("--start", 1, "--expect", self.revision, ok=False)
        self.assertEqual(self.view()["alerts"], 1)

    def test_symlink_is_not_followed(self):
        link = self.log.with_name("shortcut")
        link.symlink_to(self.log)
        self.log = link
        self.view(ok=False)

    def test_long_lines_show_the_alert_and_literal_match_in_context(self):
        self.log.write_text("x" * 800 + " Warning: new edits " + "y" * 800 + " R007 " + "z" * 800)
        self.assertIn("Warning: new edits", self.view()["attention"][0][1])
        self.assertIn("R007", self.view("--find", "R007")["attention"][0][1])
