#!/usr/bin/env python3
"""Type text (US layout) or send key combos through a temporary uinput keyboard.

Safe by default:
- Requires --class REGEX or --address ADDR matching `hyprctl activewindow -j`.
- Rechecks focus before the first key and every N items; aborts and releases
  modifiers immediately if focus changes.
- Refuses browser windows unless --allow-browser is passed.

Usage:
  kbd.py type --class REGEX [--address ADDR] [--allow-browser] TEXT
  kbd.py key  --class REGEX [--address ADDR] [--allow-browser] SPEC [SPEC ...]
"""

from __future__ import annotations

import argparse
import dataclasses
import fcntl
import json
import os
import re
import struct
import subprocess
import sys
import time
from typing import Any, Callable

UI_SET_EVBIT, UI_SET_KEYBIT = 0x40045564, 0x40045565
UI_DEV_CREATE, UI_DEV_DESTROY = 0x5501, 0x5502
EV_SYN, EV_KEY = 0, 1

# Linux input-event-codes (US QWERTY layout)
K: dict[str, int] = {c: n for c, n in zip("1234567890", [2, 3, 4, 5, 6, 7, 8, 9, 10, 11])}
K.update({c: n for c, n in zip("qwertyuiop", range(16, 26))})
K.update({c: n for c, n in zip("asdfghjkl", range(30, 39))})
K.update({c: n for c, n in zip("zxcvbnm", range(44, 51))})
K.update(
    {
        "-": 12,
        "=": 13,
        "[": 26,
        "]": 27,
        ";": 39,
        "'": 40,
        "`": 41,
        "\\": 43,
        ",": 51,
        ".": 52,
        "/": 53,
        " ": 57,
    }
)
SHIFTED: dict[str, str] = {
    "!": "1",
    "@": "2",
    "#": "3",
    "$": "4",
    "%": "5",
    "^": "6",
    "&": "7",
    "*": "8",
    "(": "9",
    ")": "0",
    "_": "-",
    "+": "=",
    "{": "[",
    "}": "]",
    ":": ";",
    '"': "'",
    "~": "`",
    "|": "\\",
    "<": ",",
    ">": ".",
    "?": "/",
}
NAMED: dict[str, int] = {
    "esc": 1,
    "backspace": 14,
    "tab": 15,
    "enter": 28,
    "ctrl": 29,
    "shift": 42,
    "alt": 56,
    "space": 57,
    "f1": 59,
    "f2": 60,
    "f3": 61,
    "f4": 62,
    "f5": 63,
    "f6": 64,
    "f7": 65,
    "f8": 66,
    "f9": 67,
    "f10": 68,
    "f11": 87,
    "f12": 88,
    "home": 102,
    "up": 103,
    "pageup": 104,
    "left": 105,
    "right": 106,
    "end": 107,
    "down": 108,
    "pagedown": 109,
    "insert": 110,
    "delete": 111,
    "super": 125,
}
LSHIFT = NAMED["shift"]
MODIFIER_CODES: tuple[int, ...] = (
    NAMED["ctrl"],
    NAMED["shift"],
    NAMED["alt"],
    NAMED["super"],
)
ALL_KEYCODES: tuple[int, ...] = tuple(sorted(set(K.values()) | set(NAMED.values())))

BROWSER_CLASS_RE = re.compile(
    r"(?:^|[^a-z0-9])("
    r"google-chrome|chromium|chrome|firefox|librewolf|waterfox|"
    r"brave(?:-browser)?|microsoft-edge|msedge|edge|"
    r"zen(?:-browser|-alpha|-beta)?|vivaldi|opera|qutebrowser|floorp|thorium|epiphany"
    r")(?:$|[^a-z0-9])",
    re.IGNORECASE,
)


class KbdError(Exception):
    """Base error for keyboard planning or guard failures."""


class BrowserRefusedError(KbdError):
    """Raised when targeting a browser window without --allow-browser."""


class FocusLostError(KbdError):
    """Raised when active window does not match target before or during input."""

    def __init__(self, message: str, *, sent: int = 0, total: int = 0) -> None:
        super().__init__(message)
        self.sent = sent
        self.total = total


@dataclasses.dataclass(frozen=True)
class TargetSpec:
    class_regex: str | None = None
    address: str | None = None
    allow_browser: bool = False


def normalize_address(addr: str) -> str:
    raw = addr.strip().lower()
    if raw.startswith("0x"):
        raw = raw[2:]
    return raw.lstrip("0") or "0"


