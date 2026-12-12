import argparse
import io
import json
import re
import subprocess
import threading
import zipfile
from pathlib import Path
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Image
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

REPORT_NAME = "report.json"
SCREENSHOT_NAME = "screenshot.png"
MAX_ENTRY_BYTES = 32 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
DEFAULT_CAPTURE = Path(__file__).resolve().parent / "captures" / "latest.zip"
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
LIVE_REPLY = re.compile(rb'^Broadcast completed: result=(-?\d+)(?:, data="([^"\r\n]*)")?', re.M)
LIVE_ZIP = re.compile(rb"live-[a-f0-9]{32}\.zip")


class CaptureError(ValueError):
    pass


def read_entry(path, name):
    try:
        with zipfile.ZipFile(io.BytesIO(path) if isinstance(path, bytes) else path) as archive:
            matches = [entry for entry in archive.infolist() if entry.filename == name]
            if not matches:
                raise CaptureError(f"The capture does not include {name}.")
            if len(matches) != 1 or matches[0].file_size > MAX_ENTRY_BYTES:
                raise CaptureError(f"Invalid capture entry: {name}.")
            return archive.read(matches[0])
    except FileNotFoundError as error:
        raise CaptureError("Export a capture from ViewOwl and place it at the configured ZIP path.") from error
    except (OSError, RuntimeError, zipfile.BadZipFile) as error:
        raise CaptureError("Could not read the capture ZIP.") from error


def read_report(path):
    try:
        report = json.loads(read_entry(path, REPORT_NAME))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise CaptureError("Invalid capture report JSON.") from error
    if not isinstance(report, dict) or report.get("tool") not in ("ViewOwl", "DevLens") or report.get("schema") != 1:
        raise CaptureError("Unsupported capture report schema.")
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


def adb(*arguments):
    try:
        return subprocess.run(
            ["adb", *arguments], capture_output=True, check=True, timeout=12,
        ).stdout
    except FileNotFoundError as error:
        raise CaptureError("Install Android platform-tools and put adb on the MCP server's PATH.") from error
    except subprocess.TimeoutExpired as error:
        raise CaptureError("The Android device stopped responding over ADB. Reconnect and retry.") from error
    except (OSError, subprocess.CalledProcessError) as error:
        raise CaptureError("ADB could not read from the Android device. Check the connection and ViewOwl DEBUG.") from error


def adb_device(device):
    connected = []
    for line in adb("devices", "-l").decode(errors="replace").splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[1] == "device":
            model = next((field[6:] for field in fields[2:] if field.startswith("model:")), "")
            connected.append((fields[0], model))
    matches = [
        serial for serial, model in connected
        if device is None or device in (serial, model)
    ]
    if len(matches) == 1:
        return matches[0]
    choices = ", ".join(f"{serial} ({model})" if model else serial for serial, model in connected)
    if not choices:
        raise CaptureError("No authorized Android device is connected over ADB.")
    raise CaptureError(f"Specify one connected device by serial or model. Available devices: {choices}.")


def live_zip(serial):
    device = ("-s", serial)
    packages = adb(*device, "shell", "pm", "list", "packages", "eu.mokrzycki.").decode().splitlines()
    app = next((name for name in ("viewowl", "devlens") if f"package:eu.mokrzycki.{name}.debug" in packages), None)
    if app is None:
        raise CaptureError("Install ViewOwl DEBUG and enable its accessibility service.")

    namespace = f"eu.mokrzycki.{app}"
    package = f"{namespace}.debug"
    receiver = f"{package}/{namespace}.debug.LiveCaptureReceiver"
    action = f"{namespace}.DEBUG_CAPTURE_LIVE"
    reply = adb(*device, "shell", "am", "broadcast", "-n", receiver, "-a", action)
    match = LIVE_REPLY.search(reply)
    if not match:
        raise CaptureError("No live capture response. Install a ViewOwl DEBUG build with MCP live support.")
    code, data = match.groups()
    if code != b"-1" or not data or not LIVE_ZIP.fullmatch(data):
        reason = data.decode(errors="replace") if code == b"0" and data else None
        raise CaptureError(reason or "Live capture unavailable. Install ViewOwl DEBUG and enable its accessibility service.")
    path = f"cache/{app}-live/{data.decode('ascii')}"
    try:
        bundle = adb(*device, "exec-out", "run-as", package, "cat", path)
        if len(bundle) > 2 * MAX_ENTRY_BYTES:
            raise CaptureError("The live capture is too large.")
        return bundle
    finally:
        try:
            adb(*device, "shell", "run-as", package, "rm", "-f", path)
        except CaptureError:
            pass


def summarize(report):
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


