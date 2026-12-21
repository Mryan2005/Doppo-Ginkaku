"""External JUnit adapter for the public calibration suite. Run with python3 -I -B."""

from pathlib import Path
import runpy
import sys
from xml.etree import ElementTree as XML


def grade(checks, output):
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    sys.path.insert(0, str(Path.cwd()))
    tests = runpy.run_path(str(checks / "acceptance.py"))
    suite = XML.Element("testsuite")
    failed = False
    for name, test in sorted(tests.items()):
        if not name.startswith("test_"):
            continue
        case = XML.SubElement(suite, "testcase", name=name)
        try:
            test()
        except AssertionError:
            XML.SubElement(case, "failure")
            failed = True
        except Exception:
            XML.SubElement(case, "error")
            failed = True
    XML.ElementTree(suite).write(output, encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    sys.exit(grade(Path(sys.argv[1]), Path(sys.argv[2])))
