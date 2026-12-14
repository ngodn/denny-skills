"""Unit tests for desktop-control/scripts/kbd.py (no /dev/uinput required)."""

from __future__ import annotations

import importlib.util
import io
import subprocess
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPT_PATH = TESTS_DIR.parent / "scripts" / "kbd.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("dc_kbd", SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


kbd = _load_module()


class FakeDevice:
    def __init__(self, fail_on_event: int | None = None):
        self.events: list[tuple[int, int]] = []
        self.opened = False
        self.closed = False
        self.fail_on_event = fail_on_event

    def __enter__(self):
        self.opened = True
        return self

    def ev(self, code: int, val: int) -> None:
        if self.fail_on_event is not None and len(self.events) == self.fail_on_event:
            self.fail_on_event = None
            raise RuntimeError("injected device error")
        self.events.append((code, val))

    def __exit__(self, *_):
        self.closed = True


class KbdTests(unittest.TestCase):
    def test_plan_type_mapping_and_invalid_char(self):
        steps = kbd.plan_type("aA@ ")
        self.assertEqual(len(steps), 4)
        # 'a' unshifted
        self.assertEqual(steps[0][1], [(kbd.K["a"], 1), (kbd.K["a"], 0)])
        # 'A' shifted
        self.assertEqual(
            steps[1][1],
            [(kbd.LSHIFT, 1), (kbd.K["a"], 1), (kbd.K["a"], 0), (kbd.LSHIFT, 0)],
        )
        # '@' is Shift+2
        self.assertEqual(
            steps[2][1],
            [(kbd.LSHIFT, 1), (kbd.K["2"], 1), (kbd.K["2"], 0), (kbd.LSHIFT, 0)],
        )
        # space
        self.assertEqual(steps[3][1], [(kbd.K[" "], 1), (kbd.K[" "], 0)])

        with self.assertRaises(ValueError):
            kbd.plan_type("ok\u20ac")

    def test_plan_keys_new_keys_and_unknown_rejected_upfront(self):
        expected_named = [
            "super",
            "space",
            "pageup",
            "pagedown",
            "insert",
            *(f"f{i}" for i in range(1, 13)),
        ]
        for name in expected_named:
            self.assertIn(name, kbd.NAMED)
            self.assertIn(kbd.NAMED[name], kbd.ALL_KEYCODES)

        steps = kbd.plan_keys(["ctrl+shift+f12", "super+space pageup pagedown insert"])
        self.assertEqual([s[0] for s in steps], ["ctrl+shift+f12", "super+space", "pageup", "pagedown", "insert"])
        self.assertEqual(
            steps[0][1],
            [
                (kbd.NAMED["ctrl"], 1),
                (kbd.NAMED["shift"], 1),
                (kbd.NAMED["f12"], 1),
                (kbd.NAMED["f12"], 0),
                (kbd.NAMED["shift"], 0),
                (kbd.NAMED["ctrl"], 0),
            ],
        )

        # Unknown key in second combo errors before anything runs.
        with self.assertRaises(ValueError):
            kbd.plan_keys(["enter", "ctrl+boguskey"])
        with self.assertRaises(ValueError):
            kbd.plan_keys(["ctrl+"])

    def test_browser_refusal_and_override(self):
        for browser_cls in (
            "google-chrome",
            "Chromium",
            "firefox",
            "org.mozilla.firefox",
            "brave-browser",
            "microsoft-edge",
            "zen-browser",
            "app.zen_browser.zen",
            "vivaldi-stable",
        ):
            dev = FakeDevice()
            err = io.StringIO()
            with redirect_stderr(err):
                rc = kbd.main(
                    ["type", "--class", browser_cls, "hello"],
                    get_active_window=lambda c=browser_cls: {"class": c, "address": "0x1"},
                    device_factory=lambda d=dev: d,
                )
            self.assertEqual(rc, 1, f"expected refusal for {browser_cls}")
            self.assertIn("office-browser", err.getvalue())
            self.assertFalse(dev.opened)

        # Non-browser passes
        dev_ok = FakeDevice()
        rc_ok = kbd.main(
            ["type", "--class", "kitty", "hi"],
            get_active_window=lambda: {"class": "kitty", "address": "0x2"},
            device_factory=lambda: dev_ok,
        )
        self.assertEqual(rc_ok, 0)
        self.assertTrue(dev_ok.opened)
        self.assertEqual(len(dev_ok.events), 4)

        # --allow-browser overrides
        dev_ov = FakeDevice()
        rc_ov = kbd.main(
            ["type", "--class", "google-chrome", "--allow-browser", "hi"],
            get_active_window=lambda: {"class": "google-chrome", "address": "0x3"},
            device_factory=lambda: dev_ov,
        )
        self.assertEqual(rc_ov, 0)
        self.assertEqual(len(dev_ov.events), 4)

    def test_focus_change_mid_type_stops_and_releases_modifiers(self):
        calls = {"n": 0}

        def active_window():
            calls["n"] += 1
            # Call 1: preflight, Call 2: before char 0, Call 3: before char 4 -> focus changed!
            if calls["n"] <= 2:
                return {"class": "kitty", "address": "0xaaa"}
            return {"class": "code", "address": "0xbbb"}

        dev = FakeDevice()
        steps = kbd.plan_type("abcdefgh")
        target = kbd.TargetSpec(class_regex="kitty")

        # Simulate preflight + execute_plan as main() does
        kbd.check_focus(active_window(), target, sent=0, total=len(steps))
        with self.assertRaises(kbd.FocusLostError) as ctx:
            kbd.execute_plan(
                steps,
                device=dev,
                get_active_window=active_window,
                target=target,
                check_every=4,
            )

        self.assertEqual(ctx.exception.sent, 4)
        self.assertEqual(ctx.exception.total, 8)
        self.assertIn("sent 4/8", str(ctx.exception))
        # First 4 chars (8 events) + 4 modifier release events in finally
        self.assertEqual(len(dev.events), 8 + len(kbd.MODIFIER_CODES))
        tail = dev.events[-len(kbd.MODIFIER_CODES):]
        self.assertEqual(set(tail), {(m, 0) for m in kbd.MODIFIER_CODES})

    def test_finally_releases_held_keys_on_mid_combo_error(self):
        dev = FakeDevice(fail_on_event=2)  # fails right after pressing ctrl and shift
        steps = kbd.plan_keys(["ctrl+shift+a"])
        with self.assertRaises(RuntimeError):
            kbd.execute_plan(
                steps,
                device=dev,
                get_active_window=lambda: {"class": "kitty", "address": "0x1"},
                target=kbd.TargetSpec(address="0x1"),
            )
        # Held keys ctrl and shift must have been released (val=0) in finally
        released = [code for code, val in dev.events if val == 0]
        self.assertIn(kbd.NAMED["ctrl"], released)
        self.assertIn(kbd.NAMED["shift"], released)
        self.assertIn(kbd.NAMED["alt"], released)
        self.assertIn(kbd.NAMED["super"], released)

    def test_cli_requires_target_and_rejects_unknown_key(self):
        p_missing = subprocess.run(
            [sys.executable, "-I", str(SCRIPT_PATH), "type", "hello"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertNotEqual(p_missing.returncode, 0)
        self.assertIn("--class", p_missing.stderr)

        p_unknown = subprocess.run(
            [sys.executable, "-I", str(SCRIPT_PATH), "key", "--class", "kitty", "ctrl+notakey"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertNotEqual(p_unknown.returncode, 0)
        self.assertIn("unknown key", p_unknown.stderr)


if __name__ == "__main__":
    unittest.main()
