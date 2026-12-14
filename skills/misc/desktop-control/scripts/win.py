#!/usr/bin/env python3
"""Read-only Hyprland window helper: list windows, capture one window, map shot pixels to layout coords.

Usage:
  win.py list [--class RE] [--title RE] [--json]
  win.py shot OUT.png (--class RE | --address ADDR) [--title RE] [--json]
  win.py point (--class RE | --address ADDR) [--title RE] PX PY --shot OUT.png [--json]

Stdlib only; run with `python3 -I`. Never switches workspaces or focus.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SCRIPT_DIR = Path(__file__).resolve().parent


class WinError(Exception):
    """Raised when window lookup, visibility check, or PNG parsing fails."""


def normalize_address(addr: str) -> str:
    raw = addr.strip().lower()
    if raw.startswith("0x"):
        raw = raw[2:]
    return raw.lstrip("0") or "0"


def read_png_size(path: Path) -> tuple[int, int]:
    """Read (width, height) from a PNG file's IHDR chunk using stdlib only."""
    try:
        header = path.read_bytes()[:24]
    except OSError as exc:
        raise WinError(f"cannot read PNG {path}: {exc}") from exc
    if len(header) < 24 or header[:8] != PNG_SIGNATURE or header[12:16] != b"IHDR":
        raise WinError(f"not a valid PNG file: {path}")
    width, height = struct.unpack(">II", header[16:24])
    if width <= 0 or height <= 0:
        raise WinError(f"invalid PNG dimensions {width}x{height} in {path}")
    return width, height


def _run_hyprctl_json(subcmd: str) -> Any:
    proc = subprocess.run(["hyprctl", subcmd, "-j"], capture_output=True, text=True)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        raise WinError(f"hyprctl {subcmd} -j failed: {err}")
    try:
        return json.loads(proc.stdout or "null")
    except json.JSONDecodeError as exc:
        raise WinError(f"invalid JSON from hyprctl {subcmd} -j: {exc}") from exc


def fetch_hyprland_state() -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    clients = _run_hyprctl_json("clients") or []
    monitors = _run_hyprctl_json("monitors") or []
    active = _run_hyprctl_json("activewindow") or {}
    return (
        clients if isinstance(clients, list) else [],
        monitors if isinstance(monitors, list) else [],
        active if isinstance(active, dict) else {},
    )


