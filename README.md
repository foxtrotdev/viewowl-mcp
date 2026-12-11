# ViewOwl MCP

[![CI](https://github.com/foxtrotdev/viewowl-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/foxtrotdev/viewowl-mcp/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/foxtrotdev/viewowl-mcp)](https://github.com/foxtrotdev/viewowl-mcp/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](https://www.python.org/downloads/)
[![MIT license](https://img.shields.io/badge/license-MIT-FCA311)](LICENSE)

Local [MCP](https://modelcontextprotocol.io) server that lets an AI agent read
an Android screen the same way [ViewOwl](https://github.com/foxtrotdev/viewowl)
does: app summary, view hierarchy, element properties, and a PNG screenshot.

It reads a capture ZIP produced by the app (`report.json` and an optional `screenshot.png`)
or pulls the current screen from the phone over ADB.

## Requirements

- Python 3.11 or later and [uv](https://docs.astral.sh/uv/).
- `adb` available on `PATH`.
- A phone with Android 11+ and the **ViewOwl DEBUG** accessibility service
  enabled, when you want live captures.

## Run

```sh
uv sync --locked
uv run --locked python viewowl_mcp.py
```

The server speaks MCP over stdio. Register it in your MCP client:

```json
{
  "mcpServers": {
    "viewowl": {
      "command": "uv",
      "args": ["run", "--locked", "python", "viewowl_mcp.py"],
      "cwd": "/path/to/viewowl-mcp"
    }
  }
}
```

For Codex, the same entry goes into `.codex/config.toml` of the trusted
project:

```toml
[mcp_servers.viewowl]
command = "uv"
args = ["run", "--locked", "python", "viewowl_mcp.py"]
cwd = "/path/to/viewowl-mcp"
```

## Tools

| Tool | What it does |
| --- | --- |
| `capture_live_screen` | Pulls the current screen from the phone over ADB and makes it the active capture. Pass `device` (serial or model) when more than one device is attached. |
| `screen_summary` | App package, label, activity, screen size, element count, screenshot availability, limitations. |
| `search_elements` | Finds elements by text, class, view ID, hint, or accessibility description. |
| `get_element` | Properties, bounds, and ancestors of one element. |
| `get_screenshot` | The PNG of the active capture as an MCP image block. |

Each search result carries a capture timestamp. Pass it as `expected_capture`
to `get_element` or `get_screenshot` to fail fast when the screen changed
between calls.

## Live capture over ADB

```text
Tool: capture_live_screen
Tool: screen_summary
Tool: search_elements  query="Bluetooth"
Tool: get_element      uid=12
```

Call `capture_live_screen` again after changing screens on the phone. The
server keeps `captures/latest.zip` as a fallback until the first live capture
in the session.

## Reading an exported capture

In ViewOwl choose **More → Share capture (ZIP)** and copy the file to
`captures/latest.zip`, or point the server at any archive:

```sh
uv run --locked python viewowl_mcp.py --capture /path/to/capture.zip
```

On Android 8–10 the ZIP contains the report without a PNG. When `screen_summary`
reports `has_screenshot: false`, use `search_elements` and `get_element` to inspect the view tree.

The `captures/` directory is ignored by Git.

## Build and download

Run `./scripts/build-package.sh` to test the server and build its wheel and
source archive in `dist/`. For a development build, download `viewowl-mcp-dist`
from a completed [CI run](https://github.com/foxtrotdev/viewowl-mcp/actions/workflows/ci.yml).
Versioned packages are published on [Releases](https://github.com/foxtrotdev/viewowl-mcp/releases).
The companion Android app provides both live captures and ZIP exports. [Get ViewOwl](https://github.com/foxtrotdev/ViewOwl)

## Verification

```sh
uv run --locked python -m unittest discover
uv run --locked python verify_capture.py captures/latest.zip \
  --package com.android.settings --query brightness
```

The unit tests cover the ZIP reader, search, element details, screenshot
handling, and the MCP handshake. The second command exercises the real stdio
server against a capture and compares the returned PNG with the one in the ZIP.

## Limitations

- `FLAG_SECURE` windows capture as black, both live and in the exported PNG.
- The server is read-only: it never taps, scrolls, or changes the inspected app.
- Live capture needs the ADB connection and an unlocked screen.

## Contributing

- Issues: [Issues](../../issues) — bug and feature templates.
- Code changes: [CONTRIBUTING](CONTRIBUTING.md).
- Security problems: report privately via [SECURITY](SECURITY.md).
- Android app: [github.com/foxtrotdev/viewowl](https://github.com/foxtrotdev/viewowl).

## License

[MIT](LICENSE). ViewOwl app: [github.com/foxtrotdev/viewowl](https://github.com/foxtrotdev/viewowl).
