import argparse
import json
import zipfile
from pathlib import Path
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Image
from mcp.types import ToolAnnotations
from pydantic import Field

REPORT_NAME = "report.json"
SCREENSHOT_NAME = "screenshot.png"
MAX_ENTRY_BYTES = 32 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
DEFAULT_CAPTURE = Path(__file__).resolve().parent / "captures" / "latest.zip"
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)


class CaptureError(ValueError):
    pass


def read_entry(path, name):
    try:
        with zipfile.ZipFile(path) as archive:
            matches = [entry for entry in archive.infolist() if entry.filename == name]
            if not matches:
                raise CaptureError(f"The capture does not include {name}.")
            if len(matches) != 1 or matches[0].file_size > MAX_ENTRY_BYTES:
                raise CaptureError(f"Invalid capture entry: {name}.")
            return archive.read(matches[0])
    except FileNotFoundError as error:
        raise CaptureError("Export a capture from DevLens and place it at the configured ZIP path.") from error
    except (OSError, RuntimeError, zipfile.BadZipFile) as error:
        raise CaptureError("Could not read the DevLens capture ZIP.") from error


def read_report(path):
    try:
        report = json.loads(read_entry(path, REPORT_NAME))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise CaptureError("Invalid DevLens report JSON.") from error
    if not isinstance(report, dict) or report.get("tool") != "DevLens" or report.get("schema") != 1:
        raise CaptureError("Unsupported DevLens report schema.")
    if not isinstance(report.get("capturedAt"), int) or not isinstance(report.get("windows"), list):
        raise CaptureError("The report is missing its capture timestamp or window list.")
    return report


def read_screenshot(path):
    data = read_entry(path, SCREENSHOT_NAME)
    if not data.startswith(PNG_SIGNATURE):
        raise CaptureError("The capture contains an invalid PNG signature.")
    return data


def iter_nodes(report):
    for window in report["windows"]:
        stack = [window.get("root")] if isinstance(window, dict) else []
        while stack:
            node = stack.pop()
            if not isinstance(node, dict):
                continue
            yield node
            children = node.get("children")
            if isinstance(children, list):
                stack.extend(reversed(children))


def node_summary(node):
    keys = ("uid", "className", "viewId", "bounds", "visible", "clickable")
    summary = {key: node[key] for key in keys if key in node}
    if not node.get("password"):
        for key in ("text", "contentDescription", "hint"):
            value = node.get(key)
            if isinstance(value, str) and value:
                summary[key] = value[:600]
    return summary


def find_elements(report, query, limit, visible_only):
    query = query.strip().casefold()
    matches = []
    for node in iter_nodes(report):
        if visible_only and not node.get("visible"):
            continue
        summary = node_summary(node)
        if any(query in summary.get(key, "").casefold()
               for key in ("className", "viewId", "text", "contentDescription", "hint")
               if isinstance(summary.get(key), str)):
            matches.append(summary)
            if len(matches) == limit:
                break
    return matches


def element_details(report, uid):
    nodes = {node["uid"]: node for node in iter_nodes(report) if isinstance(node.get("uid"), int)}
    if uid not in nodes:
        raise CaptureError(f"Element {uid} does not exist in this capture.")
    node = nodes[uid]
    element = node_summary(node)
    keys = (
        "parentUid", "packageName", "depth", "enabled", "checkable", "checked",
        "selected", "scrollable", "focusable", "focused", "editable", "password", "actions",
    )
    element.update({key: node[key] for key in keys if key in node})
    ancestors = []
    seen = {uid}
    parent = node.get("parentUid")
    while isinstance(parent, int) and parent in nodes and parent not in seen:
        seen.add(parent)
        ancestors.append(node_summary(nodes[parent]))
        parent = nodes[parent].get("parentUid")
    children = node.get("children", [])
    return {
        "element": element,
        "ancestors": list(reversed(ancestors)),
        "child_count": len(children) if isinstance(children, list) else 0,
    }


def create_server(capture):
    server = MCPServer("DevLens")

    def report_for(expected_capture):
        report = read_report(capture)
        if expected_capture is not None and report["capturedAt"] != expected_capture:
            raise CaptureError("The capture has changed. Read the screen summary and search again.")
        return report

    @server.tool(annotations=READ_ONLY)
    def screen_summary() -> dict[str, Any]:
        """Summarize the current DevLens capture. Bounds are in screen pixels."""
        report = report_for(None)
        app = report.get("app") or {}
        return {
            "capture": report["capturedAt"],
            "package": report.get("targetPackage"),
            "activity": report.get("activityClass"),
            "app_label": app.get("label"),
            "selected_uid": report.get("selectedUid"),
            "screen": report.get("device"),
            "node_count": report.get("nodeCount"),
            "has_screenshot": report.get("screenshotPath") == SCREENSHOT_NAME,
            "limitations": report.get("limitations", []),
        }

    @server.tool(annotations=READ_ONLY)
    def search_elements(query: str, limit: Annotated[int, Field(ge=1, le=100)] = 20,
                        visible_only: bool = True) -> dict[str, Any]:
        """Find elements by text, class, view ID, hint, or accessibility description."""
        report = report_for(None)
        return {"capture": report["capturedAt"], "elements": find_elements(report, query, limit, visible_only)}

    @server.tool(annotations=READ_ONLY)
    def get_element(uid: int, expected_capture: int | None = None) -> dict[str, Any]:
        """Read an element and its ancestors. Use the capture timestamp returned by search."""
        report = report_for(expected_capture)
        return {"capture": report["capturedAt"], **element_details(report, uid)}

    @server.tool(annotations=READ_ONLY)
    def get_screenshot() -> Image:
        """Return the PNG from the current capture as MCP image content."""
        return Image(data=read_screenshot(capture), format="png")

    return server


def main():
    parser = argparse.ArgumentParser(description="Serve a local DevLens capture over MCP stdio.")
    parser.add_argument("--capture", type=Path, default=DEFAULT_CAPTURE, help="Path to the exported DevLens ZIP.")
    args = parser.parse_args()
    create_server(args.capture).run(transport="stdio")


if __name__ == "__main__":
    main()
