#!/usr/bin/env python3
"""Move the pointer with Hyprland and click or scroll through a temporary uinput mouse.

  pointer.py move X Y
  pointer.py click X Y [--button left|right|middle] [--double] [--class REGEX]
  pointer.py scroll X Y AMOUNT [--class REGEX]        (negative scrolls down)

X and Y are global layout pixels (see `win.py point` or `hyprctl monitors`), not screenshot pixels.
Needs write access to /dev/uinput; no extra packages.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import struct
import subprocess
import sys
import time
from typing import Any, Callable

UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
UI_DEV_CREATE, UI_DEV_DESTROY = 0x5501, 0x5502
EV_SYN, EV_KEY, EV_REL = 0, 1, 2
REL_X, REL_Y, REL_WHEEL = 0, 1, 8
BUTTONS = {"left": 0x110, "right": 0x111, "middle": 0x112}


def move(x: int, y: int) -> None:
    # Hyprland 0.56+ takes Lua dispatchers; older builds take the plain form.
    out = ""
    for cmd in ([f"hl.dsp.cursor.move({{x={x},y={y}}})"], ["movecursor", str(x), str(y)]):
        out = subprocess.run(["hyprctl", "dispatch", *cmd], capture_output=True, text=True).stdout
        if out.strip() == "ok":
            pos = subprocess.run(["hyprctl", "cursorpos"], capture_output=True, text=True).stdout.strip()
            if pos == f"{x}, {y}":
                return
    sys.exit(f"cursor did not reach {x},{y} (last hyprctl output: {out.strip()!r})")


def _hyprctl_json(subcmd: str) -> list[dict[str, Any]]:
    proc = subprocess.run(["hyprctl", subcmd, "-j"], capture_output=True, text=True)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"hyprctl {subcmd} -j failed: {err}")
    data = json.loads(proc.stdout or "[]")
    return data if isinstance(data, list) else []


def fetch_clients_and_monitors() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    return _hyprctl_json("clients"), _hyprctl_json("monitors")


def window_at_point(
    x: int,
    y: int,
    clients: list[dict[str, Any]],
    monitors: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Return the topmost visible Hyprland client covering global layout point (x, y)."""
    visible_ws: set[int] = set()
    special_ws: set[int] = set()
    for mon in monitors:
        if not isinstance(mon, dict) or mon.get("disabled"):
            continue
        aws = mon.get("activeWorkspace")
        if isinstance(aws, dict) and isinstance(aws.get("id"), int):
            visible_ws.add(aws["id"])
        sws = mon.get("specialWorkspace")
        if isinstance(sws, dict) and isinstance(sws.get("id"), int) and sws["id"] != 0:
            visible_ws.add(sws["id"])
            special_ws.add(sws["id"])

    hits: list[tuple[tuple[int, int, int, int, int], dict[str, Any]]] = []
    for client in clients:
        if not isinstance(client, dict):
            continue
        if not client.get("mapped", True) or client.get("hidden", False):
            continue
        ws = client.get("workspace")
        ws_id = ws.get("id") if isinstance(ws, dict) else None
        if not isinstance(ws_id, int) or ws_id not in visible_ws:
            continue
        at = client.get("at")
        size = client.get("size")
        if not (isinstance(at, list) and len(at) == 2 and isinstance(size, list) and len(size) == 2):
            continue
        wx, wy = int(at[0]), int(at[1])
        ww, wh = int(size[0]), int(size[1])
        if ww <= 0 or wh <= 0:
            continue
        if not (wx <= x < wx + ww and wy <= y < wy + wh):
            continue
        # Higher priority (smaller key) wins: special workspace, fullscreen, pinned, floating, focusHistoryID.
        is_special = 0 if ws_id in special_ws else 1
        is_fullscreen = 0 if client.get("fullscreen", 0) else 1
        is_pinned = 0 if client.get("pinned", False) else 1
        is_floating = 0 if client.get("floating", False) else 1
        fh = client.get("focusHistoryID")
        fh_key = int(fh) if isinstance(fh, int) and fh >= 0 else 10**9
        hits.append(((is_special, is_fullscreen, is_pinned, is_floating, fh_key), client))

    if not hits:
        return None
    hits.sort(key=lambda item: item[0])
    return hits[0][1]


