"""Unit tests for desktop-control/scripts/win.py."""

from __future__ import annotations

import importlib.util
import io
import json
import struct
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPT_PATH = TESTS_DIR.parent / "scripts" / "win.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("dc_win", SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


win = _load_module()


def _write_fake_png(path: Path, width: int, height: int) -> None:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = win.PNG_SIGNATURE + struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"
    path.write_bytes(data)


SAMPLE_MONITORS = [
    {
        "id": 0,
        "name": "HDMI-A-1",
        "x": -1080,
        "y": -384,
        "width": 1920,
        "height": 1080,
        "scale": 1.0,
        "activeWorkspace": {"id": 8, "name": "8"},
        "specialWorkspace": {"id": 0, "name": ""},
        "disabled": False,
    },
    {
        "id": 2,
        "name": "DP-2",
        "x": 2048,
        "y": 0,
        "width": 3840,
        "height": 2160,
        "scale": 1.5,
        "activeWorkspace": {"id": 4, "name": "4"},
        "specialWorkspace": {"id": 0, "name": ""},
        "disabled": False,
    },
]

SAMPLE_CLIENTS = [
    {
        "address": "0x1111",
        "class": "kitty",
        "title": "dev-shell",
        "workspace": {"id": 4, "name": "4"},
        "monitor": 2,
        "at": [2060, 38],
        "size": [1000, 800],
        "mapped": True,
        "hidden": False,
        "visible": True,
    },
    {
        "address": "0x2222",
        "class": "orca",
        "title": "Agent Panel",
        "workspace": {"id": 9, "name": "9"},  # inactive workspace, even though visible=True!
        "monitor": 2,
        "at": [2060, 38],
        "size": [1200, 900],
        "mapped": True,
        "hidden": False,
        "visible": True,
    },
    {
        "address": "0x3333",
        "class": "code",
        "title": "workspace-a",
        "workspace": {"id": 8, "name": "8"},
        "monitor": 0,
        "at": [-1068, -346],
        "size": [800, 600],
        "mapped": True,
        "hidden": False,
        "visible": True,
    },
]

SAMPLE_ACTIVE = {"address": "0x1111", "class": "kitty"}


class WinTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="dc-win-test-")
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _state(self):
        return SAMPLE_CLIENTS, SAMPLE_MONITORS, SAMPLE_ACTIVE

    def test_list_filters_and_detects_hidden_workspace(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = win.main(["list", "--json"], state_loader=self._state)
        self.assertEqual(rc, 0)
        items = json.loads(buf.getvalue())
        by_addr = {i["address"]: i for i in items}
        self.assertTrue(by_addr["0x1111"]["focused"])
        self.assertTrue(by_addr["0x1111"]["workspace_visible"])
        self.assertEqual(by_addr["0x1111"]["monitor"], "DP-2")
        # Inactive workspace is detected even when Hyprland reports visible=True.
        self.assertFalse(by_addr["0x2222"]["workspace_visible"])
        self.assertFalse(by_addr["0x2222"]["focused"])

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = win.main(["list", "--class", "code", "--json"], state_loader=self._state)
        self.assertEqual(rc2, 0)
        filtered = json.loads(buf2.getvalue())
        self.assertEqual([i["address"] for i in filtered], ["0x3333"])

    def test_shot_visible_window_and_factor_output(self):
        out_png = self.tmp / "kitty.png"
        captured_geoms: list[str] = []

        def fake_shot(path: Path, geom: str) -> str:
            captured_geoms.append(geom)
            # 1.5x monitor scale -> 1000x800 layout becomes 1500x1200 image
            _write_fake_png(path, 1500, 1200)
            return f"{path} (WAYLAND_DISPLAY=wayland-1)"

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = win.main(
                ["shot", str(out_png), "--class", "kitty", "--json"],
                state_loader=self._state,
                shot_runner=fake_shot,
            )
        self.assertEqual(rc, 0)
        self.assertEqual(captured_geoms, ["2060,38 1000x800"])
        data = json.loads(buf.getvalue())
        self.assertEqual(data["origin"], [2060, 38])
        self.assertEqual(data["layout_size"], [1000, 800])
        self.assertEqual(data["image_size"], [1500, 1200])
        self.assertAlmostEqual(data["px_to_layout_x"], 1000 / 1500)
        self.assertAlmostEqual(data["px_to_layout_y"], 800 / 1200)

    def test_shot_refuses_hidden_workspace(self):
        out_png = self.tmp / "orca.png"
        called = False

        def fake_shot(path: Path, geom: str) -> str:
            nonlocal called
            called = True
            return ""

        err = io.StringIO()
        with redirect_stderr(err):
            rc = win.main(
                ["shot", str(out_png), "--class", "orca"],
                state_loader=self._state,
                shot_runner=fake_shot,
            )
        self.assertEqual(rc, 1)
        self.assertFalse(called)
        self.assertIn("hidden workspace", err.getvalue().lower())

    def test_point_converts_scaled_and_negative_origin_pixels(self):
        # 1.5x scaled window on DP-2: origin (2060, 38), layout 1000x800, shot 1500x1200
        shot1 = self.tmp / "kitty.png"
        _write_fake_png(shot1, 1500, 1200)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = win.main(
                ["point", "--class", "kitty", "300", "600", "--shot", str(shot1)],
                state_loader=self._state,
            )
        self.assertEqual(rc, 0)
        # 2060 + 300*(1000/1500) = 2260; 38 + 600*(800/1200) = 438
        self.assertEqual(buf.getvalue().strip(), "2260 438")

        # Negative origin monitor on HDMI-A-1: origin (-1068, -346), 1.0x scale
        shot2 = self.tmp / "code.png"
        _write_fake_png(shot2, 800, 600)
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = win.main(
                ["point", "--address", "0x3333", "100", "50", "--shot", str(shot2)],
                state_loader=self._state,
            )
        self.assertEqual(rc2, 0)
        self.assertEqual(buf2.getvalue().strip(), "-968 -296")

        # Out of bounds pixel rejected
        err = io.StringIO()
        with redirect_stderr(err):
            rc3 = win.main(
                ["point", "--class", "kitty", "1600", "100", "--shot", str(shot1)],
                state_loader=self._state,
            )
        self.assertEqual(rc3, 1)
        self.assertIn("outside screenshot bounds", err.getvalue())


if __name__ == "__main__":
    unittest.main()
