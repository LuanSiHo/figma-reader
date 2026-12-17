import json
import tempfile
import unittest

from figma_reader.client import ApiError, FigmaClient, parse_url


class ParseUrlTest(unittest.TestCase):
    def test_design_link_with_node(self):
        ref = parse_url("https://www.figma.com/design/AbC123/My-App?node-id=12-345&t=x")
        self.assertEqual(ref, {"file_key": "AbC123", "node_id": "12:345"})

    def test_legacy_file_link_without_node(self):
        self.assertEqual(parse_url("https://www.figma.com/file/KEY/Name"), {"file_key": "KEY", "node_id": None})

    def test_branch_link_uses_branch_key(self):
        ref = parse_url("https://www.figma.com/design/MAIN/branch/BRANCH/Name?node-id=1-2")
        self.assertEqual(ref, {"file_key": "BRANCH", "node_id": "1:2"})

    def test_rejects_other_urls(self):
        with self.assertRaises(ValueError):
            parse_url("https://example.com/foo")


class FakeFetcher:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def __call__(self, url, headers=None):
        self.calls.append((url, headers))
        return json.dumps(self.payload).encode(), "application/json"


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def client(self, payload, fresh=False):
        fetcher = FakeFetcher(payload)
        return FigmaClient("tok", cache_dir=self.tmp.name, fresh=fresh, fetcher=fetcher), fetcher

    def test_sends_token_and_caches(self):
        c, fetcher = self.client({"ok": 1})
        self.assertEqual(c.get("/files/K"), {"ok": 1})
        self.assertEqual(c.get("/files/K"), {"ok": 1})
        self.assertEqual(len(fetcher.calls), 1)
        self.assertEqual(fetcher.calls[0], ("https://api.figma.com/v1/files/K", {"X-Figma-Token": "tok"}))

    def test_fresh_bypasses_cache(self):
        c, _ = self.client({"ok": 1})
        c.get("/files/K")
        c2, fetcher2 = self.client({"ok": 2}, fresh=True)
        self.assertEqual(c2.get("/files/K"), {"ok": 2})
        self.assertEqual(len(fetcher2.calls), 1)

    def test_uncached_calls_always_fetch(self):
        c, fetcher = self.client({"images": {}})
        c.get("/images/K", cache=False)
        c.get("/images/K", cache=False)
        self.assertEqual(len(fetcher.calls), 2)

    def test_node_builds_query_and_returns_entry(self):
        c, fetcher = self.client({"nodes": {"1:2": {"document": {"id": "1:2"}, "styles": {}}}})
        node, entry = c.node({"file_key": "K", "node_id": "1:2"}, depth=3)
        self.assertEqual(node, {"id": "1:2"})
        self.assertIn("styles", entry)
        self.assertEqual(fetcher.calls[0][0], "https://api.figma.com/v1/files/K/nodes?depth=3&ids=1%3A2")

    def test_missing_node_raises(self):
        c, _ = self.client({"nodes": {"1:2": None}})
        with self.assertRaises(ApiError):
            c.node({"file_key": "K", "node_id": "1:2"})


if __name__ == "__main__":
    unittest.main()
