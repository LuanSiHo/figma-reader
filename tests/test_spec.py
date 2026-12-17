import json
import os
import unittest

from figma_reader.commands import collect_assets
from figma_reader.spec import hex_color, make_context, padding, simplify

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "node.json")


def load():
    with open(FIXTURE, encoding="utf-8") as f:
        entry = json.load(f)["nodes"]["1:2"]
    return entry["document"], entry


class HexColorTest(unittest.TestCase):
    def test_opaque(self):
        self.assertEqual(hex_color({"r": 1, "g": 0.4, "b": 0, "a": 1}), "#FF6600")

    def test_alpha_and_paint_opacity_multiply(self):
        self.assertEqual(hex_color({"r": 0, "g": 0, "b": 0, "a": 0.5}, 0.5), "#000000@25%")


class PaddingTest(unittest.TestCase):
    def test_none_when_zero(self):
        self.assertIsNone(padding({}))

    def test_uniform(self):
        self.assertEqual(padding({k: 16 for k in ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft")}), 16)

    def test_mixed(self):
        self.assertEqual(padding({"paddingTop": 12, "paddingRight": 24, "paddingBottom": 12, "paddingLeft": 24}), "12 24 12 24")


class SimplifyTest(unittest.TestCase):
    def setUp(self):
        node, entry = load()
        variables = {"variables": {"VariableID:1:1": {"name": "Brand/Primary"}}}
        self.spec = simplify(node, None, make_context(entry, variables))
        self.kids = {c["id"]: c for c in self.spec["children"]}

    def test_root_auto_layout_and_visuals(self):
        s = self.spec
        self.assertEqual(s["size"], "343x180")
        self.assertNotIn("pos", s)
        self.assertEqual(s["layout"], {"dir": "vertical", "gap": 12, "padding": 16, "main": "SPACE_BETWEEN", "cross": "MIN"})
        self.assertEqual(s["fill"], ["#FFFFFF"])
        self.assertEqual(s["radius"], 12)
        self.assertEqual(s["effects"], ["shadow #000000@25% x=0 y=4 blur=8 spread=0"])

    def test_hidden_children_are_dropped(self):
        self.assertNotIn("1:4", self.kids)

    def test_text(self):
        t = self.kids["1:3"]
        self.assertEqual(t["text"], "Hello world")
        self.assertEqual(t["font"], {"family": "Inter", "weight": 700, "size": 20, "lineHeight": 28})
        self.assertEqual(t["color"], ["#1A1A1A@60%"])
        self.assertEqual(t["styles"], {"text": "Heading/H1"})
        self.assertEqual(t["sizing"], "w:fill h:hug")
        self.assertTrue(t["ellipsis"])
        self.assertEqual(t["maxLines"], 1)
        self.assertEqual(t["runs"], [{"text": "world", "weight": 400, "color": ["#FF0000"]}])
        self.assertNotIn("pos", t)  # parent uses auto layout

    def test_instance_component_props_and_variable(self):
        b = self.kids["1:5"]
        self.assertEqual(b["component"], "Button / Size=Large")
        self.assertEqual(b["props"], {"Label": "Buy: now", "Show icon": False})
        self.assertEqual(b["fill"], ["#0066FF (var Brand/Primary)"])
        self.assertEqual(b["radius"], "8 8 0 0")
        self.assertEqual(b["layout"]["padding"], "12 24 12 24")
        self.assertEqual(b["layout"]["cross"], "CENTER")

    def test_icon_collapses_children(self):
        icon = self.kids["1:5"]["children"][0]
        self.assertEqual(icon["icon"], "svg")
        self.assertEqual(icon["color"], "#FFFFFF")
        self.assertNotIn("children", icon)

    def test_absolute_child_gets_position(self):
        badge = self.kids["1:9"]
        self.assertTrue(badge["absolute"])
        self.assertEqual(badge["pos"], [300, -10])
        self.assertEqual(badge["fill"], [{"image": "abcdef1234", "scale": "FILL"}])

    def test_all_zero_corner_radii_are_omitted(self):
        node = {"id": "9:1", "type": "GROUP", "rectangleCornerRadii": [0, 0, 0, 0]}
        self.assertNotIn("radius", simplify(node, None, make_context({})))

    def test_unknown_variable_keeps_id(self):
        node, entry = load()
        spec = simplify(node, None, make_context(entry))
        button = [c for c in spec["children"] if c["id"] == "1:5"][0]
        self.assertEqual(button["fill"], ["#0066FF (var VariableID:1:1)"])


class CollectAssetsTest(unittest.TestCase):
    def test_icons_and_image_fills(self):
        node, _ = load()
        icons, images = collect_assets(node)
        self.assertEqual([n["id"] for n in icons], ["1:6"])
        self.assertEqual(images, {"abcdef1234": "Badge"})


if __name__ == "__main__":
    unittest.main()
