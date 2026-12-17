# figma-reader

A Claude Code skill (and standalone CLI) that reads Figma designs through the Figma REST API, so an AI agent can build UI that matches the design: layout, spacing, colors, typography, components, screenshots and icons.

It is a lightweight, read-only alternative to a Figma MCP server: one Python file tree, no dependencies, output tuned to be compact for LLMs.

> Unofficial. Not affiliated with or endorsed by Figma.

## Install

### As a Claude Code plugin (recommended)

In Claude Code:

```
/plugin marketplace add LuanSiHo/figma-reader
/plugin install figma-reader@figma-reader
```

### As a plain skill (Claude Code, or any agent that reads `~/.claude/skills`)

```bash
git clone https://github.com/LuanSiHo/figma-reader.git
cp -R figma-reader/skills/figma-reader ~/.claude/skills/
```

### As a CLI only

```bash
pip install git+https://github.com/LuanSiHo/figma-reader.git
figma-reader --help
```

Requires Python 3.9+.

## Set up a Figma token

1. Figma → Settings → Security → Personal access tokens → Generate new token.
2. Give it read access to file content (and to variables if you are on an Enterprise plan).
3. Add it to your shell profile (e.g. `~/.zshrc`), then open a new terminal:

```bash
export FIGMA_TOKEN="your-token"
```

Keep the token out of your repositories and chats.

## Usage

With the skill installed, paste a Figma link into Claude Code and ask it to implement the screen. Claude runs the commands below on its own.

In Figma, right-click a frame → **Copy link to selection** to get a link with a `node-id`.

| Command | What it prints |
|---|---|
| `meta <url>` | Layer outline: type, name, id, size. Without `node-id`: pages and top-level frames. |
| `context <url>` | YAML spec: auto layout, padding, gap, sizing, fills, strokes, radius, effects, text and text runs, component names and props, style and variable names. |
| `shot <url>` | Renders the node to PNG (`--scale`, `--format`, `--ids`, `--out`) and prints the file path. |
| `assets <url>` | Exports icons (SVG, one per component) and original image fills (`--format`, `--scale`, `--out`). Icons keep their layer name; when it is a default one like "Vector" or "Group 12", they are named after the nearest text label (e.g. `pizza.svg`). |
| `vars <url>` | Local variables per mode (Figma Enterprise only). |

All commands accept `--fresh` to skip the 30-minute cache in `~/.cache/figma-reader`.

Run it directly:

```bash
python3 skills/figma-reader/scripts/figma.py context "https://www.figma.com/design/FILE/Name?node-id=1-2"
```

Example `context` output:

```yaml
type: FRAME
name: Card
size: "343x180"
layout:
  dir: vertical
  gap: 12
  padding: 16
  main: SPACE_BETWEEN
  cross: MIN
fill: ["#FFFFFF"]
radius: 12
effects: ["shadow #000000@25% x=0 y=4 blur=8 spread=0"]
children:
  - type: TEXT
    name: Title
    sizing: w:fill h:hug
    styles:
      text: Heading/H1
    text: Hello world
    font:
      family: Inter
      weight: 700
      size: 20
      lineHeight: 28
    color: ["#1A1A1A@60%"]
  - type: INSTANCE
    name: Button
    component: Button / Size=Large
    props:
      Label: Buy now
    fill: ["#0066FF (var Brand/Primary)"]
```

## Limits

- Read-only. The Figma REST API cannot create or edit layers.
- `vars` needs a Figma Enterprise plan. On other plans, style and variable names still appear on each node when Figma returns them; variables from external libraries may show as ids.
- Icon detection is a heuristic (vectors, or containers of 64 px or less made only of vector shapes). Use `shot --ids` to export a specific node.
- The REST API is rate limited per token and seat type. The CLI caches responses and retries on HTTP 429.

## Development

```bash
python3 -m unittest
```

Tests use fixture JSON and never call the network.

## License

MIT
