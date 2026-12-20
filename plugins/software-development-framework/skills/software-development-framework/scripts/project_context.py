"""Read project-map pins without loading the optional semantic analysis dependencies."""
import json
from pathlib import Path
import sys


def check_project_context(project, packet):
    if "project_context" not in packet:
        return
    directory = str(Path(__file__).resolve().parents[2] / "project-map" / "scripts")
    sys.path.insert(0, directory)
    try:
        from pm_workspace import check_context
        check_context(project, packet["project_context"])
    finally:
        sys.path.remove(directory)


def read_context(project, path, stage):
    page = json.loads(path.read_bytes())
    if not isinstance(page, dict) or page.get("stage") != stage or "project_context" not in page:
        raise ValueError(f"capture current context with --stage {stage}")
    check_project_context(project, page)
    return page["project_context"]
