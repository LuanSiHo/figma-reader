import unittest

from figma_reader.output import outline, scalar, to_yaml


class ScalarTest(unittest.TestCase):
    def test_plain_strings_stay_bare(self):
        self.assertEqual(scalar("FRAME"), "FRAME")
        self.assertEqual(scalar("w:fill h:hug"), "w:fill h:hug")
        self.assertEqual(scalar("Tiêu đề"), "Tiêu đề")  # unicode letters are valid plain YAML

    def test_risky_strings_are_quoted(self):
        self.assertEqual(scalar("Buy: now"), '"Buy: now"')
        self.assertEqual(scalar("#FFFFFF"), '"#FFFFFF"')
        self.assertEqual(scalar("true"), '"true"')
        self.assertEqual(scalar("a, b"), '"a, b"')
        self.assertEqual(scalar("line1\nline2"), '"line1\\nline2"')

    def test_numbers_and_bools(self):
        self.assertEqual(scalar(12.0), "12")
        self.assertEqual(scalar(1.256), "1.26")
        self.assertEqual(scalar(False), "false")


class YamlTest(unittest.TestCase):
    def test_nested_structure(self):
        data = {"type": "FRAME", "pos": [0, 10], "children": [{"type": "TEXT", "text": "Hi"}, {"type": "RECTANGLE"}]}
        expected = (
            "type: FRAME\n"
            "pos: [0, 10]\n"
            "children:\n"
            "  - type: TEXT\n"
            "    text: Hi\n"
            "  - type: RECTANGLE"
        )
        self.assertEqual(to_yaml(data).lstrip("\n"), expected)


class OutlineTest(unittest.TestCase):
    def test_indents_and_marks_hidden(self):
        tree = {"type": "FRAME", "name": "A", "id": "1:1", "absoluteBoundingBox": {"width": 10, "height": 20},
                "children": [{"type": "TEXT", "name": "B", "id": "1:2", "visible": False}]}
        self.assertEqual(outline(tree), ['FRAME "A" [1:1] 10x20', '  TEXT "B" [1:2] (hidden)'])


if __name__ == "__main__":
    unittest.main()
