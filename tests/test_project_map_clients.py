"""End-to-end structured transfers from a dictionary client to a Python API."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
sys.path.insert(0, str(SCRIPTS))

from project_map import annotate, graph, render, report_data, Snapshot

FILES = {
    "models.py": """from dataclasses import dataclass

@dataclass
class FavoriteDTO:
    user_id: int
    word_id: int
    folder: str

@dataclass
class Favorite:
    __tablename__ = "favorites"
    id: int
    user_id: int
    word_id: int
    folder: str
""",
    "api.py": """from fastapi import FastAPI
from models import FavoriteDTO, Favorite
from service import save_favorite
app = FastAPI()

@app.post("/api/favorites")
def submit(dto: FavoriteDTO) -> Favorite:
    return validate(dto)

def validate(dto: FavoriteDTO) -> Favorite:
    if not dto.folder:
        raise ValueError
    return save_favorite(dto)
""",
    "service.py": """from models import FavoriteDTO, Favorite

def save_favorite(dto: FavoriteDTO) -> Favorite:
    return Favorite(id=1, user_id=dto.user_id, word_id=dto.word_id, folder=dto.folder)
""",
    "client.ts": """interface FavoriteDTO { user_id: number; word_id: number; folder: string }
export async function addFavorite(dto: FavoriteDTO) {
    const res = await fetch('/api/favorites', {
        method: 'POST', body: JSON.stringify(dto)
    });
    return res.json();
}
""",
}


def fixture(root):
    for file, body in FILES.items():
        (root / file).write_text(body, encoding="utf-8")
    return graph(root)


class ClientTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = fixture(self.root)

    def test_complete_request_and_response(self):
        report = report_data(self.data)
        objects = {s["id"]: s for s in report["transferObjects"]}
        self.assertEqual({s["name"]: s.get("table") for s in objects.values()},
                         {"FavoriteDTO": None, "Favorite": "favorites"})
        self.assertEqual(len(report["transfers"]), 8)
        self.assertIn("local:client.ts", {n["id"] for n in report["nodes"]})
        self.assertFalse(any("local:client.ts" in [e["source"], e["target"]] for e in report["edges"]))
        for name in ("FavoriteDTO", "Favorite"):
            path = ["addFavorite", "api:api.py:6:POST", "submit", "validate", "save_favorite"]
            if name == "Favorite":
                path.reverse()
            edges = [(s["fromFunction"] or s["source"], s["toFunction"] or s["target"])
                     for s in report["transfers"] if objects[s["objectId"]]["name"] == name]
            self.assertCountEqual(edges, list(zip(path, path[1:])))

    def test_axios_literal_and_refresh(self):
        client = self.root / "client.ts"
        snapshot = Snapshot(self.root, (), None)
        client.write_text("""const send = () => axios.post('/api/favorites?token=private-value',
            {user_id, word_id, folder: 'private-value'});""", encoding="utf-8")
        snapshot.refresh()
        report = report_data(snapshot.data)
        self.assertNotIn("private-value", json.dumps(report))
        self.assertEqual([s["fromFunction"] for s in report["transfers"] if s["source"] == "local:client.ts"], ["send"])
        client.unlink()
        snapshot.refresh()
        self.assertNotIn("local:client.ts", json.dumps(snapshot.data))

    def test_do_not_fabricate_client_routes_or_bodies(self):
        js = self.root / "client.ts"
        for code in ("// axios.post('/api/favorites', dto)", "axios.post(path, dto)",
                     "fetch('/api/favorites')", "window.fetch('https://elsewhere/api/favorites')",
                     "axios.post('/api/favorites', {user_id: 1})", "axios.post('/api/favorites', 123)"):
            js.write_text(code, encoding="utf-8")
            self.assertFalse(any(r["source"] == "local:client.ts" for r in report_data(graph(self.root))["transfers"]))
        js.write_text(FILES[js.name], encoding="utf-8")
        (self.root / "other.py").write_text(FILES["api.py"], encoding="utf-8")
        self.assertNotIn("local:client.ts", json.dumps(graph(self.root)))

    def test_missing_client_parser_keeps_backend(self):
        with patch.dict(sys.modules, {"tree_sitter": None}):
            data = graph(self.root)
        self.assertIn("requirements-map.txt", str(data["warnings"]))
        self.assertEqual(len(report_data(data)["transfers"]), 6)

    def test_javascript_local_object_and_hidden_values(self):
        (self.root / "form.js").write_text("""function send() {
  const draft = {user_id, word_id, folder: 'private-value'};
  return fetch('/api/favorites', {method: 'post', body: JSON.stringify(draft)});
}""", encoding="utf-8")
        data = report_data(graph(self.root))
        self.assertNotIn("private-value", json.dumps(data))
        self.assertIn(("local:form.js", "send", 3),
                      [(s["source"], s["fromFunction"], s["line"]) for s in data["transfers"]])

    def test_client_shadowing_incompatible_type_and_overwritten_parameter(self):
        js = self.root / "client.ts"
        send = "function submit(t: FavoriteDTO) { return axios.post('/api/favorites', t) }"
        for bad in (
            "function fetch(url, opts) {return 5}\n" + FILES[js.name],
            "const axios = mock();\n" + send,
            "import axios from './mock';\n" + send,
            "interface FavoriteDTO {wrong: boolean}\n" + send,
            "type FavoriteDTO = {folder: string};\n" + send,
            send.replace("return", "t = 1 as any; return"),
            send.replace("(t:", "(axios, t:"),
        ):
            js.write_text(bad, encoding="utf-8")
            with self.subTest(code=bad):
                self.assertNotIn("local:client.ts", {n["id"] for n in graph(self.root)["nodes"]})
        js.write_text("import axios from 'axios';\n" + send, encoding="utf-8")
        self.assertIn("local:client.ts", {n["id"] for n in graph(self.root)["nodes"]})

    def test_additional_schema_must_be_current_source_backed_and_field_only(self):
        obj = dict(id="dto:extra", name="FavoriteDTO", file="api.py", line=7, fields=[dict(name="key", type="int")])
        site = dict(objectId=obj["id"], source="local:api", target="local:service", kind="argument",
                    fromFunction="validate", toFunction="save_favorite", file="api.py", line=13)
        notes = dict(architecture=self.data["architecture"]["stamp"], transferObjects=[obj], transfers=[site])
        for wrong in [dict(site, source="missing"), dict(site, line=0), dict(site, line=10000),
                      dict(site, file="../x"), dict(site, objectId="?"), dict(site, target=site["source"], toFunction="validate")]:
            with self.assertRaises(ValueError):
                annotate(self.data, dict(notes, transfers=[wrong]))
        with self.assertRaises(ValueError):
            annotate(self.data, dict(notes, transferObjects=[dict(obj, fields=[dict(name="key", type="int", value=1)])]))
        annotate(self.data, dict(notes, architecture="stale"))
        self.assertNotIn("dto:extra", json.dumps(report_data(self.data)))
        annotate(self.data, notes)
        self.assertEqual(report_data(self.data)["transfers"][-1]["objectId"], obj["id"])


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        data = fixture(Path(tmp))
        data["project"] = "词典收藏 · 对象传输示例"
        print(render(data, view="2d"))
