import asyncio
import base64
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from mcp import Client, StdioServerParameters


PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
    "DwQACfsD/QoG9KwAAAAASUVORK5CYII="
)


class LiveCaptureTest(unittest.TestCase):
    def test_stdio_refreshes_the_selected_device_without_overwriting_the_manual_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for index, title in enumerate(("Saved", "Display", "Battery")):
                report = {
                    "tool": "DevLens", "schema": 1, "capturedAt": index + 10,
                    "targetPackage": "com.android.settings", "nodeCount": 1,
                    "screenshotPath": "screenshot.png",
                    "windows": [{"root": {"uid": 1, "text": title, "visible": True}}],
                }
                with zipfile.ZipFile(root / f"{index}.zip", "w") as archive:
                    archive.writestr("report.json", json.dumps(report))
                    archive.writestr("screenshot.png", PNG)
            adb = root / "adb"
            adb.write_text(
                f"#!{sys.executable}\n"
                "import sys\n"
                "from pathlib import Path\n"
                "root = Path(__file__).parent\n"
                "args = sys.argv[1:]\n"
                "if args == ['devices', '-l']:\n"
                "    print('List of devices attached\\nphone device model:SM_S938B\\nemulator device model:Pixel_8')\n"
                "elif args[:4] == ['-s', 'phone', 'shell', 'am']:\n"
                "    state = root / 'state'\n"
                "    index = int(state.read_text()) + 1 if state.exists() else 1\n"
                "    state.write_text(str(index))\n"
                "    print('Broadcast completed: result=-1, data=\"live-' + f'{index:032x}' + '.zip\"')\n"
                "elif args[:6] == ['-s', 'phone', 'exec-out', 'run-as', 'com.pc.devlens.debug', 'cat']:\n"
                "    index = int(Path(args[-1]).stem.removeprefix('live-'), 16)\n"
                "    sys.stdout.buffer.write((root / f'{index}.zip').read_bytes())\n"
                "elif args[:6] != ['-s', 'phone', 'shell', 'run-as', 'com.pc.devlens.debug', 'rm']:\n"
                "    sys.exit(1)\n",
                encoding="utf-8",
            )
            adb.chmod(0o700)
            manual = root / "0.zip"
            original = manual.read_bytes()
            connection = StdioServerParameters(
                command=sys.executable,
                args=[str(Path(__file__).with_name("devlens_mcp.py")), "--capture", str(manual)],
                env={"PATH": str(root)},
            )
            asyncio.run(self.check_live(connection))
            self.assertEqual(original, manual.read_bytes())

    async def check_live(self, connection):
        async with Client(connection) as client:
            saved = await client.call_tool("screen_summary", {})
            self.assertEqual(10, saved.structured_content["capture"])
            ambiguous = await client.call_tool("capture_live_screen", {})
            self.assertTrue(ambiguous.is_error)
            self.assertIn("SM_S938B", ambiguous.content[0].text)
            for index, title in enumerate(("Display", "Battery"), start=11):
                result = await client.call_tool("capture_live_screen", {"device": "SM_S938B"})
                self.assertFalse(result.is_error, result.content)
                self.assertEqual(index, result.structured_content["capture"])
                self.assertEqual("live", result.structured_content["source"])
                matches = await client.call_tool("search_elements", {"query": title})
                self.assertEqual(title, matches.structured_content["elements"][0]["text"])
                picture = await client.call_tool("get_screenshot", {"expected_capture": index})
                self.assertEqual(PNG, base64.b64decode(picture.content[0].data))
            previous = await client.call_tool("get_element", {"uid": 1, "expected_capture": 11})
            self.assertTrue(previous.is_error)
            self.assertIn("capture has changed", previous.content[0].text)
