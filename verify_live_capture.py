import argparse
import asyncio
import base64
import hashlib
import struct
import subprocess
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters


SETTINGS_TASK_FLAGS = "0x10008000"  # FLAG_ACTIVITY_NEW_TASK | FLAG_ACTIVITY_CLEAR_TASK


async def verify(serial, output, language):
    server = Path(__file__).with_name("viewowl_mcp.py")
    output.mkdir(parents=True, exist_ok=True)
    captures = []
    labels = ("Wyświetlacz", "Dostępność") if language == "pl" else ("Display", "Accessibility")
    async with Client(StdioServerParameters(command=sys.executable, args=[str(server)])) as client:
        for action, query in zip(("DISPLAY_SETTINGS", "ACCESSIBILITY_SETTINGS"), labels):
            subprocess.run(
                [
                    "adb", "-s", serial, "shell", "am", "start", "-W",
                    "-f", SETTINGS_TASK_FLAGS, "-a", f"android.settings.{action}",
                ],
                check=True, capture_output=True, timeout=10,
            )
            result = await client.call_tool("capture_live_screen", {"device": serial})
            assert not result.is_error, result.content
            summary = result.structured_content
            assert summary["source"] == "live" and summary["package"] == "com.android.settings", summary
            assert summary["node_count"] > 0 and summary["has_screenshot"], summary
            args = {"expected_capture": summary["capture"]}
            found = await client.call_tool("search_elements", {"query": query})
            assert not found.is_error, found.content
            assert found.structured_content["capture"] == summary["capture"], found.content
            element = found.structured_content["elements"][0]
            detail = await client.call_tool("get_element", {"uid": element["uid"], **args})
            assert not detail.is_error and detail.structured_content["element"]["bounds"], detail.content
            image = await client.call_tool("get_screenshot", args)
            assert not image.is_error and image.content[0].mime_type == "image/png", image.content
            png = base64.b64decode(image.content[0].data)
            dimensions = struct.unpack(">II", png[16:24])
            assert dimensions == (summary["screen"]["widthPx"], summary["screen"]["heightPx"]), dimensions
            (output / f"{action.lower()}.png").write_bytes(png)
            digest = hashlib.sha256(png).hexdigest()
            captures.append((summary["capture"], digest))
            print(f"{action} title={query}, nodes={summary['node_count']}, png={dimensions}, sha256={digest}")
        assert captures[0][0] != captures[1][0], "Both actions returned the same capture ID"
        assert captures[0][1] != captures[1][1], "Both Settings screens returned the same PNG"
        obsolete = await client.call_tool("get_screenshot", {"expected_capture": captures[0][0]})
        assert obsolete.is_error and "capture has changed" in obsolete.content[0].text
        print("PASS: same MCP session, two current Android screens and rejection of the old capture")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify live ViewOwl by opening two Android Settings screens.")
    parser.add_argument("serial")
    parser.add_argument("output", type=Path)
    parser.add_argument("--language", choices=("pl", "en"), default="pl")
    args = parser.parse_args()
    asyncio.run(verify(args.serial, args.output, args.language))
