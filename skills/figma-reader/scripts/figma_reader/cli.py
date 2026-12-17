"""Command-line entry point: `figma-reader <command> <figma-url> [options]`."""
import argparse
import os
import sys
import urllib.error

from . import __version__, commands
from .client import ApiError, FigmaClient, parse_url


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("url", help="figma.com link (use 'Copy link to selection' for a node)")
    common.add_argument("--fresh", action="store_true", help="ignore the 30-minute cache")

    p = argparse.ArgumentParser(prog="figma-reader", description="Read Figma designs via the REST API.")
    p.add_argument("--version", action="version", version=f"figma-reader {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("meta", parents=[common], help="layer outline")
    s.add_argument("--depth", type=int)

    s = sub.add_parser("context", parents=[common], help="layout/style spec as YAML")
    s.add_argument("--depth", type=int)

    s = sub.add_parser("shot", parents=[common], help="render node(s) to an image")
    s.add_argument("--ids", help="comma-separated node ids; overrides the link's node")
    s.add_argument("--scale", type=float, default=2)
    s.add_argument("--format", choices=["png", "jpg", "svg", "pdf"], default="png")
    s.add_argument("--out", help="output directory")

    s = sub.add_parser("assets", parents=[common], help="export icons and image fills")
    s.add_argument("--format", choices=["svg", "png"], default="svg")
    s.add_argument("--scale", type=float)
    s.add_argument("--out", help="output directory (e.g. your project's assets folder)")

    sub.add_parser("vars", parents=[common], help="local variables (Enterprise plan only)")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    token = os.environ.get("FIGMA_TOKEN")
    if not token:
        sys.exit("Missing FIGMA_TOKEN (Figma → Settings → Security → Personal access tokens).")
    try:
        ref = parse_url(args.url)
        getattr(commands, f"cmd_{args.cmd}")(FigmaClient(token, fresh=args.fresh), ref, args)
    except (ApiError, ValueError) as e:
        sys.exit(str(e))
    except urllib.error.URLError as e:
        sys.exit(f"Network error: {e.reason}")


if __name__ == "__main__":
    main()
