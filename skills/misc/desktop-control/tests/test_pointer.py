"""Unit tests for desktop-control/scripts/pointer.py (no /dev/uinput required)."""

from __future__ import annotations

import importlib.util
import io
import unittest
from contextlib import redirect_stderr
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPT_PATH = TESTS_DIR.parent / "scripts" / "pointer.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("dc_pointer", SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


ptr = _load_module()


class FakeMouse:
    def __init__(self):
        self.opened = False
        self.events: list[tuple[int, int, int]] = []

    def __enter__(self):
        self.opened = True
        return self

    def ev(self, t: int, c: int, v: int) -> None:
        self.events.append((t, c, v))

    def __exit__(self, *_):
        pass


MONITORS = [
    {
        "id": 1,
        "name": "DP-1",
        "activeWorkspace": {"id": 2, "name": "2"},
        "specialWorkspace": {"id": 0, "name": ""},
        "disabled": False,
    }
]

CLIENTS = [
    {
        "address": "0x1",
        "class": "kitty",
        "workspace": {"id": 2, "name": "2"},
        "at": [0, 0],
        "size": [1000, 800],
        "mapped": True,
        "hidden": False,
        "floating": False,
        "fullscreen": 0,
        "pinned": False,
        "focusHistoryID": 1,
    },
    {
        "address": "0x2",
        "class": "floating-dialog",
        "workspace": {"id": 2, "name": "2"},
        "at": [200, 200],
        "size": [300, 200],
        "mapped": True,
        "hidden": False,
        "floating": True,
        "fullscreen": 0,
        "pinned": False,
        "focusHistoryID": 0,
    },
    {
        "address": "0x3",
        "class": "hidden-app",
        "workspace": {"id": 9, "name": "9"},
        "at": [1200, 100],
        "size": [400, 400],
        "mapped": True,
        "hidden": False,
        "floating": False,
        "fullscreen": 0,
        "pinned": False,
        "focusHistoryID": 2,
    },
]


class PointerTests(unittest.TestCase):
    def test_click_without_class_keeps_existing_behavior(self):
        moved: list[tuple[int, int]] = []
        mouse = FakeMouse()
        rc = ptr.main(
            ["click", "50", "60"],
            mover=lambda x, y: moved.append((x, y)),
            mouse_factory=lambda: mouse,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(moved, [(50, 60)])
        self.assertTrue(mouse.opened)
        self.assertEqual(len(mouse.events), 2)

    def test_click_with_class_matches_topmost_window(self):
        moved: list[tuple[int, int]] = []
        mouse = FakeMouse()
        # (250, 250) overlaps both kitty (tiled) and floating-dialog (floating)
        rc = ptr.main(
            ["click", "250", "250", "--class", "floating-dialog"],
            mover=lambda x, y: moved.append((x, y)),
            state_loader=lambda: (CLIENTS, MONITORS),
            mouse_factory=lambda: mouse,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(moved, [(250, 250)])
        self.assertTrue(mouse.opened)

    def test_click_with_class_aborts_when_wrong_window_is_on_top(self):
        moved: list[tuple[int, int]] = []
        mouse = FakeMouse()
        err = io.StringIO()
        with redirect_stderr(err):
            rc = ptr.main(
                ["click", "250", "250", "--class", "kitty"],
                mover=lambda x, y: moved.append((x, y)),
                state_loader=lambda: (CLIENTS, MONITORS),
                mouse_factory=lambda: mouse,
            )
        self.assertEqual(rc, 1)
        self.assertEqual(moved, [(250, 250)])
        self.assertFalse(mouse.opened)
        self.assertIn("floating-dialog", err.getvalue())

    def test_click_with_class_aborts_when_only_hidden_workspace_window_covers_point(self):
        mouse = FakeMouse()
        err = io.StringIO()
        with redirect_stderr(err):
            rc = ptr.main(
                ["click", "1300", "200", "--class", "hidden-app"],
                mover=lambda x, y: None,
                state_loader=lambda: (CLIENTS, MONITORS),
                mouse_factory=lambda: mouse,
            )
        self.assertEqual(rc, 1)
        self.assertFalse(mouse.opened)
        self.assertIn("no visible window", err.getvalue())


if __name__ == "__main__":
    unittest.main()
