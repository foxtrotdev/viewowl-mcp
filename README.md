# ViewOwl MCP

[![CI](https://github.com/foxtrotdev/viewowl-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/foxtrotdev/viewowl-mcp/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/foxtrotdev/viewowl-mcp)](https://github.com/foxtrotdev/viewowl-mcp/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](https://www.python.org/downloads/)
[![MIT license](https://img.shields.io/badge/license-MIT-FCA311)](LICENSE)

Run this [Model Context Protocol](https://modelcontextprotocol.io) server on your
computer to let an AI assistant search an Android view hierarchy, read element
properties and display a screenshot when available. The companion
[ViewOwl Android app](https://github.com/foxtrotdev/ViewOwl) captures the screen on the device.

| Input | What you need |
| --- | --- |
| Exported ZIP | In ViewOwl, open the inspector and choose **Share capture (ZIP)**. Copy the file to your computer. You can disconnect the device and keep exploring the capture. |
| Live screen | Connect an Android 11+ device over ADB, install **ViewOwl DEBUG** and enable its accessibility service. The assistant can then request a fresh capture. |

For example, capture Android’s Display settings and ask your assistant to find
“Brightness level” and report its bounds. The server exposes the same search
for both inputs.

## Requirements

Install Python 3.11 or later and [uv](https://docs.astral.sh/uv/). Live capture
also requires `adb` on your computer’s `PATH`.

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
| `list_devices` | Connected Android devices with serial, model and state, for picking the `device` argument. |
| `get_hierarchy` | The visible view tree below one element, up to a chosen depth. |
| `measure_elements` | Horizontal and vertical distance in dp between two elements, with the same rules as measure mode in the app. |
| `lint_findings` | Offline accessibility and layout findings stored in the capture. |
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

When a run on the device ends, the debug ViewOwl build can tell the owner that
the phone is free:

```sh
adb shell "am broadcast -n eu.mokrzycki.viewowl.debug/eu.mokrzycki.viewowl.debug.TestStatusReceiver \
  -a eu.mokrzycki.viewowl.DEBUG_STATUS --es message 'Tests finished — the phone is free to use'"
```

Send it while ViewOwl is in the foreground; One UI drops broadcasts aimed at a
manifest receiver in a background app. The same message is throttled to one
toast per ten seconds.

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
