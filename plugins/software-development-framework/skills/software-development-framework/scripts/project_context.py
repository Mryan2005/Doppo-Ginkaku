"""Read project-map pins without loading the optional semantic analysis dependencies."""
from pathlib import Path
import sys

from review_io import read_json


def workspace_module():
    """The file inventory works without the optional semantic index."""
    directory = str(Path(__file__).resolve().parents[2] / "project-map" / "scripts")
    sys.path.insert(0, directory)
    try:
        import pm_workspace
        return pm_workspace
    finally:
        sys.path.remove(directory)


def check_project_context(project, packet):
    if "project_context" in packet:
        workspace_module().check_context(project, packet["project_context"])


def source_context(project):
    return workspace_module().workspace(project)[0]


def read_context(project, path, stage):
    page = read_json(path)
    if not isinstance(page, dict) or page.get("stage") != stage or "project_context" not in page:
        raise ValueError(f"capture current context with --stage {stage}")
    check_project_context(project, page)
    return page["project_context"]
