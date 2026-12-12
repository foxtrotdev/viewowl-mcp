import asyncio
import base64
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from mcp import Client, StdioServerParameters

from viewowl_mcp import (
    CaptureError,
    element_details,
    find_elements,
    hierarchy,
    lint,
    measure,
    parse_devices,
    read_report,
    read_screenshot,
)
from verify_capture import verify


class CaptureTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.path = Path(workspace.name) / "capture.zip"
        self.report = {
            "tool": "DevLens",
            "schema": 1,
            "capturedAt": 17,
            "targetPackage": "com.example.settings",
            "windows": [{
                "root": {
                    "uid": 1, "className": "Layout", "visible": True,
                    "children": [
                        {"uid": 2, "parentUid": 1, "text": "Notifications",
                         "visible": True, "viewId": "id/title", "bounds": [0, 0, 1, 1]},
                        {"uid": 3, "text": "Notifications", "visible": False},
                        {"uid": 4, "text": "secret", "visible": True, "password": True},
                    ],
                },
            }],
        }

    def write(self, screenshot_name=None):
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr("report.json", json.dumps(self.report))
            if screenshot_name:
                archive.writestr(screenshot_name, b"\x89PNG\r\n\x1a\n" + b"fixture")

    def test_search_returns_visible_results_and_element_ancestry(self):
        self.write()
        report = read_report(self.path)
        self.assertEqual([2], [element["uid"] for element in find_elements(report, "notifications", 10, True)])
        self.assertEqual([2, 3], [element["uid"] for element in find_elements(report, "notifications", 10, False)])
        self.assertEqual([1], [node["uid"] for node in element_details(report, 2)["ancestors"]])
        self.assertEqual([], find_elements(report, "secret", 10, True))
        self.assertNotIn("text", element_details(report, 4)["element"])

    def test_parse_devices_reports_serial_model_and_state(self):
        output = (
            b"List of devices attached\n"
            b"R5CY82CJT7K device product:pa3q model:SM_S938B transport_id:1\n"
            b"emulator-5554 device product:sdk model:sdk_gphone64 transport_id:2\n"
            b"1234 unauthorized\n"
        )

        devices = parse_devices(output)

        self.assertEqual(3, len(devices))
        self.assertEqual({"serial": "R5CY82CJT7K", "model": "SM_S938B", "state": "device"}, devices[0])
        self.assertEqual("unauthorized", devices[2]["state"])

    def test_hierarchy_returns_the_subtree_up_to_depth(self):
        report = self.report
        result = hierarchy(report, 1, 1)

        self.assertEqual(1, result["root"]["uid"])
        children = result["root"]["children"]
        self.assertEqual([2, 4], [child["uid"] for child in children])
        self.assertNotIn("children", children[0])

    def test_hierarchy_rejects_unknown_elements(self):
        with self.assertRaises(CaptureError):
            hierarchy(self.report, 99, 2)

    def test_measure_reports_padding_for_nested_elements(self):
        report = {
            "capturedAt": 5,
            "device": {"density": 2.0},
            "windows": [{"root": {"uid": 1, "bounds": [0, 0, 1000, 600],
                                   "children": [{"uid": 2, "bounds": [100, 50, 400, 150]}]}}],
        }

        result = measure(report, 1, 2)

        self.assertEqual(4, len(result["lines"]))
        self.assertEqual({"W", "H"}, {line["axis"] for line in result["lines"]})
        self.assertTrue(all(line["dp"] > 0 for line in result["lines"]))

    def test_measure_reports_one_gap_between_neighbours(self):
        report = {
            "capturedAt": 6,
            "device": {"density": 2.0},
            "windows": [{"root": {"uid": 1, "bounds": [0, 0, 200, 40],
                                   "children": [{"uid": 2, "bounds": [0, 60, 200, 100]}]}}],
        }

        result = measure(report, 1, 2)

        self.assertEqual(1, len(result["lines"]))
        self.assertEqual("H", result["lines"][0]["axis"])
        self.assertEqual(10.0, result["lines"][0]["dp"])

    def test_measure_rejects_unknown_elements(self):
        report = {"capturedAt": 7, "windows": [{"root": {"uid": 1, "bounds": [0, 0, 10, 10]}}]}

        with self.assertRaises(CaptureError):
            measure(report, 1, 99)

    def test_lint_returns_the_capture_findings(self):
        report = {"capturedAt": 9, "nodeCount": 2, "lint": [{"id": "small-touch-2", "title": "Small touch target"}]}

        result = lint(report, 10)

        self.assertEqual(1, result["count"])
        self.assertEqual("small-touch-2", result["issues"][0]["id"])

    def test_screenshot_is_read_from_the_bundle_and_ignores_report_paths(self):
        self.report["screenshotPath"] = "/phone/cache/screenshot.png"
        self.write("screenshot.png")
        self.assertTrue(read_screenshot(self.path).startswith(b"\x89PNG"))
        self.write("../screenshot.png")
        with self.assertRaises(CaptureError):
            read_screenshot(self.path)

    def test_rejects_an_unsupported_report_schema(self):
        self.report["schema"] = 99
        self.write()
        with self.assertRaises(CaptureError):
            read_report(self.path)

    def test_stdio_explains_missing_optional_screenshot(self):
        self.write()

        async def check():
            server = Path(__file__).with_name("viewowl_mcp.py")
            connection = StdioServerParameters(command=sys.executable, args=[str(server), "--capture", str(self.path)])
            async with Client(connection) as client:
                summary = await client.call_tool("screen_summary", {})
                self.assertFalse(summary.structured_content["has_screenshot"])
                image = await client.call_tool("get_screenshot", {"expected_capture": 17})
                self.assertTrue(image.is_error)
                self.assertIn("does not include screenshot.png", image.content[0].text)
                found = await client.call_tool("search_elements", {"query": "Notifications"})
                self.assertEqual(2, found.structured_content["elements"][0]["uid"])

        asyncio.run(check())

    def test_stdio_delivers_structured_details_and_the_png(self):
        self.report["screenshotPath"] = "screenshot.png"
        self.report["nodeCount"] = 4
        self.report["device"] = {"widthPx": 1, "heightPx": 1}
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
            "/x8AAwMCAO+jN1sAAAAASUVORK5CYII="
        )
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr("report.json", json.dumps(self.report))
            archive.writestr("screenshot.png", png)
        asyncio.run(verify(self.path, "com.example.settings", "Notifications"))
