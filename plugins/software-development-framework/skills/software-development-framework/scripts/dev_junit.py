"""Read JUnit outcomes and identify unambiguous assertion failures for repair checks."""

from xml.etree import ElementTree


def local_name(element):
    return element.tag.rsplit("}", 1)[-1]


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
        if "failure" in children and "error" not in children:
            assertion_failures.add(key)
    return results, suite_failed, sorted(assertion_failures)