def build_window_records(
    clients: list[dict[str, Any]],
    monitors: list[dict[str, Any]],
    active_window: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    mon_by_id: dict[int, dict[str, Any]] = {}
    visible_ws_ids: set[int] = set()
    for mon in monitors:
        if not isinstance(mon, dict):
            continue
        mon_id = mon.get("id")
        if isinstance(mon_id, int):
            mon_by_id[mon_id] = mon
        if mon.get("disabled"):
            continue
        active_ws = mon.get("activeWorkspace")
        if isinstance(active_ws, dict) and isinstance(active_ws.get("id"), int):
            visible_ws_ids.add(active_ws["id"])
        special_ws = mon.get("specialWorkspace")
        if isinstance(special_ws, dict):
            sid = special_ws.get("id")
            if isinstance(sid, int) and sid != 0:
                visible_ws_ids.add(sid)

    focused_addr = ""
    if isinstance(active_window, dict) and active_window.get("address"):
        focused_addr = normalize_address(str(active_window["address"]))

    records: list[dict[str, Any]] = []
    for client in clients:
        if not isinstance(client, dict):
            continue
        ws = client.get("workspace") if isinstance(client.get("workspace"), dict) else {}
        ws_id = ws.get("id")
        ws_name = str(ws.get("name") or (ws_id if ws_id is not None else ""))
        mon_id = client.get("monitor")
        mon = mon_by_id.get(mon_id) if isinstance(mon_id, int) else None
        mon_name = str(mon.get("name")) if mon and mon.get("name") else str(mon_id if mon_id is not None else "")
        mon_active_ws = ""
        if mon and isinstance(mon.get("activeWorkspace"), dict):
            mon_active_ws = str(mon["activeWorkspace"].get("name") or mon["activeWorkspace"].get("id") or "")

        mapped = bool(client.get("mapped", True))
        hidden = bool(client.get("hidden", False))
        # Hyprland reports client.visible=True even on inactive workspaces; cross-check monitors.
        ws_visible = mapped and (not hidden) and isinstance(ws_id, int) and (ws_id in visible_ws_ids)

        addr = str(client.get("address") or "")
        at = client.get("at") if isinstance(client.get("at"), list) and len(client.get("at")) == 2 else [0, 0]
        size = client.get("size") if isinstance(client.get("size"), list) and len(client.get("size")) == 2 else [0, 0]

        records.append(
            {
                "class": str(client.get("class") or ""),
                "title": str(client.get("title") or ""),
                "address": addr,
                "workspace": {"id": ws_id, "name": ws_name},
                "workspace_visible": ws_visible,
                "monitor": mon_name,
                "monitor_id": mon_id,
                "monitor_active_workspace": mon_active_ws,
                "at": [int(at[0]), int(at[1])],
                "size": [int(size[0]), int(size[1])],
                "focused": bool(focused_addr and addr and normalize_address(addr) == focused_addr),
            }
        )
    return records


def filter_windows(
    records: list[dict[str, Any]],
    *,
    class_re: str | None = None,
    title_re: str | None = None,
    address: str | None = None,
) -> list[dict[str, Any]]:
    c_pat = re.compile(class_re, re.IGNORECASE) if class_re is not None else None
    t_pat = re.compile(title_re, re.IGNORECASE) if title_re is not None else None
    target_addr = normalize_address(address) if address is not None else None

    matched: list[dict[str, Any]] = []
    for rec in records:
        if target_addr is not None:
            if not rec["address"] or normalize_address(rec["address"]) != target_addr:
                continue
        if c_pat is not None and not c_pat.search(rec["class"]):
            continue
        if t_pat is not None and not t_pat.search(rec["title"]):
            continue
        matched.append(rec)
    return matched


def select_single_window(
    records: list[dict[str, Any]],
    *,
    class_re: str | None = None,
    title_re: str | None = None,
    address: str | None = None,
) -> dict[str, Any]:
    if not class_re and not address:
        raise WinError("specify --class REGEX or --address ADDR")
    matches = filter_windows(records, class_re=class_re, title_re=title_re, address=address)
    if not matches:
        raise WinError("no window matches the given selector")
    if len(matches) > 1:
        lines = ["multiple windows match; narrow with --address or --title:"]
        for m in matches:
            vis = "visible" if m["workspace_visible"] else "hidden-ws"
            lines.append(
                f"  {m['address']}  {m['class']}  ws={m['workspace']['name']}({vis})  {m['title']}"
            )
        raise WinError("\n".join(lines))
    return matches[0]


def ensure_capturable(win: dict[str, Any]) -> None:
    if not win["workspace_visible"]:
        ws_name = win["workspace"]["name"] or str(win["workspace"]["id"])
        active_note = (
            f" (monitor {win['monitor']} is showing workspace {win['monitor_active_workspace']})"
            if win.get("monitor_active_workspace")
            else ""
        )
        raise WinError(
            f"window {win['address']} ({win['class']}) is on hidden workspace {ws_name}{active_note}; "
            "grim cannot capture windows on inactive workspaces (win.py is read-only and will not switch workspaces)"
        )
    w, h = win["size"]
    if w <= 0 or h <= 0:
        raise WinError(f"window {win['address']} ({win['class']}) has non-positive size {w}x{h}")


def shot_geometry(win: dict[str, Any]) -> str:
    x, y = win["at"]
    w, h = win["size"]
    return f"{x},{y} {w}x{h}"


def shot_metrics(win: dict[str, Any], image_size: tuple[int, int]) -> dict[str, Any]:
    x, y = win["at"]
    w, h = win["size"]
    img_w, img_h = image_size
    return {
        "address": win["address"],
        "class": win["class"],
        "origin": [x, y],
        "layout_size": [w, h],
        "image_size": [img_w, img_h],
        "px_to_layout_x": w / img_w,
        "px_to_layout_y": h / img_h,
    }


def map_shot_point(
    win: dict[str, Any],
    image_size: tuple[int, int],
    px: float,
    py: float,
) -> tuple[int, int]:
    img_w, img_h = image_size
    if px < 0 or py < 0 or px > img_w or py > img_h:
        raise WinError(
            f"pixel ({px}, {py}) is outside screenshot bounds {img_w}x{img_h}"
        )
    x, y = win["at"]
    w, h = win["size"]
    layout_x = round(x + px * (w / img_w))
    layout_y = round(y + py * (h / img_h))
    return layout_x, layout_y


def run_shot_sh(out_path: Path, geometry: str) -> str:
    shot_sh = SCRIPT_DIR / "shot.sh"
    proc = subprocess.run(
        ["bash", str(shot_sh), str(out_path), "-g", geometry],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        raise WinError(f"shot.sh failed: {err}")
    return proc.stdout.strip()


def cmd_list(
    args: argparse.Namespace,
    *,
    state_loader: Callable[[], tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]],
) -> int:
    clients, monitors, active = state_loader()
    records = build_window_records(clients, monitors, active)
    filtered = filter_windows(records, class_re=args.window_class, title_re=args.title)
    if args.json:
        print(json.dumps(filtered, indent=2))
        return 0
    if not filtered:
        print("No matching windows.")
        return 0
    rows = [("F", "CLASS", "ADDRESS", "WS", "MON", "AT", "SIZE", "TITLE")]
    for r in filtered:
        ws_label = r["workspace"]["name"] or str(r["workspace"]["id"])
        if not r["workspace_visible"]:
            ws_label += "(hidden)"
        rows.append(
            (
                "*" if r["focused"] else " ",
                r["class"] or "-",
                r["address"] or "-",
                ws_label,
                r["monitor"] or "-",
                f"{r['at'][0]},{r['at'][1]}",
                f"{r['size'][0]}x{r['size'][1]}",
                r["title"],
            )
        )
    widths = [max(len(row[i]) for row in rows) for i in range(7)]
    for row in rows:
        prefix = "  ".join(f"{row[i]:<{widths[i]}}" for i in range(7))
        print(f"{prefix}  {row[7]}")
    return 0


def cmd_shot(
    args: argparse.Namespace,
    *,
    state_loader: Callable[[], tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]],
    shot_runner: Callable[[Path, str], str],
) -> int:
    clients, monitors, active = state_loader()
    records = build_window_records(clients, monitors, active)
    win = select_single_window(
        records,
        class_re=args.window_class,
        title_re=args.title,
        address=args.address,
    )
    ensure_capturable(win)
    out_path = Path(args.out)
    geom = shot_geometry(win)
    shot_out = shot_runner(out_path, geom)
    img_size = read_png_size(out_path)
    metrics = shot_metrics(win, img_size)
    metrics["shot"] = str(out_path)
    metrics["shot_info"] = shot_out

    if args.json:
        print(json.dumps(metrics, indent=2))
        return 0

    print(f"shot: {shot_out or out_path}")
    print(f"window: {win['address']} ({win['class']})")
    print(f"origin: {metrics['origin'][0]},{metrics['origin'][1]}")
    print(f"layout_size: {metrics['layout_size'][0]}x{metrics['layout_size'][1]}")
    print(f"image_size: {metrics['image_size'][0]}x{metrics['image_size'][1]}")
    print(
        f"px_to_layout: {metrics['px_to_layout_x']:.6f} "
        f"(x={metrics['px_to_layout_x']:.6f}, y={metrics['px_to_layout_y']:.6f})"
    )
    return 0


