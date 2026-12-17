import json
import os
import unittest

from figma_reader.commands import collect_assets, slug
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


def box(x, y, w, h):
    return {"x": x, "y": y, "width": w, "height": h}


def vector(id_, name, bb):
    return {"id": id_, "name": name, "type": "VECTOR", "absoluteBoundingBox": bb}


def text(id_, chars, bb):
    return {"id": id_, "name": "label", "type": "TEXT", "characters": chars, "absoluteBoundingBox": bb}


def group(id_, children, bb):
    return {"id": id_, "name": "Group 1", "type": "GROUP", "absoluteBoundingBox": bb, "children": children}


class CollectAssetsTest(unittest.TestCase):
    def labels(self, root):
        return [label for _, label in collect_assets(root)[0]]

    def test_icons_and_image_fills(self):
        node, _ = load()
        icons, images = collect_assets(node)
        self.assertEqual([(n["id"], label) for n, label in icons], [("1:6", "ic_arrow")])
        self.assertEqual(images, {"abcdef1234": "Badge"})

    def test_generic_icon_takes_nearest_text(self):
        root = group("1", [
            vector("2", "Vector", box(0, 0, 24, 24)),
            text("3", "Pizza", box(0, 30, 40, 20)),
            text("4", "Far away", box(0, 200, 40, 20)),
        ], box(0, 0, 100, 220))
        self.assertEqual(self.labels(root), ["Pizza"])

    def test_meaningful_layer_name_wins(self):
        root = group("1", [vector("2", "ic_search", box(0, 0, 24, 24)), text("3", "Search", box(30, 0, 60, 24))],
                     box(0, 0, 100, 24))
        self.assertEqual(self.labels(root), ["ic_search"])

    def test_text_too_far_keeps_layer_name(self):
        root = group("1", [vector("2", "Fill 1", box(0, 0, 24, 24)), text("3", "Title", box(0, 100, 60, 20))],
                     box(0, 0, 100, 120))
        self.assertEqual(self.labels(root), ["Fill 1"])

    def test_large_decorative_vector_is_not_named_after_text(self):
        root = group("1", [vector("2", "Vector", box(0, 0, 328, 165)), text("3", "Burger", box(18, 38, 98, 34))],
                     box(0, 0, 328, 165))
        self.assertEqual(self.labels(root), ["Vector"])

    def test_closer_ancestor_text_is_preferred(self):
        inner = group("2", [vector("3", "Vector", box(0, 0, 24, 24)), text("4", "Home", box(0, 26, 30, 10))],
                      box(0, 0, 30, 36))
        root = group("1", [inner, text("5", "Settings", box(0, -20, 60, 18))], box(0, -20, 100, 60))
        self.assertEqual(self.labels(root), ["Home"])

    def test_long_text_is_cut_to_four_words(self):
        root = group("1", [vector("2", "Vector", box(0, 0, 24, 24)),
                           text("3", "Search your favourite food here", box(30, 0, 200, 24))], box(0, 0, 230, 24))
        self.assertEqual(self.labels(root), ["Search your favourite food"])


class SlugTest(unittest.TestCase):
    def test_vietnamese_accents_are_dropped(self):
        self.assertEqual(slug("Tìm kiếm Đồ ăn"), "tim_kiem_do_an")

    def test_symbols_become_underscores(self):
        self.assertEqual(slug("10% \nOFF"), "10_off")
        self.assertEqual(slug("ep:cold-drink"), "ep_cold_drink")


if __name__ == "__main__":
    unittest.main()
