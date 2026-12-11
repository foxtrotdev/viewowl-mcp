# ViewOwl MCP

A local MCP server for inspecting Android interfaces. It reads a view tree
from `report.json` and an optional `screenshot.png` in a capture ZIP.

## Setup

Install Python 3.11 or later and `uv`, then run these commands from the MCP
repository.

```sh
rtk uv sync --locked
rtk uv run --locked python viewowl_mcp.py
```

In a trusted Codex project, `.codex/config.toml` registers the server as
`viewowl` with the display name **ViewOwl**. Codex starts the server and
communicates through stdio.

## Capture the current screen over ADB

On the Mac, make `adb` available on the MCP server's PATH. On an unlocked
phone running Android 11 or later, enable the ViewOwl DEBUG accessibility
service and open the screen you want to inspect.

- `capture_live_screen` fetches one current screenshot and report. If
  several devices are connected, set `device` to the model or ADB serial,
  such as `SM_S938B` for the Galaxy S25 Ultra.
- `screen_summary`, `search_elements`, `get_element`, and `get_screenshot`
  read the latest successful capture in the MCP session. Pass a capture ID
  as `expected_capture` to `get_element` or `get_screenshot` to make sure
  the result comes from that capture.
- Call `capture_live_screen` again after changing screens. The server uses
  `captures/latest.zip` until the first live capture in the session.

## Read an exported capture

In ViewOwl, select **More → Share capture (ZIP)** and place the exported file
at `captures/latest.zip`. Use `--capture /path/to/capture.zip` to read a
different archive.

- `screen_summary` returns the app, screen dimensions, element count, and
  screenshot availability.
- `search_elements` searches text, IDs, classes, and accessibility labels.
- `get_element` returns the selected element's properties, bounds, and ancestors.
- `get_screenshot` returns a PNG as an MCP image block.

When replacing a ZIP, pass the capture ID from the search result to
`get_element` to check that the details come from the same capture. Git
ignores the `captures/` directory.

## Verification

```sh
rtk uv run --locked python -m unittest discover
rtk uv run --locked python verify_capture.py captures/latest.zip \
  --package com.android.settings --query brightness
```

For the second command, use the package and text visible in your capture.
The test communicates over MCP stdio and compares the returned PNG with
the one in the ZIP.
