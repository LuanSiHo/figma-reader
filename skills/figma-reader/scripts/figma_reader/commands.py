"""The five CLI commands. Each takes (client, ref, args) and prints to stdout."""
import os
import re
import sys
import unicodedata

from .client import CACHE_DIR, fetch, save
from .output import outline, to_yaml
from .spec import ICON_MAX, hex_color, is_icon, make_context, rnd, simplify

OUT_DIR = os.path.join(CACHE_DIR, "out")
IMAGE_EXT = {"image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp"}
# Default layer names Figma generates ("Vector", "Group 33652", "Oval Copy 4", "01"): useless as file names.
GENERIC_NAME = re.compile(
    r"^(\d+|(vector|frame|group|fill|path|union|subtract|intersect|exclude|rectangle|ellipse|oval|star"
    r"|polygon|line|shape|layer|icon|combined shape|mask|image)([\s_-]*(\d+|copy))*)$",
    re.IGNORECASE,
)
NEAR_TEXT = 48  # max gap in px between an icon and the text it is named after
LABEL_LEVELS = 3  # how many ancestors up to look for that text


def slug(s):
    """ASCII file-name slug; accents are dropped so "Tìm kiếm" becomes "tim_kiem"."""
    s = unicodedata.normalize("NFKD", s.replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\W+", "_", s, flags=re.ASCII).strip("_").lower() or "node"


def require_node(ref):
    if not ref["node_id"]:
        sys.exit("Link a frame/layer (right-click → Copy link to selection), not the whole file.")


def cmd_meta(client, ref, args):
    depth = args.depth or (None if ref["node_id"] else 2)
    node, _ = client.node(ref, depth)
    print("\n".join(outline(node)))


def cmd_context(client, ref, args):
    require_node(ref)
    node, container = client.node(ref, args.depth)
    ctx = make_context(container, client.variables(ref["file_key"]))
    print(to_yaml(simplify(node, None, ctx)).lstrip("\n"))


def cmd_shot(client, ref, args):
    ids = args.ids.replace("-", ":").split(",") if args.ids else [ref["node_id"]]
    if not ids[0]:
        sys.exit("Need a node link or --ids.")
    out = args.out or OUT_DIR
    for nid, link in client.render(ref["file_key"], ids, args.format, args.scale).items():
        if not link:
            print(f"No image for {nid} (too large? try --scale 1)", file=sys.stderr)
            continue
        dest = os.path.join(out, f"{slug(ref['file_key'])}_{slug(nid)}.{args.format}")
        save(dest, fetch(link)[0])
        print(dest)


def gap(a, b):
    """Distance in px between the edges of two bounding boxes (0 when they overlap)."""
    dx = max(0, a["x"] - (b["x"] + b["width"]), b["x"] - (a["x"] + a["width"]))
    dy = max(0, a["y"] - (b["y"] + b["height"]), b["y"] - (a["y"] + a["height"]))
    return (dx * dx + dy * dy) ** 0.5


def texts_in(n, skip):
    if n is skip or n.get("visible") is False:
        return []
    if n["type"] == "TEXT":
        return [n] if n.get("characters", "").strip() and n.get("absoluteBoundingBox") else []
    return [t for c in n.get("children") or [] for t in texts_in(c, skip)]


def icon_label(icon, ancestors):
    """File name for an icon: its layer name, else the nearest text label, else the generic layer name."""
    name = icon.get("name", "icon")
    if not GENERIC_NAME.match(name.strip()):
        return name
    box = icon.get("absoluteBoundingBox")
    if box and max(box["width"], box["height"]) <= ICON_MAX:  # large vectors are decoration, not labelled icons
        for parent in list(reversed(ancestors))[:LABEL_LEVELS]:
            near = [(gap(box, t["absoluteBoundingBox"]), t) for t in texts_in(parent, icon)]
            near = [(d, t) for d, t in near if d <= NEAR_TEXT]
            if near:
                text = min(near, key=lambda x: x[0])[1]["characters"]
                return " ".join(text.split()[:4])
    return name


def collect_assets(node):
    """Icons as (node, label), one per component, and image-fill refs (ref → first node name) under node."""
    icons, images, seen = [], {}, set()

    def walk(n, ancestors):
        if n.get("visible") is False:
            return
        for p in n.get("fills") or []:
            if p.get("type") == "IMAGE" and p.get("imageRef") and p.get("visible") is not False:
                images.setdefault(p["imageRef"], n.get("name", "image"))
        if is_icon(n):
            key = n.get("componentId") or n["id"]
            if key not in seen:
                seen.add(key)
                icons.append((n, icon_label(n, ancestors)))
            return
        for c in n.get("children") or []:
            walk(c, ancestors + [n])

    walk(node, [])
    return icons, images


def cmd_assets(client, ref, args):
    require_node(ref)
    node, _ = client.node(ref)
    icons, images = collect_assets(node)
    scale = args.scale or (1 if args.format == "svg" else 3)
    out = args.out or os.path.join(OUT_DIR, "assets")
    used = set()

    def unique(name, suffix):
        name = slug(name)
        if name in used:
            name = f"{name}_{slug(suffix)}"
        used.add(name)
        return name

    for i in range(0, len(icons), 50):
        batch = icons[i:i + 50]
        links = client.render(ref["file_key"], [n["id"] for n, _ in batch], args.format, scale)
        for n, label in batch:
            if not links.get(n["id"]):
                print(f"skip {n['id']} (no render)", file=sys.stderr)
                continue
            dest = os.path.join(out, f"{unique(label, n['id'])}.{args.format}")
            save(dest, fetch(links[n["id"]])[0])
            print(dest)
    if images:
        fills = client.image_fills(ref["file_key"])
        for image_ref, node_name in images.items():
            if not fills.get(image_ref):
                continue
            body, ctype = fetch(fills[image_ref])
            ext = IMAGE_EXT.get(ctype.split(";")[0], "png")
            dest = os.path.join(out, "images", f"{unique(node_name, image_ref[:8])}.{ext}")
            save(dest, body)
            print(dest)
    if not icons and not images:
        print("No icons or image fills found.")


def format_value(val, variables):
    if isinstance(val, dict) and val.get("type") == "VARIABLE_ALIAS":
        return "→ " + variables.get(val["id"], {}).get("name", val["id"])
    if isinstance(val, dict) and "r" in val:
        return hex_color(val)
    return str(rnd(val)) if isinstance(val, float) else str(val)


def cmd_vars(client, ref, args):
    meta = client.variables(ref["file_key"])
    if not meta:
        sys.exit("Variables API unavailable for this token/file (needs Enterprise plan + file_variables:read scope).\n"
                 "Style and variable names still appear per node in `context`.")
    variables = meta.get("variables", {})
    for col in meta.get("variableCollections", {}).values():
        if col.get("remote"):
            continue
        print(f"{col['name']}  (modes: {', '.join(m['name'] for m in col['modes'])})")
        for vid in col.get("variableIds", []):
            var = variables.get(vid)
            if var:
                values = " | ".join(format_value(var["valuesByMode"].get(m["modeId"]), variables) for m in col["modes"])
                print(f"  {var['name']} [{var['resolvedType']}] = {values}")
