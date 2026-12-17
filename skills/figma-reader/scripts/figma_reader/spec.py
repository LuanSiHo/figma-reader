"""Turn a raw Figma node tree into a compact spec a coding agent can implement from."""

ICON_MAX = 64
ICON_TYPES = {"VECTOR", "BOOLEAN_OPERATION", "STAR", "REGULAR_POLYGON"}
VECTOR_LIKE = ICON_TYPES | {"LINE", "ELLIPSE", "RECTANGLE"}
CONTAINERS = {"FRAME", "GROUP", "COMPONENT", "INSTANCE"}


def rnd(v):
    r = round(v, 2)
    return int(r) if r == int(r) else r


def clean(d):
    return {k: v for k, v in d.items() if v is not None and v is not False and v != [] and v != {} and v != ""}


def make_context(container, variables=None):
    return {
        "components": container.get("components") or {},
        "component_sets": container.get("componentSets") or {},
        "styles": container.get("styles") or {},
        "vars": (variables or {}).get("variables") or {},
    }


def hex_color(c, opacity=1):
    h = "".join(f"{round(c[k] * 255):02X}" for k in "rgb")
    a = c.get("a", 1) * opacity
    return f"#{h}" if a >= 0.999 else f"#{h}@{round(a * 100)}%"


def var_name(vid, ctx):
    v = ctx["vars"].get(vid)
    return v["name"] if v else vid


def paint(p, ctx):
    if p.get("visible") is False:
        return None
    op, t = p.get("opacity", 1), p["type"]
    if t == "SOLID":
        color = hex_color(p["color"], op)
        bound = (p.get("boundVariables") or {}).get("color")
        return f"{color} (var {var_name(bound['id'], ctx)})" if bound else color
    if t.startswith("GRADIENT_"):
        return {
            "gradient": t[9:].lower(),
            "stops": [f"{hex_color(s['color'], op)} {rnd(s['position'] * 100)}%" for s in p.get("gradientStops", [])],
            "handles": [[rnd(h["x"]), rnd(h["y"])] for h in p.get("gradientHandlePositions", [])[:2]],
        }
    if t == "IMAGE":
        return {"image": p.get("imageRef"), "scale": p.get("scaleMode")}
    return {"type": t}


def paints(arr, ctx):
    out = [x for x in (paint(p, ctx) for p in arr or []) if x]
    return out or None


def effect(e):
    if e.get("visible") is False:
        return None
    t = e["type"]
    if t in ("DROP_SHADOW", "INNER_SHADOW"):
        o = e.get("offset", {})
        kind = "shadow" if t == "DROP_SHADOW" else "inner-shadow"
        return (f"{kind} {hex_color(e['color'])} x={rnd(o.get('x', 0))} y={rnd(o.get('y', 0))} "
                f"blur={rnd(e.get('radius', 0))} spread={rnd(e.get('spread', 0))}")
    return f"{t.lower()} {rnd(e.get('radius', 0))}"


def text_style(s):
    def unless(key, default):
        return s.get(key) if s.get(key) not in (None, default) else None

    if s.get("lineHeightUnit") == "INTRINSIC_%":
        line = "auto"
    else:
        line = rnd(s["lineHeightPx"]) if s.get("lineHeightPx") else None
    return clean({
        "family": s.get("fontFamily"),
        "weight": s.get("fontWeight"),
        "size": s.get("fontSize"),
        "italic": s.get("italic"),
        "lineHeight": line,
        "letterSpacing": rnd(s["letterSpacing"]) if s.get("letterSpacing") else None,
        "align": unless("textAlignHorizontal", "LEFT"),
        "case": unless("textCase", "ORIGINAL"),
        "decoration": unless("textDecoration", "NONE"),
    })


def text_runs(n, ctx):
    """Spans of a text node whose style differs from the base style."""
    ov, table, chars = n.get("characterStyleOverrides") or [], n.get("styleOverrideTable") or {}, n.get("characters", "")
    if not ov or not table:
        return None

    def style_at(i):
        return ov[i] if i < len(ov) else 0

    runs, start = [], 0
    for i in range(1, len(chars) + 1):
        if i == len(chars) or style_at(i) != style_at(start):
            st = table.get(str(style_at(start)))
            if style_at(start) and st:
                runs.append(clean({"text": chars[start:i], **text_style(st), "color": paints(st.get("fills"), ctx)}))
            start = i
    return runs or None


def leaves(n):
    kids = n.get("children")
    if not kids:
        return [n]
    return [leaf for c in kids if c.get("visible") is not False for leaf in leaves(c)]


def is_icon(n):
    """A vector, or a small container whose visible leaves are all vector shapes."""
    t = n["type"]
    if t in ICON_TYPES:
        return True
    if t not in CONTAINERS or not n.get("children"):
        return False
    bb = n.get("absoluteBoundingBox") or {}
    if max(bb.get("width", 0), bb.get("height", 0)) > ICON_MAX:
        return False
    ls = leaves(n)
    return all(l["type"] in VECTOR_LIKE for l in ls) and any(l["type"] in ("VECTOR", "BOOLEAN_OPERATION") for l in ls)


