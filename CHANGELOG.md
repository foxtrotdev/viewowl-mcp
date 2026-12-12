# Changelog

## 0.5.0

Features

• `list_devices` shows the connected Android devices with serial, model and state.
• `get_hierarchy` returns the visible view tree below one element up to a chosen depth.

## 0.4.0

Features

• `measure_elements` reports the horizontal and vertical distance between two elements in dp, with the same rules as measure mode in the app.
• `lint_findings` lists the offline accessibility and layout findings stored in the capture.

## 0.3.0

Features

• The server appears as ViewOwl and uses the `viewowl` identifier in Codex.
• Live capture uses ViewOwl DEBUG and supports earlier DevLens DEBUG builds.

Fixes

• Accepts ViewOwl reports while keeping previously exported captures readable.

## 0.2.0

Features

• Capture the current screen over ADB with a choice of device.
• Get a screenshot and inspect its elements in the same MCP session.

## 0.1.0

Features

• Read ZIP archives exported from DevLens through a local MCP server.
• Get a screen summary, search elements, inspect element details, and retrieve the PNG.