def node_index(report):
    nodes = {}

    def walk(node):
        uid = node.get("uid")
        if isinstance(uid, int):
            nodes[uid] = node
        for child in node.get("children") or []:
            walk(child)

    for window in report.get("windows") or []:
        root = window.get("root")
        if isinstance(root, dict):
            walk(root)
    return nodes


def bounds_of(node):
    bounds = node.get("bounds")
    if isinstance(bounds, dict):
        return (bounds["left"], bounds["top"], bounds["right"], bounds["bottom"])
    if isinstance(bounds, (list, tuple)) and len(bounds) == 4:
        return tuple(bounds)
    return None


def _relation(a_low, a_high, b_low, b_high):
    if a_high <= b_low or b_high <= a_low:
        return "disjoint"
    if b_low >= a_low and b_high <= a_high:
        return "nested"
    if a_low >= b_low and a_high <= b_high:
        return "nested"
    return "partial"


def _midpoint(a_low, a_high, b_low, b_high):
    low, high = max(a_low, b_low), min(a_high, b_high)
    return low + (high - low) // 2


def measurement_lines(first, second):
    """Mirrors the measure mode of the app: lines only in free space."""
    a = (first[0], first[1], first[2], first[3])
    b = (second[0], second[1], second[2], second[3])
    horizontal = _relation(a[0], a[2], b[0], b[2])
    vertical = _relation(a[1], a[3], b[1], b[3])
    x = _midpoint(a[0], a[2], b[0], b[2])
    y = _midpoint(a[1], a[3], b[1], b[3])
    lines = []
    if vertical == "disjoint" and horizontal == "disjoint":
        left = b[2] <= a[0]
        above = b[3] <= a[1]
        second_x = b[0] if left else b[2]
        first_x = a[2] if left else a[0]
        second_y = b[1] if above else b[3]
        first_y = a[3] if above else a[1]
        lines.append(((second_x, second_y), (first_x, second_y)))
        lines.append(((first_x, second_y), (first_x, first_y)))
    elif vertical == "disjoint":
        if b[1] >= a[3]:
            lines.append(((x, b[1]), (x, a[3])))
        else:
            lines.append(((x, b[3]), (x, a[1])))
    elif horizontal == "disjoint":
        if b[0] >= a[2]:
            lines.append(((b[0], y), (a[2], y)))
        else:
            lines.append(((b[2], y), (a[0], y)))
    elif vertical == "nested" and horizontal == "nested":
        lines.append(((x, max(a[1], b[1])), (x, min(a[1], b[1]))))
        lines.append(((x, min(a[3], b[3])), (x, max(a[3], b[3]))))
        lines.append(((max(a[0], b[0]), y), (min(a[0], b[0]), y)))
        lines.append(((min(a[2], b[2]), y), (max(a[2], b[2]), y)))
    return [line for line in lines if line[0] != line[1]]


def measure(report, uid_a, uid_b):
    nodes = node_index(report)
    first = nodes.get(uid_a)
    second = nodes.get(uid_b)
    if first is None or second is None:
        raise CaptureError("Unknown element. Search the screen again and use the current uids.")
    first_bounds = bounds_of(first)
    second_bounds = bounds_of(second)
    if first_bounds is None or second_bounds is None:
        raise CaptureError("One of the elements has no bounds in this capture.")
    density = float((report.get("device") or {}).get("density") or 1.0)
    lines = measurement_lines(first_bounds, second_bounds)
    return {
        "capture": report["capturedAt"],
        "density": density,
        "first": {"uid": uid_a, "bounds": list(first_bounds)},
        "second": {"uid": uid_b, "bounds": list(second_bounds)},
        "edges": {
            key: second_bounds[index] - first_bounds[index]
            for index, key in enumerate(("left", "top", "right", "bottom"))
        },
        "lines": [
            {
                "axis": "W" if start[1] == end[1] else "H",
                "from": list(start),
                "to": list(end),
                "px": abs(end[0] - start[0]) + abs(end[1] - start[1]),
                "dp": round((abs(end[0] - start[0]) + abs(end[1] - start[1])) / density, 1),
            }
            for start, end in lines
        ],
    }


def lint(report, limit):
    issues = report.get("lint") or []
    return {
        "capture": report["capturedAt"],
        "node_count": report.get("nodeCount"),
        "count": len(issues),
        "issues": issues[:limit],
    }


def parse_devices(output):
    devices = []
    for line in output.decode(errors="replace").splitlines()[1:]:
        fields = line.split()
        if len(fields) < 2:
            continue
        model = next((field[6:] for field in fields[2:] if field.startswith("model:")), "")
        devices.append({
            "serial": fields[0],
            "model": model or None,
            "state": fields[1],
        })
    return devices


