"""Figma REST client: URL parsing, HTTP, on-disk cache, rate-limit handling."""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.figma.com/v1"
CACHE_DIR = os.path.expanduser(os.environ.get("FIGMA_CACHE_DIR", "~/.cache/figma-reader"))
CACHE_TTL = 30 * 60
MAX_RETRY_WAIT = 120


class ApiError(Exception):
    def __init__(self, status, body):
        super().__init__(f"Figma API {status}: {body[:300]}")
        self.status = status


def parse_url(raw):
    """Return {"file_key", "node_id"} from a figma.com link. node_id uses API form "1:2"."""
    u = urllib.parse.urlparse(raw)
    m = re.search(r"/(?:file|design|proto|board)/([^/]+)(?:/branch/([^/]+))?", u.path)
    if not m:
        raise ValueError(f"Not a Figma file URL: {raw}")
    node = urllib.parse.parse_qs(u.query).get("node-id", [None])[0]
    return {"file_key": m.group(2) or m.group(1), "node_id": node.replace("-", ":") if node else None}


def fetch(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=60) as res:
        return res.read(), res.headers.get("Content-Type", "")


def save(dest, body):
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    with open(dest, "wb") as f:
        f.write(body)


class FigmaClient:
    def __init__(self, token, cache_dir=CACHE_DIR, fresh=False, fetcher=fetch):
        self.token = token
        self.cache_dir = cache_dir
        self.fresh = fresh
        self.fetcher = fetcher

    def _cache_path(self, endpoint):
        return os.path.join(self.cache_dir, hashlib.sha1(endpoint.encode()).hexdigest() + ".json")

    def get(self, endpoint, cache=True):
        path = self._cache_path(endpoint)
        if cache and not self.fresh and os.path.exists(path) and time.time() - os.path.getmtime(path) < CACHE_TTL:
            with open(path) as f:
                return json.load(f)
        for attempt in range(1, 4):
            try:
                body, _ = self.fetcher(API + endpoint, {"X-Figma-Token": self.token})
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    try:
                        wait = int(e.headers.get("Retry-After") or 30)
                    except ValueError:
                        wait = 30
                    if wait > MAX_RETRY_WAIT:
                        raise ApiError(429, f"rate limited, retry after {wait}s") from None
                    print(f"Rate limited, waiting {wait}s ({attempt}/3)…", file=sys.stderr)
                    time.sleep(wait)
                    continue
                raise ApiError(e.code, e.read().decode(errors="replace")) from None
            data = json.loads(body)
            if cache:
                os.makedirs(self.cache_dir, exist_ok=True)
                with open(path, "w") as f:
                    json.dump(data, f)
            return data
        raise ApiError(429, "still rate limited after 3 attempts")

    def node(self, ref, depth=None):
        """Return (node, container). container holds components, componentSets and styles."""
        q = {"depth": depth} if depth else {}
        if not ref["node_id"]:
            f = self.get(f"/files/{ref['file_key']}?{urllib.parse.urlencode(q)}")
            return f["document"], f
        q["ids"] = ref["node_id"]
        r = self.get(f"/files/{ref['file_key']}/nodes?{urllib.parse.urlencode(q)}")
        entry = (r.get("nodes") or {}).get(ref["node_id"])
        if not entry:
            raise ApiError(404, f"node {ref['node_id']} not found")
        return entry["document"], entry

    def variables(self, file_key):
        """Local variables meta, or None when the plan/token has no access (cached as a marker)."""
        marker = os.path.join(self.cache_dir, f"novars_{file_key}")
        if os.path.exists(marker) and not self.fresh:
            return None
        try:
            return self.get(f"/files/{file_key}/variables/local")["meta"]
        except ApiError as e:
            if e.status in (403, 404):
                os.makedirs(self.cache_dir, exist_ok=True)
                open(marker, "w").close()
                return None
            raise

    def render(self, file_key, ids, fmt, scale):
        q = urllib.parse.urlencode({"ids": ",".join(ids), "format": fmt, "scale": scale})
        r = self.get(f"/images/{file_key}?{q}", cache=False)
        if r.get("err"):
            raise ApiError(400, f"render failed: {r['err']}")
        return r.get("images") or {}

    def image_fills(self, file_key):
        return self.get(f"/files/{file_key}/images", cache=False).get("meta", {}).get("images", {})
