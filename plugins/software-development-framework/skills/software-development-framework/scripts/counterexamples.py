"""Keep a risky path and its control distinguishable from design through independent reruns."""
from collections import defaultdict

from review_io import nonempty


def case_pairs(key, links):
    """Use existing case IDs. The design's given/when/then is the single source of behavior."""
    if "counterexamples" not in links:
        return {}
    pairs = links["counterexamples"]
    if not isinstance(pairs, dict) or not pairs or not all(map(nonempty, pairs.values())):
        raise ValueError(f"{key}: counterexamples must map a risk case to a control case")
    cases = links.get("tests")
    if not isinstance(cases, list) or not all(map(nonempty, cases)):
        raise ValueError(f"{key}: counterexamples need linked tests")
    controls = set(pairs.values())
    if pairs.keys() & controls:
        raise ValueError(f"{key}: use separate risk and control cases")
    missing = (pairs.keys() | controls) - set(cases)
    if missing:
        raise ValueError(f"{key}: unlinked counterexample or control: {', '.join(sorted(missing))}")
    return pairs


def scenario_bodies(parts):
    """Index just the validated test blocks, excluding each name and standalone comments."""
    result = {}
    for part in parts:
        if not part.cases:
            continue
        lines = part.content.splitlines()
        for case, start in part.cases.items():
            body = []
            for index in range(start, len(lines)):
                line = lines[index]
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                if not line[0].isspace():
                    break
                body.append(line.rstrip())
            result[case] = tuple(body)
    return result


def check_scenarios(key, pairs, bodies):
    seen = {}
    for name in sorted(pairs.keys() | set(pairs.values())):
        if name not in bodies:
            raise ValueError(f"{key}: missing pseudocode test {name}")
        body = bodies[name]
        if body in seen:
            raise ValueError(f"{key}: {seen[body]} and {name} repeat the same scenario")
        seen[body] = name


def distinct_observations(key, pairs, cases):
    """Shared checks are fine, but each contrasted scenario needs its own observation."""
    owners = defaultdict(set)
    names = pairs.keys() | set(pairs.values())
    for name in sorted(names):
        selectors = cases.get(name)
        if not isinstance(selectors, (list, dict)) or not selectors or not all(map(nonempty, selectors)):
            raise ValueError(f"{key}: missing selectors for {name}")
    for name, selectors in cases.items():
        if not isinstance(selectors, (list, dict)):
            raise ValueError(f"{key}: invalid selectors for {name}")
        for selector in selectors:
            owners[selector].add(name)
    # Keep ordinary cases too, so a correctly labelled third scenario stays valid.
    distinct = {selector: next(iter(ids)) for selector, ids in owners.items() if len(ids) == 1}
    missing = names - set(distinct.values())
    if missing:
        raise ValueError(f"{key}: need distinct selectors for {', '.join(sorted(missing))}")
    return distinct


def independent_observations(key, pairs, public_cases, assertions):
    """Accept the verifier's own selectors, or infer a unique case from public IDs."""
    public = distinct_observations(key, pairs, public_cases)
    known = {selector for checks in public_cases.values() for selector in checks}
    observed = defaultdict(list)
    for selector, assertion in assertions.items():
        case = assertion.get("case", public.get(selector))
        if case is None:
            continue
        if not nonempty(case) or case not in public_cases or (selector in known and public.get(selector) != case):
            raise ValueError(f"{key}: invalid or relabelled assertion {selector}")
        observed[case].append(selector)
    return distinct_observations(key, pairs, observed)


def design_pairs(approved, identifiers, *, parts=None):
    """Reconstruct the selected pairs from the original design, including standalone runs."""
    coverage = approved.get("coverage", {})
    if not isinstance(coverage, dict):
        raise ValueError("expected design coverage")
    selected = {}
    for key in identifiers:
        links = coverage.get(key)
        if isinstance(links, dict) and "counterexamples" in links:
            selected[key] = case_pairs(key, links)
    if selected:
        from design_markdown import design_parts

        if not nonempty(approved.get("design")):
            raise ValueError("counterexamples need the approved pseudocode")
        try:
            bodies = scenario_bodies(parts if parts is not None else design_parts(approved["design"]))
        except SyntaxError as error:
            raise ValueError(error.msg) from error
        for key, pairs in selected.items():
            check_scenarios(key, pairs, bodies)
    return selected


def check_receipt_pairs(approved, receipt):
    rows = receipt.get("requirements", {})
    selected = design_pairs(approved, rows)
    if receipt.get("counterexamples", {}) != selected:
        raise ValueError("acceptance counterexamples differ from the design")
    for key, pairs in selected.items():
        row = rows[key]
        if not isinstance(row, dict) or not isinstance(row.get("cases"), dict) or not row.get("tests"):
            raise ValueError(f"{key}: counterexamples require executable evidence")
        distinct_observations(key, pairs, row["cases"])
