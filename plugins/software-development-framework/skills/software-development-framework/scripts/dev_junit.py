"""Read JUnit outcomes and identify unambiguous assertion failures for repair checks."""

import re
from xml.etree import ElementTree


# A typed exception can be serialized as <failure> even before the assertion runs.
_ASSERTIONS = ("assertionerror", "assertionfailederror", "assertionfailure", "assertionexception",
               "assertfailedexception", "comparisonfailure", "multiplefailureserror")
_ASSERTION_MESSAGE = re.compile(
    r"^(?:assert\b|expected\b|(?:error:\s*)?expect\(|failed: did not (?:raise|warn)\b)", re.IGNORECASE
)
_TRACEBACK = "Traceback (most recent call last):"
_NON_TEST_PHASES = {"setup", "teardown", "startup", "collection", "initialization", "environment"}


def local_name(element):
    return element.tag.rsplit("}", 1)[-1]


def _assertion_type(kind):
    kind = kind.lower()
    return kind.endswith(_ASSERTIONS) or kind in {
        "xunit.sdk.equalexception", "xunit.sdk.notequalexception", "xunit.sdk.trueexception",
        "xunit.sdk.falseexception", "xunit.sdk.containsexception", "xunit.sdk.failexception",
    }


def _assertion_line(line):
    return _assertion_type(line.partition(":")[0]) or bool(_ASSERTION_MESSAGE.match(line))


def _summary_assertion(text):
    """An exception's continuation or echoed source is not its failure type."""
    if _TRACEBACK in text:
        tail = text.rsplit(_TRACEBACK, 1)[-1]
        error = next((line for line in tail.splitlines() if line and not line[0].isspace()), "")
        return _assertion_line(error)
    first, _, rest = text.partition("\n")
    if _assertion_line(first):
        return True
    # Some exporters prefix a rewritten assertion with a custom explanation.
    # A bare exception class is ambiguous. Descriptions need not contain spaces.
    return (":" not in first and not re.fullmatch(r"[a-zA-Z_][\w.]*", first)
            and rest.lstrip().startswith("assert "))


def _assertion_reason(failure):
    kind = failure.get("type", "").strip()
    if kind and kind.lower() != "failure":
        return _assertion_type(kind)
    message = failure.get("message", "").strip()
    body = (failure.text or "").strip()
    if not message and not body:
        return True  # Bare <failure/> is the legacy JUnit assertion marker.
    # pytest reports the terminating exception after the source location.
    terminal = re.search(r"\.py:\d+: ([\w.]+)$", body)
    if terminal and terminal[1] != "Failed":
        return _assertion_type(terminal[1])
    if _TRACEBACK in body:
        return _summary_assertion(body)
    if message:
        return _summary_assertion(message)
    summary = re.search(r"^E[ \t]+(.+)$", body, re.MULTILINE)
    return _summary_assertion(summary[1] if summary else body)


def _assertion_failure(case, children):
    if "failure" not in children or children & {"error", "skipped"}:
        return False
    states = {case.get(key, "").strip().lower() for key in ("status", "result")}
    if states - {"", "run", "completed", "fail", "failed", "failure"}:
        return False
    failures = [child for child in case if local_name(child) == "failure"]
    if len(failures) != 1:
        return False
    failure = failures[0]
    phases = {node.get("phase", "").strip().lower() for node in (case, failure)}
    return not phases & _NON_TEST_PHASES and _assertion_reason(failure)


def case_status(case, children):
    status = case.get("status", "").strip().lower()
    result = case.get("result", "").strip().lower()
    attributes = {status, result}
    if children & {"failure", "error"} or attributes & {"fail", "failed", "failure", "error"}:
        return "failed"
    if "skipped" in children or attributes & {"notrun", "not_run", "skipped", "disabled", "suppressed"}:
        return "skipped"
    if (status in {"", "run", "passed", "pass", "success"}
            and result in {"", "completed", "passed", "pass", "success"}):
        return "passed"
    return "unverified"


def _case_counts(cases):
    failures = errors = skipped = 0
    for case in cases:
        children = {local_name(child) for child in case}
        status = case_status(case, children)
        if status == "failed":
            # A generic status="failed" can accompany a more specific <error/>.
            attributes = {case.get(key, "").strip().lower() for key in ("status", "result")}
            if "error" in children or ("failure" not in children and "error" in attributes):
                errors += 1
            else:
                failures += 1
        elif status == "skipped":
            skipped += 1
    return failures, errors, skipped


def _suite_cases(suite):
    if (case_status(suite, {local_name(child) for child in suite}) != "passed"
            or any(int(suite.get(key, "0")) < 0 for key in ("failures", "errors", "skipped", "disabled"))):
        raise ValueError("invalid or incomplete JUnit suite")
    cases = [case for case in suite.iter() if local_name(case) == "testcase"]
    if any(not case.get("name", "").strip() for case in cases):
        raise ValueError("unnamed JUnit testcase")
    if "tests" in suite.attrib and int(suite.get("tests")) != len(cases):
        raise ValueError("JUnit test count differs from reported cases")
    return cases


def check_suite_counts(suite):
    """Reject partial JUnit exports where omitted cases could hide skips or failures."""
    cases = _suite_cases(suite)
    failures, errors, skipped = _case_counts(cases)
    for field, actual in (("errors", errors), ("failures", failures)):
        if field in suite.attrib and int(suite.get(field)) != actual:
            raise ValueError(f"JUnit {field} count differs from reported cases")
    if any(int(suite.get(key, "0")) > skipped for key in ("skipped", "disabled")):
        raise ValueError("JUnit suite reports skipped or disabled tests without case evidence")


def _case_key(element):
    name = element.get("name")
    namespace = element.get("classname")
    return f"{namespace}#{name}" if namespace else name


def read_results(report, *, strict=False):
    root = ElementTree.fromstring(report)
    if local_name(root) not in {"testsuites", "testsuite"}:
        raise ValueError("expected a JUnit testsuite or testsuites report")
    results = {}
    assertion_failures = set()
    suite_failed = False
    for element in root.iter():
        tag = local_name(element)
        if tag in {"testsuite", "testsuites"}:
            if strict:
                check_suite_counts(element)
            suite_failed |= any(int(element.get(count, "0")) > 0 for count in ("failures", "errors"))
            continue
        if tag != "testcase" or not element.get("name"):
            continue

        key = _case_key(element)
        children = {local_name(child) for child in element}
        status = case_status(element, children)
        suite_failed |= status == "failed"
        if key in results:
            results[key] = "ambiguous"
            assertion_failures.discard(key)
            continue
        results[key] = status
        if _assertion_failure(element, children):
            assertion_failures.add(key)
    return results, suite_failed, sorted(assertion_failures)