def cmd_point(
    args: argparse.Namespace,
    *,
    state_loader: Callable[[], tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]],
) -> int:
    clients, monitors, active = state_loader()
    records = build_window_records(clients, monitors, active)
    win = select_single_window(
        records,
        class_re=args.window_class,
        title_re=args.title,
        address=args.address,
    )
    img_size = read_png_size(Path(args.shot))
    lx, ly = map_shot_point(win, img_size, args.px, args.py)
    if args.json:
        metrics = shot_metrics(win, img_size)
        metrics.update({"px": args.px, "py": args.py, "x": lx, "y": ly})
        print(json.dumps(metrics, indent=2))
        return 0
    print(f"{lx} {ly}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="win.py",
        description="Read-only Hyprland window lister, single-window screenshotter, and coordinate mapper.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List Hyprland windows.")
    p_list.add_argument("--class", dest="window_class", default=None, help="Filter by class regex.")
    p_list.add_argument("--title", default=None, help="Filter by title regex.")
    p_list.add_argument("--json", action="store_true", help="Output JSON.")

    p_shot = sub.add_parser("shot", help="Capture one visible window via shot.sh -g.")
    p_shot.add_argument("out", help="Output PNG path.")
    p_shot.add_argument("--class", dest="window_class", default=None, help="Match window class regex.")
    p_shot.add_argument("--address", default=None, help="Match exact window address.")
    p_shot.add_argument("--title", default=None, help="Optional title regex tie-breaker.")
    p_shot.add_argument("--json", action="store_true", help="Output JSON.")

    p_point = sub.add_parser("point", help="Convert screenshot pixel (PX, PY) to global layout coordinates.")
    p_point.add_argument("px", type=float, help="X pixel inside the window screenshot.")
    p_point.add_argument("py", type=float, help="Y pixel inside the window screenshot.")
    p_point.add_argument("--shot", required=True, help="Path to the window PNG from `win.py shot`.")
    p_point.add_argument("--class", dest="window_class", default=None, help="Match window class regex.")
    p_point.add_argument("--address", default=None, help="Match exact window address.")
    p_point.add_argument("--title", default=None, help="Optional title regex tie-breaker.")
    p_point.add_argument("--json", action="store_true", help="Output JSON.")

    return parser


def main(
    argv: list[str] | None = None,
    *,
    state_loader: Callable[[], tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]] = fetch_hyprland_state,
    shot_runner: Callable[[Path, str], str] = run_shot_sh,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            return cmd_list(args, state_loader=state_loader)
        if args.command == "shot":
            return cmd_shot(args, state_loader=state_loader, shot_runner=shot_runner)
        return cmd_point(args, state_loader=state_loader)
    except (WinError, re.error) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