def verify_target_class(
    x: int,
    y: int,
    class_regex: str,
    clients: list[dict[str, Any]],
    monitors: list[dict[str, Any]],
) -> dict[str, Any]:
    win = window_at_point(x, y, clients, monitors)
    if win is None:
        raise ValueError(f"no visible window under cursor at {x},{y} (expected --class {class_regex!r})")
    win_class = str(win.get("class") or "")
    if not re.search(class_regex, win_class, re.IGNORECASE):
        raise ValueError(
            f"window under cursor at {x},{y} is {win_class!r} (address {win.get('address')!r}), "
            f"does not match --class {class_regex!r}; click aborted"
        )
    return win


class Mouse:
    def __enter__(self) -> Mouse:
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        for bit, code in [(UI_SET_EVBIT, EV_KEY), (UI_SET_EVBIT, EV_REL)]:
            fcntl.ioctl(self.fd, bit, code)
        for b in BUTTONS.values():
            fcntl.ioctl(self.fd, UI_SET_KEYBIT, b)
        for r in (REL_X, REL_Y, REL_WHEEL):
            fcntl.ioctl(self.fd, UI_SET_RELBIT, r)
        # struct uinput_user_dev: name[80], input_id, ff_effects_max, abs arrays
        os.write(self.fd, b"agent-pointer".ljust(80, b"\0") + struct.pack("HHHHi", 3, 1, 1, 1, 0) + b"\0" * (4 * 64 * 4))
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        time.sleep(0.6)  # the compositor needs a moment to pick up the new device
        return self

    def ev(self, t: int, c: int, v: int) -> None:
        os.write(self.fd, struct.pack("llHHi", 0, 0, t, c, v))
        if t != EV_SYN:
            os.write(self.fd, struct.pack("llHHi", 0, 0, EV_SYN, 0, 0))

    def __exit__(self, *_: Any) -> None:
        time.sleep(0.2)
        fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        os.close(self.fd)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["move", "click", "scroll"])
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p.add_argument("amount", type=int, nargs="?", default=0)
    p.add_argument("--button", choices=BUTTONS, default="left")
    p.add_argument("--double", action="store_true")
    p.add_argument(
        "--class",
        dest="window_class",
        default=None,
        help="After moving, require the visible window under the cursor to match this regex before clicking.",
    )
    return p


def main(
    argv: list[str] | None = None,
    *,
    mover: Callable[[int, int], None] = move,
    state_loader: Callable[[], tuple[list[dict[str, Any]], list[dict[str, Any]]]] = fetch_clients_and_monitors,
    mouse_factory: Callable[[], Any] = Mouse,
) -> int:
    a = build_parser().parse_args(argv)
    if a.window_class is not None:
        try:
            re.compile(a.window_class)
        except re.error as exc:
            print(f"invalid --class regex {a.window_class!r}: {exc}", file=sys.stderr)
            return 2

    mover(a.x, a.y)
    if a.action == "move":
        return 0

    if a.window_class is not None:
        try:
            clients, monitors = state_loader()
            verify_target_class(a.x, a.y, a.window_class, clients, monitors)
        except (ValueError, RuntimeError) as exc:
            print(str(exc), file=sys.stderr)
            return 1

    with mouse_factory() as m:
        if a.action == "scroll":
            for _ in range(abs(a.amount)):
                m.ev(EV_REL, REL_WHEEL, 1 if a.amount > 0 else -1)
                time.sleep(0.03)
            return 0
        for _ in range(2 if a.double else 1):
            m.ev(EV_KEY, BUTTONS[a.button], 1)
            time.sleep(0.05)
            m.ev(EV_KEY, BUTTONS[a.button], 0)
            time.sleep(0.08)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
