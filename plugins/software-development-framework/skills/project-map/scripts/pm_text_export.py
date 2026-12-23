"""Publish three independent, plain Markdown views of one source snapshot."""
from hashlib import sha256
import json

from pm_arch import validate_flow
from pm_index import map_directory
from pm_text import documents
from pm_text_knowledge import knowledge_sections


def check_graph(data, current):
    arch = data["architecture"]
    if not current["lines"] or arch["stamp"] != current["stamp"] or arch["lines"] != current["lines"]:
        raise ValueError("graph does not match this project's current source revision")
    ids = {n["id"] for n in data["nodes"]}
    if len(ids) != len(data["nodes"]):
        raise ValueError("duplicate graph node")
    for node in data["nodes"]:
        if node["kind"] == "flow":
            steps = node.get("evidence", [])
            if steps:
                # Older source graphs can carry ordered prose without titles or transitions.
                normalized = [dict(step, title=step.get("title", step.get("role")),
                                   next=step.get("next", [{"to": i+1}] if i < len(steps) else []))
                              for i, step in enumerate(steps, 1)]
                node["evidence"] = validate_flow(node["id"], normalized, current["lines"], ids)
            continue
        for row in node.get("evidence", []):
            if type(row["line"]) is not int or not 1 <= row["line"] <= current["lines"].get(row["file"], 0):
                raise ValueError("graph evidence is outside the current source")
    for edge in data["edges"]:
        if edge["source"] not in ids or edge["target"] not in ids:
            raise ValueError("graph edge refers to an unknown node")


def curated(path):
    def adapt(scanned):
        data = json.loads(path.expanduser().read_text(encoding="utf-8"))
        try:
            check_graph(data, scanned["architecture"])
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("expected a project-map graph JSON") from exc
        return data
    return adapt


def publish(folder, docs):
    if folder.is_symlink():
        raise ValueError("choose a regular output directory")
    folder.mkdir(parents=True, exist_ok=True)
    paths = {folder / name: content.encode("utf-8") for name, content in docs.items()}
    fresh = {}
    for path, content in paths.items():
        if path.is_symlink() or (path.exists() and (not path.is_file() or path.read_bytes() != content)):
            raise ValueError(f"preserving existing {path.name}; choose a different --output directory")
        if not path.exists():
            fresh[path] = content
    written = []
    try:
        for path, content in fresh.items():
            with path.open("xb") as stream:
                written.append(path)
                stream.write(content)
    except OSError:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    return "\n".join(map(str, paths))


def export_text(snapshot, output, no_save):
    try:
        sections = knowledge_sections(snapshot.root, snapshot.data, snapshot.annotations)
        docs = documents(snapshot.data, sections)
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError("incomplete project-map data for text export") from exc
    text = "\n".join(docs.values())
    if no_save:
        return text.rstrip()
    if output is None:
        # A new version of a document or its sources must not replace hand-edited files.
        digest = sha256(text.encode("utf-8")).hexdigest()[:16]
        output = map_directory(snapshot.root) / "text" / digest
        if output.resolve().is_relative_to(snapshot.root):
            raise ValueError("Codex storage is inside the project; choose an explicit --output directory")
    return publish(snapshot.root / output.expanduser(), docs)
