"""Read coordinator-supplied, comparable host usage. Never estimate a numeric range from source size."""
from eval_metrics import exclusive_tokens
from review_io import nonempty


def measured_range(usage, *, mode, effort, workload, model, project):
    if not isinstance(usage, list) or not project.is_dir() or not all(map(nonempty, (model, workload))):
        raise ValueError("expected a project, model, workload and a JSON array of task usage records")
    scope = dict(project=str(project.resolve()), mode=mode, model=model, budget=effort, workload=workload)
    totals, sessions, sources = [], set(), set()
    for row in usage:
        if not isinstance(row, dict):
            raise ValueError("expected task usage records")
        if row.get("source") != "usage" or row.get("complete") is not True:
            continue
        if any(row.get(key) != value for key, value in scope.items()):
            continue
        try:
            count = exclusive_tokens("task", row, model, effort, sessions, sources)
        except (KeyError, TypeError, AttributeError, ValueError) as error:
            raise ValueError("invalid, repeated or incompatible session evidence in --usage") from error
        if count is not None:
            totals.append(count)
    if len(totals) < 2:
        return None
    return dict(min=min(totals), max=max(totals), samples=len(totals))
