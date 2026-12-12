import argparse
import asyncio
import base64
import struct
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from viewowl_mcp import read_screenshot


async def verify(capture, expected_package, query):
    server = Path(__file__).with_name("viewowl_mcp.py")
    connection = StdioServerParameters(command=sys.executable, args=[str(server), "--capture", str(capture)])
    async with Client(connection) as client:
        assert client.server_info is not None
        assert client.server_info.name == "viewowl" and client.server_info.title == "ViewOwl", client.server_info
        tools = await client.list_tools()
        names = {tool.name for tool in tools.tools}
        assert names == {
            "screen_summary", "search_elements", "get_element", "get_screenshot",
            "capture_live_screen", "measure_elements", "lint_findings",
            "list_devices", "get_hierarchy",
        }
        print(f"MCP handshake: {client.server_info.title} ({client.server_info.name}), {len(names)} tools")

        result = await client.call_tool("screen_summary", {})
        assert not result.is_error
        summary = result.structured_content
        assert summary["package"] == expected_package and summary["node_count"] > 0
        assert summary["has_screenshot"]
        print(f"Capture: {summary['package']}, {summary['node_count']} nodes")

        result = await client.call_tool("search_elements", {"query": query, "limit": 10})
        assert not result.is_error
        found = result.structured_content
        assert found["capture"] == summary["capture"] and found["elements"]
        uid = found["elements"][0]["uid"]
        print(f"Search: {len(found['elements'])} results")

        result = await client.call_tool("get_element", {"uid": uid, "expected_capture": summary["capture"]})
        assert not result.is_error
        details = result.structured_content
        assert details["element"]["uid"] == uid
        assert details["element"]["bounds"] and details["ancestors"]
        print(f"Element: UID {uid}, {len(details['ancestors'])} ancestors, bounds present")

        result = await client.call_tool("get_screenshot", {})
        assert not result.is_error
        image, = result.content
        assert image.type == "image" and image.mime_type == "image/png"
        png = base64.b64decode(image.data)
        assert png == read_screenshot(capture)
        width, height = struct.unpack(">II", png[16:24])
        assert width == summary["screen"]["widthPx"] and height == summary["screen"]["heightPx"]
        print(f"Screenshot: {width} × {height}, {len(png)} bytes, exact match")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify the ViewOwl server over an actual MCP stdio connection.")
    parser.add_argument("capture", type=Path)
    parser.add_argument("--package", required=True)
    parser.add_argument("--query", required=True)
    args = parser.parse_args()
    asyncio.run(verify(args.capture, args.package, args.query))
