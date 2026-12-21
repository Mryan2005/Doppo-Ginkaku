"""Read-only project inspection and deterministic Framework Approvals policy."""
from hashlib import sha256

GATE = "Framework Approvals / Merge Gate"
POLICY = ".github/framework/approvals.yml"
WORKFLOW = ".github/workflows/framework-tests.yml"


class IncompleteEvidence(ValueError):
    """Only include messages safe to show on a public check."""


def binding(number, base, head, ref):
    return f"fa:1:{number}:{base}:{head}:{sha256(ref.encode()).hexdigest()}"
