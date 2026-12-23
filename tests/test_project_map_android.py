"""Synthetic Android map used by the unit tests and the offline viewer test."""
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
sys.path.insert(0, str(SCRIPTS))

import pm_android
from project_map import annotate, graph, render, report_data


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


def transfer_fixture():
    data = fixture()
    data["architecture"]["lines"] = {"MainActivity.java": 10, "Store.kt": 10}
    data["nodes"][2]["transferHint"] = "界面文字 <b>没有对象传递</b>"
    obj = dict(id="model:item", name="Item", file="Store.kt", line=1,
               fields=[dict(name="id", type="Long")])
    business, transfers = [], []
    for i, name in enumerate(("添加收藏", "导入收藏")):
        flow = f"flow:{i}"
        step = dict(text=name, file="MainActivity.java", line=i+2, links=["local:Store"])
        business.append(dict(name=name, room="收藏", summary=name, steps=[step]))
        # The second flow shares Store.save and the table but has no direct flow endpoint.
        source = "local:MainActivity"
        caller = ("MainActivity.add", "MainActivity.importItems")[i]
        if i == 0:
            transfers.append(dict(flowId=flow, objectId=obj["id"], kind="request", source=source,
                                  fromFunction=caller, target=flow, file=step["file"], line=step["line"]))
            source, caller = flow, ""
        transfers.extend([
            dict(flowId=flow, objectId=obj["id"], kind="argument", source=source, fromFunction=caller,
                 target="local:Store", toFunction="Store.save", file=step["file"], line=i+4),
            dict(flowId=flow, objectId=obj["id"], kind="write", source="local:Store",
                 fromFunction="Store.save", target="table:items", file="Store.kt", line=i+6),
        ])
    annotate(data, dict(architecture=data["architecture"]["stamp"], business=business,
                        transferObjects=[obj], transfers=transfers))
    return data


def inbox_fixture():
    data = transfer_fixture()
    android = data["android"]
    locales = {}
    for lang, count, empty, clear in [("zh", "{count} 条未读", "收件箱为空", "清空"),
                                      ("en", "Unread: {count}", "Empty inbox", "Clear")]:
        locales[lang] = dict(count=count, empty=empty, clear=clear, unreadLabel="Unread" if lang == "en" else "未读", rows=[
            dict(title="Build <img src=x>", body="</script> & " + lang, unread=True),
            dict(title="Archive", body="Draft", unread=False)])
    android["screens"]["alerts"] = dict(title="Alerts", source="alerts.xml", note="Example",
        inbox=dict(itemSource="card.xml", bindingSource="Feed.kt:12", accent="#2356ba", locales=locales,
                   icon=android["screens"]["home"]["images"]["en"]))
    for layouts in android["maps"].values():
        layouts.append("alerts")
    return data


class AndroidTests(unittest.TestCase):
    def test_notification_preview(self):
        page = render(inbox_fixture())
        self.assertNotIn("Build <img src=x>", page)
        for bad in (dict(icon="https://example.invalid/icon"), dict(accent="url(x)"),
                    dict(bindingSource=""), dict(locales={}), dict(itemSource=None)):
            data = inbox_fixture()
            data["android"]["screens"]["alerts"]["inbox"].update(bad)
            with self.assertRaises(ValueError):
                render(data)
        data = inbox_fixture()
        data["android"]["screens"]["alerts"]["inbox"]["locales"]["en"]["rows"][0]["unread"] = "false"
        with self.assertRaisesRegex(ValueError, "notification row"):
            render(data)

    def test_transfer_flow_must_resolve_to_a_business_node(self):
        data = transfer_fixture()
        pm_android.validate(data)
        sites = report_data(data)["transfers"]
        self.assertEqual([s["flowId"] for s in sites], ["flow:0"] * 3 + ["flow:1"] * 2)
        raw = {key: value for key, value in sites[-1].items() if key != "label"}
        for invalid in ("local:Store", "flow:missing", "", None, 0):
            with self.subTest(flow=invalid), self.assertRaisesRegex(ValueError, "flowId"):
                annotate(data, dict(architecture=data["architecture"]["stamp"],
                                    transfers=[dict(raw, flowId=invalid)]))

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
    print(render(inbox_fixture(), view="2d"))