def is_browser_window(window: dict[str, Any]) -> bool:
    for field in ("class", "initialClass"):
        val = window.get(field)
        if isinstance(val, str) and val and BROWSER_CLASS_RE.search(val):
            return True
    return False


def check_focus(
    active_window: dict[str, Any] | None,
    target: TargetSpec,
    *,
    sent: int = 0,
    total: int = 0,
) -> None:
    if not isinstance(active_window, dict) or (
        not active_window.get("address") and not active_window.get("class")
    ):
        raise FocusLostError(
            f"no active window (sent {sent}/{total})",
            sent=sent,
            total=total,
        )

    win_class = str(active_window.get("class") or "")
    win_addr = str(active_window.get("address") or "")

    if target.address is not None:
        if not win_addr or normalize_address(win_addr) != normalize_address(target.address):
            raise FocusLostError(
                f"active window address {win_addr!r} (class {win_class!r}) does not match "
                f"--address {target.address!r} (sent {sent}/{total})",
                sent=sent,
                total=total,
            )

    if target.class_regex is not None:
        if not re.search(target.class_regex, win_class, re.IGNORECASE):
            raise FocusLostError(
                f"active window class {win_class!r} (address {win_addr!r}) does not match "
                f"--class {target.class_regex!r} (sent {sent}/{total})",
                sent=sent,
                total=total,
            )

    if not target.allow_browser and is_browser_window(active_window):
        raise BrowserRefusedError(
            f"refusing to send keys to browser window {win_class!r}; "
            "use the office-browser skill (chrome-devtools MCP) instead, "
            "or pass --allow-browser to override"
        )


def plan_type(text: str) -> list[tuple[str, list[tuple[int, int]]]]:
    """Convert text into per-character (code, value) events. Validates all chars up front."""
    steps: list[tuple[str, list[tuple[int, int]]]] = []
    for ch in text:
        if ch in K:
            code = K[ch]
            steps.append((ch, [(code, 1), (code, 0)]))
        elif ch.isupper() and ch.lower() in K:
            code = K[ch.lower()]
            steps.append((ch, [(LSHIFT, 1), (code, 1), (code, 0), (LSHIFT, 0)]))
        elif ch in SHIFTED:
            code = K[SHIFTED[ch]]
            steps.append((ch, [(LSHIFT, 1), (code, 1), (code, 0), (LSHIFT, 0)]))
        else:
            raise ValueError(f"cannot type unsupported character {ch!r}")
    return steps


def plan_combo(spec: str) -> list[tuple[int, int]]:
    """Convert a key combo spec like 'ctrl+shift+f5' into press/release events."""
    if not spec or not spec.strip():
        raise ValueError("empty key combo")
    parts = spec.split("+")
    codes: list[int] = []
    for raw_part in parts:
        part = raw_part.strip().lower()
        if not part:
            raise ValueError(f"empty key name in combo {spec!r}")
        if part in NAMED:
            code = NAMED[part]
        elif len(part) == 1 and part in K:
            code = K[part]
        else:
            raise ValueError(f"unknown key {raw_part!r} in combo {spec!r}")
        codes.append(code)
    return [(c, 1) for c in codes] + [(c, 0) for c in reversed(codes)]


def plan_keys(specs: list[str]) -> list[tuple[str, list[tuple[int, int]]]]:
    """Parse and validate all combo specs up front before sending any event."""
    tokens: list[str] = []
    for item in specs:
        tokens.extend(item.split())
    if not tokens:
        raise ValueError("no key combos provided")
    return [(tok, plan_combo(tok)) for tok in tokens]


