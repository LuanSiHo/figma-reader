"""Text renderers: a minimal YAML emitter and the layer outline."""
import json
import re

from .spec import rnd

PLAIN = re.compile(r"^[A-Za-z_][\w .:()/@%=+-]*$")
RESERVED = {"true", "false", "null", "yes", "no", "on", "off", "~"}


def scalar(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return str(rnd(v))
    if isinstance(v, int):
        return str(v)
    if v is None:
        return "null"
    s = str(v)
    plain = (PLAIN.match(s) and s == s.strip() and ": " not in s and not s.endswith(":")
             and s.lower() not in RESERVED)
    return s if plain else json.dumps(s, ensure_ascii=False)


def to_yaml(v, ind=""):
    if isinstance(v, dict):
        parts = []
        for k, x in v.items():
            s = to_yaml(x, ind + "  ")
            parts.append(f"\n{ind}{scalar(k)}:{s if s.startswith(chr(10)) else ' ' + s}")
        return "".join(parts)
    if isinstance(v, list):
        if all(not isinstance(x, (dict, list)) for x in v):
            return "[" + ", ".join(scalar(x) for x in v) + "]"
        return "".join(f"\n{ind}- " + to_yaml(x, ind + "  ").lstrip("\n").lstrip() for x in v)
    return scalar(v)


def outline(n, depth=0, out=None):
    out = [] if out is None else out
    bb = n.get("absoluteBoundingBox")
    size = f" {rnd(bb['width'])}x{rnd(bb['height'])}" if bb else ""
    hidden = " (hidden)" if n.get("visible") is False else ""
    out.append(f"{'  ' * depth}{n['type']} {json.dumps(n.get('name', ''), ensure_ascii=False)} [{n['id']}]{size}{hidden}")
    for c in n.get("children") or []:
        outline(c, depth + 1, out)
    return out
