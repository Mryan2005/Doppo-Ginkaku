"""Synthetic Android map used by the unit tests and the offline viewer test."""
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
sys.path.insert(0, str(SCRIPTS))

import pm_android
from project_map import graph, render


def fixture():
    with tempfile.TemporaryDirectory() as root:
        data = graph(Path(root))
    data["layers"] = pm_android.LAYERS
    data["kinds"].update(pm_android.KINDS)
    data["files"] = 4
    data["nodes"] = [
        dict(id=key, name=key.split(":")[1], kind=key.split(":")[0], layers=[layer],
             files=[path], room="Sample", summary="Example", declarations=[], evidence=[])
        for key, layer, path in (
            ("local:MainActivity", 0, "MainActivity.java"),
            ("source:layout/home", 0, "res/layout/home.xml"),
            ("source:values", 2, "res/values/strings.xml"),
            ("table:items", 2, "Store.kt"),
            ("local:Store", 3, "Store.kt"),
        )
    ]
    px = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lE"
          "QVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
    data["android"] = {
        "maps": {"local:MainActivity": ["home", "search"], "source:layout/home": ["home"]},
        "screens": {key: dict(title=key, source=key + ".xml", note="XML 模拟 </script>",
                              images={"zh-HK": px, "en": px}) for key in ("home", "search")},
        "missing": {},
    }
    return data


class AndroidTests(unittest.TestCase):
    def test_embed_static_resources_and_keep_code_as_evidence(self):
        data = fixture()
        page = render(data, view="2d")
        self.assertIn("function createAndroidPreview", page)
        self.assertNotIn("XML 模拟 </script>", page)
        del data["android"]
        self.assertNotIn("function createAndroidPreview", render(data))

    def test_reject_misplaced_classes_and_missing_ui(self):
        for layer in (1, 2):
            data = fixture()
            data["nodes"][-1]["layers"] = [layer]
            with self.assertRaisesRegex(ValueError, f"L{4-layer}"):
                render(data)
        data = fixture()
        del data["android"]["maps"]["source:layout/home"]
        with self.assertRaisesRegex(ValueError, "L4"):
            render(data)
        data["android"]["missing"]["source:layout/home"] = "未解析布局"
        pm_android.validate(data)

    def test_flow_uses_real_source_bounds_and_language_data_stays_in_l2(self):
        data = fixture()
        data["architecture"]["lines"] = {"Store.kt": 3}
        step = dict(title="Save", role="Write", file="Store.kt", line=3, next=[], links=["local:Store"])
        data["nodes"].append(dict(id="flow:save", kind="flow", layers=[1], evidence=[step]))
        pm_android.validate(data)
        step["line"] = 4
        with self.assertRaisesRegex(ValueError, "valid line"):
            pm_android.validate(data)
        step["line"] = 3
        data["nodes"][2].update(resourceType="locale", layers=[3])
        with self.assertRaisesRegex(ValueError, "L2"):
            pm_android.validate(data)

    def test_reject_dangling_references_and_remote_images(self):
        data = fixture()
        data["edges"] = [{"source": "local:MainActivity", "target": "missing"}]
        with self.assertRaisesRegex(ValueError, "edge"):
            render(data)
        data["edges"] = []
        data["android"]["screens"]["home"]["images"]["en"] = "https://example.invalid/image.png"
        with self.assertRaisesRegex(ValueError, "embedded"):
            render(data)


if __name__ == "__main__":
    print(render(fixture(), view="2d"))
