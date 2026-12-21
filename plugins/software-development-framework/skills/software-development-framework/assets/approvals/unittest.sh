python3 -B - <<'PY'
import os, unittest
suite = unittest.defaultTestLoader.discover("tests")
outcome = unittest.TextTestRunner().run(suite)
total = outcome.testsRun
passed = max(0, total - sum(len(items) for items in (
    outcome.failures, outcome.errors, outcome.skipped, outcome.expectedFailures, outcome.unexpectedSuccesses)))
with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
    print(f"counts={passed}/{total}", file=f)
raise SystemExit(0 if outcome.wasSuccessful() and total > 0 and passed == total else 1)
PY