def hierarchy(report, uid, depth):
    nodes = node_index(report)
    node = nodes.get(uid)
    if node is None:
        raise CaptureError("Unknown element. Search the screen again and use the current uids.")

    def walk(current, level):
        summary = node_summary(current)
        if level < depth:
            children = [
                walk(child, level + 1)
                for child in current.get("children") or []
                if child.get("visible", True)
            ]
            if children:
                summary["children"] = children
        return summary

    return {
        "capture": report["capturedAt"],
        "depth": depth,
        "root": walk(node, 0),
    }


def create_server(capture):
    server = MCPServer("viewowl", title="ViewOwl")
    live = None
    capture_lock = threading.Lock()

    def report_for(bundle, expected_capture):
        report = read_report(bundle)
        if expected_capture is not None and report["capturedAt"] != expected_capture:
            raise ToolError("The capture has changed. Read the screen summary and search again.")
        return report

    @server.tool(annotations=READ_ONLY)
    def list_devices() -> dict[str, Any]:
        """List the Android devices connected over ADB, with serial, model and state."""
        try:
            output = adb("devices", "-l")
        except CaptureError as error:
            raise ToolError(str(error)) from error
        return {"devices": parse_devices(output)}

    @server.tool(annotations=READ_ONLY)
    def get_hierarchy(uid: int, depth: Annotated[int, Field(ge=1, le=6)] = 2) -> dict[str, Any]:
        """Read the visible part of the view tree below one element, up to depth levels."""
        report = report_for(live or capture, None)
        try:
            return hierarchy(report, uid, depth)
        except CaptureError as error:
            raise ToolError(str(error)) from error

    @server.tool(annotations=READ_ONLY)
    def measure_elements(uid_a: int, uid_b: int) -> dict[str, Any]:
        """Measure the horizontal and vertical distance between two elements in dp.

        Uses the same rules as measure mode in the app: nested elements report the
        padding on all four sides, neighbours report the gap between the facing
        edges, and elements apart on both axes report the horizontal and vertical
        component. Values are screen pixels and dp.
        """
        report = report_for(live or capture, None)
        try:
            return measure(report, uid_a, uid_b)
        except CaptureError as error:
            raise ToolError(str(error)) from error

    @server.tool(annotations=READ_ONLY)
    def lint_findings(limit: Annotated[int, Field(ge=1, le=250)] = 50) -> dict[str, Any]:
        """Offline accessibility and layout findings from the current capture."""
        report = report_for(live or capture, None)
        return lint(report, limit)

    @server.tool(annotations=READ_ONLY)
    def screen_summary() -> dict[str, Any]:
        """Summarize the last successful ViewOwl capture. Bounds are in screen pixels."""
        cached = live
        return {
            **summarize(report_for(cached or capture, None)),
            "source": "live" if cached is not None else "zip",
        }

    @server.tool(annotations=READ_ONLY)
    def capture_live_screen(device: str | None = None) -> dict[str, Any]:
        """Capture the current Android screen over ADB and use it for subsequent inspection tools.

        Specify the ADB serial or Android model when multiple devices are connected.
        The user can change screens on the phone and call this tool again.
        """
        nonlocal live
        with capture_lock:
            try:
                serial = adb_device(device)
                bundle = live_zip(serial)
                summary = summarize(read_report(bundle))
                read_screenshot(bundle)
            except CaptureError as error:
                raise ToolError(str(error)) from error
            live = bundle
            return {**summary, "source": "live", "device": serial}

    @server.tool(annotations=READ_ONLY)
    def search_elements(query: str, limit: Annotated[int, Field(ge=1, le=100)] = 20,
                        visible_only: bool = True) -> dict[str, Any]:
        """Find elements by text, class, view ID, hint, or accessibility description."""
        report = report_for(live or capture, None)
        return {"capture": report["capturedAt"], "elements": find_elements(report, query, limit, visible_only)}

    @server.tool(annotations=READ_ONLY)
    def get_element(uid: int, expected_capture: int | None = None) -> dict[str, Any]:
        """Read an element and its ancestors. Use the capture timestamp returned by search."""
        report = report_for(live or capture, expected_capture)
        return {"capture": report["capturedAt"], **element_details(report, uid)}

    @server.tool(annotations=READ_ONLY)
    def get_screenshot(expected_capture: int | None = None) -> Image:
        """Return the PNG from the current capture. Pass its timestamp to reject changed captures."""
        bundle = live or capture
        if expected_capture is not None:
            report_for(bundle, expected_capture)
        try:
            png = read_screenshot(bundle)
        except CaptureError as error:
            raise ToolError(str(error)) from error
        return Image(data=png, format="png")

    return server


def main():
    parser = argparse.ArgumentParser(description="Serve a local ViewOwl capture over MCP stdio.")
    parser.add_argument("--capture", type=Path, default=DEFAULT_CAPTURE, help="Path to the exported capture ZIP.")
    args = parser.parse_args()
    create_server(args.capture).run(transport="stdio")


if __name__ == "__main__":
    main()