def get_active_window_hyprctl() -> dict[str, Any]:
    proc = subprocess.run(
        ["hyprctl", "activewindow", "-j"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        raise KbdError(f"hyprctl activewindow failed: {err}")
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise KbdError(f"invalid JSON from hyprctl activewindow: {exc}") from exc
    return data if isinstance(data, dict) else {}


def execute_plan(
    steps: list[tuple[str, list[tuple[int, int]]]],
    *,
    device: Any,
    get_active_window: Callable[[], dict[str, Any]],
    target: TargetSpec,
    check_every: int = 4,
) -> int:
    """Send planned steps to device, rechecking focus periodically and releasing keys in finally."""
    if check_every < 1:
        raise ValueError("check_every must be >= 1")

    total = len(steps)
    sent = 0
    pressed: list[int] = []
    failed = False

    check_focus(get_active_window(), target, sent=0, total=total)
    try:
        for idx, (_label, events) in enumerate(steps):
            if idx > 0 and idx % check_every == 0:
                check_focus(get_active_window(), target, sent=sent, total=total)
            for code, val in events:
                device.ev(code, val)
                if val == 1:
                    pressed.append(code)
                elif val == 0 and code in pressed:
                    pressed.remove(code)
            sent += 1
        return sent
    except BaseException:
        failed = True
        raise
    finally:
        # Release any key still held down, and on abort also release all modifiers.
        to_release: list[int] = list(reversed(pressed))
        if failed:
            for mod in MODIFIER_CODES:
                if mod not in to_release:
                    to_release.append(mod)
        for code in to_release:
            try:
                device.ev(code, 0)
            except OSError:
                pass


class Kbd:
    def __init__(self, device_path: str = "/dev/uinput", warmup: float = 0.6, delay: float = 0.012):
        self.device_path = device_path
        self.warmup = warmup
        self.delay = delay
        self.fd: int | None = None

    def __enter__(self) -> Kbd:
        self.fd = os.open(self.device_path, os.O_WRONLY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
            for code in ALL_KEYCODES:
                fcntl.ioctl(self.fd, UI_SET_KEYBIT, code)
            header = (
                b"agent-keyboard".ljust(80, b"\0")
                + struct.pack("HHHHi", 3, 1, 2, 1, 0)
                + b"\0" * (4 * 64 * 4)
            )
            os.write(self.fd, header)
            fcntl.ioctl(self.fd, UI_DEV_CREATE)
            time.sleep(self.warmup)
        except BaseException:
            os.close(self.fd)
            self.fd = None
            raise
        return self

    def ev(self, code: int, val: int) -> None:
        assert self.fd is not None
        os.write(self.fd, struct.pack("llHHi", 0, 0, EV_KEY, code, val))
        os.write(self.fd, struct.pack("llHHi", 0, 0, EV_SYN, 0, 0))
        if self.delay > 0:
            time.sleep(self.delay)

    def __exit__(self, *_: Any) -> None:
        if self.fd is None:
            return
        try:
            time.sleep(0.1)
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        finally:
            os.close(self.fd)
            self.fd = None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kbd.py",
        description="Send guarded US-layout text or key combos via a temporary uinput keyboard.",
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--class",
        dest="window_class",
        default=None,
        help="Regex that active window class must match (case-insensitive).",
    )
    common.add_argument(
        "--address",
        default=None,
        help="Exact Hyprland window address (e.g. 0x...) that must be focused.",
    )
    common.add_argument(
        "--allow-browser",
        action="store_true",
        help="Override refusal of browser windows (prefer office-browser instead).",
    )
    common.add_argument(
        "--check-every",
        type=int,
        default=4,
        help="Recheck active window focus every N characters or combos (default: 4).",
    )

    sub = parser.add_subparsers(dest="mode", required=True)
    p_type = sub.add_parser("type", parents=[common], help="Type literal US-layout text.")
    p_type.add_argument("text", help="Text to type.")

    p_key = sub.add_parser("key", parents=[common], help="Send one or more key combos (e.g. ctrl+a enter).")
    p_key.add_argument("specs", nargs="+", help="Key combos (space-separated or multiple args).")

    return parser


def main(
    argv: list[str] | None = None,
    *,
    get_active_window: Callable[[], dict[str, Any]] = get_active_window_hyprctl,
    device_factory: Callable[[], Any] = Kbd,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.window_class and not args.address:
        print(
            "kbd.py requires --class REGEX or --address ADDR naming the target window.",
            file=sys.stderr,
        )
        return 2

    if args.window_class is not None:
        try:
            re.compile(args.window_class)
        except re.error as exc:
            print(f"invalid --class regex {args.window_class!r}: {exc}", file=sys.stderr)
            return 2

    if args.check_every < 1:
        print("--check-every must be >= 1", file=sys.stderr)
        return 2

    try:
        steps = plan_type(args.text) if args.mode == "type" else plan_keys(args.specs)
    except ValueError as exc:
        print(f"invalid input: {exc}", file=sys.stderr)
        return 2

    target = TargetSpec(
        class_regex=args.window_class,
        address=args.address,
        allow_browser=args.allow_browser,
    )

    # Preflight before opening /dev/uinput or waiting on device warmup.
    try:
        check_focus(get_active_window(), target, sent=0, total=len(steps))
    except KbdError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:
        with device_factory() as dev:
            execute_plan(
                steps,
                device=dev,
                get_active_window=get_active_window,
                target=target,
                check_every=args.check_every,
            )
    except KbdError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
