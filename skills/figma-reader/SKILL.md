---
name: figma-reader
description: Read Figma designs (layout, spacing, colors, typography, components, screenshots, icons) through the Figma REST API and implement UI that matches them. Use when the user shares a figma.com link or asks to build, match or check UI against a Figma design, as a lightweight alternative to a Figma MCP server.
allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/figma.py" *)
---

# Figma reader

Run the bundled CLI (Python 3.9+, no dependencies):

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/figma.py" <command> "<figma-url>" [options]
```

It needs the `FIGMA_TOKEN` environment variable. If it is missing, ask the user to create a personal access token (Figma → Settings → Security → Personal access tokens, scope "File content: read") and export it in their shell profile. Never ask them to paste the token into the chat.

## Workflow for a figma.com link

1. `meta "<url>"` prints the layer outline. Use it to find the frames you need. A link without `node-id` shows pages and top-level frames.
2. `context "<url>"` prints a YAML spec of the node. Implement from these values; do not guess sizes, colors or spacing.
3. `shot "<url>"` renders a PNG and prints its path. Read the image to see the design, and compare it with the built UI.
4. `assets "<url>" --out <project assets dir>` exports icons as SVG (one per component) and the original images used as fills. Icons with default layer names are named after the nearest text label; rename files to the project's convention if needed.
5. `vars "<url>"` lists variables (design tokens) per mode. It works only on Figma Enterprise plans.

A node link comes from right-click → "Copy link to selection" in Figma. `shot --ids 1:2,3:4` renders other nodes of the same file.

## Reading `context`

- `layout.dir horizontal/vertical` → a row/column (flex) container. `gap` → spacing between children. `padding` → one value, or "top right bottom left".
- `main` / `cross` → main/cross axis alignment: MIN = start, MAX = end, CENTER, SPACE_BETWEEN, BASELINE.
- `sizing w:fill` → stretch to fill the parent. `hug` → size to content. `fixed` → use `size` (width x height).
- `pos [x, y]` appears only for children that are not placed by auto layout (or are `absolute`). Position them relative to the parent, e.g. in a stack.
- `#RRGGBB@60%` → that color at 60% opacity. `(var Name)` → the color is bound to a variable.
- `styles` and `vars` → design-token names. Map them to the project's existing theme constants instead of hard-coding values.
- `runs` → parts of a text with a different style from the base `font`.
- `icon: svg` → export it with `assets`; do not rebuild it from shapes. `color` is its tint.
- `component` and `props` → the design-system component and its properties. Reuse the project's matching widget or component.

## Notes

- Responses are cached for 30 minutes in `~/.cache/figma-reader`. Add `--fresh` after the design changes.
- Rendered images go to `~/.cache/figma-reader/out` unless `--out` is given.
- On HTTP 429 the CLI waits and retries up to 3 times. Ask for smaller nodes rather than whole pages to save requests.