def icon_color(n, ctx):
    for leaf in leaves(n):
        for p in (leaf.get("fills") or []) + (leaf.get("strokes") or []):
            if p.get("type") == "SOLID" and p.get("visible") is not False:
                return paint(p, ctx)
    return None


def padding(n):
    p = [n.get(k, 0) for k in ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft")]
    if not any(p):
        return None
    return rnd(p[0]) if len(set(p)) == 1 else " ".join(str(rnd(v)) for v in p)


def bound_vars(bv, ctx):
    out = {}
    for k, val in (bv or {}).items():
        if k in ("fills", "strokes"):  # already shown on the paint itself
            continue
        items = val if isinstance(val, list) else [val]
        names = [var_name(x["id"], ctx) for x in items if isinstance(x, dict) and "id" in x]
        if names:
            out[k] = names[0] if len(names) == 1 else names
    return out or None


def component_name(n, ctx):
    comp = ctx["components"].get(n.get("componentId"), {})
    name = comp.get("name") or n.get("componentId")
    comp_set = ctx["component_sets"].get(comp.get("componentSetId"))
    return f"{comp_set['name']} / {name}" if comp_set else name


def simplify(n, parent, ctx):
    if n.get("visible") is False:
        return None
    t = n["type"]
    o = {"type": t, "name": n.get("name"), "id": n["id"]}
    bb, pbb = n.get("absoluteBoundingBox"), (parent or {}).get("absoluteBoundingBox")
    if bb:
        o["size"] = f"{rnd(bb['width'])}x{rnd(bb['height'])}"
    parent_auto = (parent or {}).get("layoutMode") not in (None, "NONE")
    absolute = n.get("layoutPositioning") == "ABSOLUTE"
    if bb and pbb and (not parent_auto or absolute):
        o["pos"] = [rnd(bb["x"] - pbb["x"]), rnd(bb["y"] - pbb["y"])]
    o["absolute"] = absolute
    if n.get("layoutSizingHorizontal"):
        o["sizing"] = f"w:{n['layoutSizingHorizontal'].lower()} h:{n.get('layoutSizingVertical', 'FIXED').lower()}"
    for k in ("minWidth", "maxWidth", "minHeight", "maxHeight"):
        o[k] = n.get(k)
    if n.get("layoutMode") not in (None, "NONE"):
        wrap = n.get("layoutWrap") == "WRAP"
        o["layout"] = clean({
            "dir": n["layoutMode"].lower(),
            "gap": n.get("itemSpacing") or None,
            "padding": padding(n),
            "main": n.get("primaryAxisAlignItems", "MIN"),
            "cross": n.get("counterAxisAlignItems", "MIN"),
            "wrap": wrap,
            "rowGap": n.get("counterAxisSpacing") if wrap else None,
        })
    if t != "TEXT":
        o["fill"] = paints(n.get("fills"), ctx)
    strokes, isw = paints(n.get("strokes"), ctx), n.get("individualStrokeWeights")
    if strokes and (n.get("strokeWeight") or isw):
        weight = "{top} {right} {bottom} {left}".format(**isw) if isw else n["strokeWeight"]
        o["stroke"] = clean({"paint": strokes, "weight": weight, "align": n.get("strokeAlign"),
                             "dashes": n.get("strokeDashes")})
    radii = n.get("rectangleCornerRadii")
    if radii and any(radii):
        o["radius"] = " ".join(str(rnd(r)) for r in radii)
    elif n.get("cornerRadius"):
        o["radius"] = rnd(n["cornerRadius"])
    if n.get("opacity", 1) < 1:
        o["opacity"] = rnd(n["opacity"])
    o["effects"] = [x for x in (effect(e) for e in n.get("effects") or []) if x] or None
    o["clip"] = n.get("clipsContent")
    o["mask"] = n.get("isMask")
    if n.get("blendMode") not in (None, "PASS_THROUGH", "NORMAL"):
        o["blend"] = n["blendMode"]
    if n.get("styles"):
        o["styles"] = {k: ctx["styles"].get(sid, {}).get("name", sid) for k, sid in n["styles"].items()}
    o["vars"] = bound_vars(n.get("boundVariables"), ctx)
    if t == "INSTANCE":
        o["component"] = component_name(n, ctx)
        props = n.get("componentProperties") or {}
        o["props"] = {k.split("#")[0]: v.get("value") for k, v in props.items()} or None
    if t == "TEXT":
        st = n.get("style") or {}
        o["text"] = n.get("characters", "")
        o["font"] = text_style(st)
        o["color"] = paints(n.get("fills"), ctx)
        o["runs"] = text_runs(n, ctx)
        o["autoResize"] = st.get("textAutoResize", n.get("textAutoResize"))
        o["maxLines"] = st.get("maxLines", n.get("maxLines"))
        o["ellipsis"] = st.get("textTruncation", n.get("textTruncation")) == "ENDING"
    if is_icon(n):
        o["icon"] = "svg"
        o["color"] = icon_color(n, ctx)
        return clean(o)
    o["children"] = [s for s in (simplify(c, n, ctx) for c in n.get("children") or []) if s] or None
    return clean(o)
