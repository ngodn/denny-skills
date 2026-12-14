#!/usr/bin/env python3
"""Inspect Google Chrome Stable profiles, debugging readiness, and launch commands.

Stdlib only; run with `python3 -I`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable


MACOS_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
WINDOWS_CHROME_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)
_EXCLUDED_PROC_TOKENS = (
    "chromium",
    "crashpad",
    "chrome-devtools-mcp",
    "chromedriver",
    "playwright",
    "electron",
)
_SAFE_WORKSPACE_RE = re.compile(r"^[A-Za-z0-9:_-]+$")


def default_config_dir(
    platform: str | None = None,
    env: dict[str, str] | None = None,
    home: Path | None = None,
) -> Path:
    plat = platform or sys.platform
    environ = env if env is not None else os.environ
    home_dir = home if home is not None else Path.home()

    override = environ.get("CHROME_CONFIG_DIR")
    if override:
        return Path(override)

    if plat == "darwin":
        return home_dir / "Library" / "Application Support" / "Google" / "Chrome"
    if plat.startswith("win"):
        local_app = environ.get("LOCALAPPDATA")
        base = Path(local_app) if local_app else home_dir / "AppData" / "Local"
        return base / "Google" / "Chrome" / "User Data"
    xdg = environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else home_dir / ".config"
    return base / "google-chrome"


def _profile_sort_key(directory: str) -> tuple[int, int, str]:
    if directory == "Default":
        return (0, 0, "")
    match = re.fullmatch(r"Profile (\d+)", directory)
    if match:
        return (1, int(match.group(1)), directory)
    return (2, 0, directory.lower())


def load_profiles(config_dir: Path) -> list[dict[str, Any]]:
    local_state = config_dir / "Local State"
    if not local_state.is_file():
        raise FileNotFoundError(f"Chrome Local State not found: {local_state}")
    try:
        data = json.loads(local_state.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {local_state}: {exc}") from exc

    profile_section = data.get("profile")
    if not isinstance(profile_section, dict):
        return []
    info_cache = profile_section.get("info_cache")
    if not isinstance(info_cache, dict):
        return []

    last_used = profile_section.get("last_used")
    raw_last_active = profile_section.get("last_active_profiles")
    last_active_set: set[str] = set()
    if isinstance(last_used, str) and last_used:
        last_active_set.add(last_used)
    if isinstance(raw_last_active, list):
        for item in raw_last_active:
            if isinstance(item, str) and item:
                last_active_set.add(item)

    profiles: list[dict[str, Any]] = []
    for directory in sorted(info_cache.keys(), key=_profile_sort_key):
        entry = info_cache.get(directory)
        if not isinstance(entry, dict):
            continue
        display_name = (
            entry.get("name")
            or entry.get("shortcut_name")
            or entry.get("gaia_name")
            or ""
        )
        email = entry.get("user_name") or ""
        profiles.append(
            {
                "directory": directory,
                "display_name": str(display_name),
                "email": str(email),
                "last_active": directory in last_active_set,
            }
        )
    return profiles


def find_profile(profiles: list[dict[str, Any]], query: str) -> dict[str, Any] | None:
    needle = query.strip().lower()
    if not needle:
        return None
    for prof in profiles:
        if prof["directory"].lower() == needle:
            return prof
    email_matches = [p for p in profiles if p["email"] and p["email"].lower() == needle]
    if len(email_matches) == 1:
        return email_matches[0]
    if len(email_matches) > 1:
        dirs = ", ".join(p["directory"] for p in email_matches)
        raise ValueError(f"Multiple profiles match {query!r}: {dirs}")
    return None


def format_known_profiles(profiles: list[dict[str, Any]]) -> str:
    if not profiles:
        return "  (none found)"
    lines = []
    for prof in profiles:
        email = prof["email"] or "(no account)"
        name = prof["display_name"] or "-"
        active = " [last active]" if prof["last_active"] else ""
        lines.append(f"  {prof['directory']}\t{name}\t{email}{active}")
    return "\n".join(lines)


def _is_chrome_stable_argv(argv: list[str], platform: str) -> bool:
    if not argv or not argv[0]:
        return False
    # Chrome on Linux rewrites /proc/<pid>/cmdline replacing NULs with spaces
    # (SetProcessTitleFromCommandLine), leaving argv as one space-joined string.
    if platform == "darwin":
        joined = " ".join(argv)
        if any(tok in joined.lower() for tok in _EXCLUDED_PROC_TOKENS):
            return False
        if " --type=" in joined or any(a.startswith("--type=") for a in argv[1:]):
            return False
        return (
            joined == MACOS_CHROME
            or joined.startswith(MACOS_CHROME + " ")
            or argv[0].lower().endswith("/google chrome.app/contents/macos/google chrome")
        )

    if len(argv) == 1 and " " in argv[0]:
        tokens = argv[0].split()
    else:
        tokens = argv
    if not tokens:
        return False

    exe = tokens[0]
    exe_lower = exe.lower().replace("\\", "/")
    if any(tok in exe_lower for tok in _EXCLUDED_PROC_TOKENS):
        return False
    # Skip renderer/gpu/utility/zygote subprocesses; look for a browser process.
    if any(arg.startswith("--type=") for arg in tokens[1:]):
        return False

    if platform.startswith("win"):
        return exe_lower.endswith("/chrome.exe") or exe_lower == "chrome.exe"

    base = exe_lower.rsplit("/", 1)[-1]
    if base in ("google-chrome", "google-chrome-stable"):
        return True
    if base == "chrome" and "/google/chrome/" in exe_lower:
        return True
    return False


def _read_linux_proc_argvs(proc_root: Path = Path("/proc")) -> list[list[str]]:
    argvs: list[list[str]] = []
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return argvs
    for entry in entries:
        if not entry.name.isdigit():
            continue
        cmdline_path = entry / "cmdline"
        try:
            raw = cmdline_path.read_bytes()
        except OSError:
            continue
        if not raw:
            continue
        parts = [p.decode("utf-8", errors="replace") for p in raw.split(b"\0") if p]
        if parts:
            argvs.append(parts)
    return argvs


def is_chrome_stable_running(
    platform: str | None = None,
    proc_argvs: list[list[str]] | None = None,
    proc_root: Path = Path("/proc"),
) -> bool:
    plat = platform or sys.platform
    if proc_argvs is not None:
        return any(_is_chrome_stable_argv(argv, plat) for argv in proc_argvs)

    if plat.startswith("linux") and proc_root.is_dir():
        return any(_is_chrome_stable_argv(argv, plat) for argv in _read_linux_proc_argvs(proc_root))

    if plat == "darwin":
        try:
            out = subprocess.check_output(["ps", "-eo", "args="], text=True, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return False
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith(MACOS_CHROME) and "--type=" not in line:
                return True
        return False

    if plat.startswith("win"):
        try:
            out = subprocess.check_output(
                ["tasklist", "/FI", "IMAGENAME eq chrome.exe", "/FO", "CSV", "/NH"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return "chrome.exe" in out.lower()

    return False


def read_devtools_port(config_dir: Path) -> tuple[bool, int | None]:
    port_file = config_dir / "DevToolsActivePort"
    if not port_file.is_file():
        return False, None
    try:
        first_line = port_file.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
        port = int(first_line)
    except (OSError, IndexError, ValueError):
        return True, None
    if not (1 <= port <= 65535):
        return True, None
    return True, port


def _port_listening_proc_net(port: int, proc_net_paths: tuple[Path, ...]) -> bool | None:
    hex_port = f":{port:04X}"
    readable = False
    for path in proc_net_paths:
        if not path.is_file():
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        readable = True
        for line in lines[1:]:
            parts = line.split()
            if len(parts) < 4:
                continue
            local_addr, state = parts[1], parts[3]
            if state == "0A" and local_addr.upper().endswith(hex_port):
                return True
    return False if readable else None


def is_port_listening(
    port: int,
    platform: str | None = None,
    proc_net_paths: tuple[Path, ...] = (Path("/proc/net/tcp"), Path("/proc/net/tcp6")),
) -> bool:
    """Passively check whether a local TCP socket is listening on port (never connects)."""
    plat = platform or sys.platform
    if plat.startswith("linux"):
        res = _port_listening_proc_net(port, proc_net_paths)
        if res is not None:
            return res
        if shutil.which("ss"):
            try:
                out = subprocess.check_output(
                    ["ss", "-H", "-ltn", f"sport = :{port}"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                )
                return bool(out.strip())
            except (OSError, subprocess.SubprocessError):
                return False
        return False

    if plat == "darwin":
        try:
            out = subprocess.check_output(
                ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            return len(out.splitlines()) > 1
        except (OSError, subprocess.SubprocessError):
            return False

    if plat.startswith("win"):
        try:
            out = subprocess.check_output(["netstat", "-ano", "-p", "TCP"], text=True, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return False
        pattern = re.compile(rf":{port}\s+\S+\s+LISTENING\b", re.IGNORECASE)
        return any(pattern.search(line) for line in out.splitlines())

    return False


def get_status(
    config_dir: Path,
    *,
    platform: str | None = None,
    chrome_running: bool | None = None,
    port_listener: Callable[[int], bool] | None = None,
) -> dict[str, Any]:
    plat = platform or sys.platform
    running = is_chrome_stable_running(plat) if chrome_running is None else chrome_running
    file_exists, port = read_devtools_port(config_dir)
    listening = False
    if file_exists and port is not None:
        checker = port_listener or (lambda p: is_port_listening(p, plat))
        listening = bool(checker(port))

    stale = file_exists and not listening
    ready = running and listening

    if ready:
        next_step = "Ask the user before connecting, then call list_pages."
    elif not running and stale:
        port_note = f"port {port}" if port is not None else "recorded port"
        next_step = f"Start Google Chrome Stable (DevToolsActivePort is stale; nothing listens on {port_note})."
    elif not running:
        next_step = "Start Google Chrome Stable, then confirm remote debugging at chrome://inspect/#remote-debugging."
    elif stale:
        next_step = "Ask the user to toggle remote debugging on at chrome://inspect/#remote-debugging (DevToolsActivePort is stale)."
    else:
        next_step = "Ask the user to turn on remote debugging at chrome://inspect/#remote-debugging."

    return {
        "config_dir": str(config_dir),
        "chrome_running": running,
        "devtools_file": file_exists,
        "port": port,
        "port_listening": listening,
        "stale_port_file": stale,
        "ready": ready,
        "next": next_step,
    }


def _lua_escape(value: str) -> str:
    if "\n" in value or "\r" in value or "\0" in value:
        raise ValueError("Command cannot contain newlines or NUL bytes")
    return value.replace("\\", "\\\\").replace('"', '\\"')


def build_open_command(
    profile_dir: str,
    url: str = "about:blank",
    *,
    workspace: str | None = None,
    platform: str | None = None,
) -> list[str]:
    plat = platform or sys.platform
    if workspace is not None:
        if not plat.startswith("linux"):
            raise ValueError("--workspace is only supported on Linux with Hyprland")
        if not _SAFE_WORKSPACE_RE.fullmatch(workspace):
            raise ValueError(f"Invalid workspace name: {workspace!r}")

    if plat == "darwin":
        chrome_cmd = [MACOS_CHROME, f"--profile-directory={profile_dir}", url]
    elif plat.startswith("win"):
        chrome_exe = next((p for p in WINDOWS_CHROME_CANDIDATES if Path(p).is_file()), "chrome.exe")
        chrome_cmd = [chrome_exe, f"--profile-directory={profile_dir}", url]
    else:
        chrome_cmd = ["google-chrome-stable", f"--profile-directory={profile_dir}", url]

    if workspace is not None:
        shell_cmd = shlex.join(chrome_cmd)
        lua_expr = f'hl.dsp.exec_cmd("{_lua_escape(shell_cmd)}", {{ workspace = "{workspace} silent" }})'
        return ["hyprctl", "dispatch", lua_expr]
    return chrome_cmd


def cmd_list(args: argparse.Namespace) -> int:
    try:
        profiles = load_profiles(args.config_dir)
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(profiles, indent=2))
        return 0
    if not profiles:
        print(f"No profiles found in {args.config_dir / 'Local State'}")
        return 0
    rows = [
        ("DIRECTORY", "NAME", "EMAIL", "LAST_ACTIVE"),
        *[
            (
                p["directory"],
                p["display_name"] or "-",
                p["email"] or "-",
                "yes" if p["last_active"] else "no",
            )
            for p in profiles
        ],
    ]
    widths = [max(len(r[i]) for r in rows) for i in range(4)]
    for row in rows:
        print(f"{row[0]:<{widths[0]}}  {row[1]:<{widths[1]}}  {row[2]:<{widths[2]}}  {row[3]}")
    return 0


def cmd_find(args: argparse.Namespace) -> int:
    try:
        profiles = load_profiles(args.config_dir)
        found = find_profile(profiles, args.query)
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if found is None:
        print(f"No Chrome profile matches {args.query!r}. Known profiles:", file=sys.stderr)
        print(format_known_profiles(profiles), file=sys.stderr)
        return 1
    print(found["directory"])
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    st = get_status(args.config_dir)
    if args.json:
        print(json.dumps(st, indent=2))
        return 0
    chrome_label = "running" if st["chrome_running"] else "stopped"
    if st["port_listening"]:
        dbg_label = f"on (listening on port {st['port']})"
    elif st["stale_port_file"]:
        port_part = f"port {st['port']}" if st["port"] is not None else "invalid port"
        dbg_label = f"off (stale DevToolsActivePort for {port_part}, not listening)"
    else:
        dbg_label = "off (no DevToolsActivePort)"
    print(f"chrome_stable: {chrome_label}")
    print(f"remote_debugging: {dbg_label}")
    print(f"next: {st['next']}")
    return 0


def cmd_open(args: argparse.Namespace) -> int:
    try:
        profiles = load_profiles(args.config_dir)
        found = find_profile(profiles, args.profile)
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if found is None:
        print(f"No Chrome profile matches {args.profile!r}. Known profiles:", file=sys.stderr)
        print(format_known_profiles(profiles), file=sys.stderr)
        return 1

    try:
        cmd = build_open_command(found["directory"], args.url, workspace=args.workspace)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if args.dry_run:
        print(shlex.join(cmd))
        return 0

    if args.workspace is not None:
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
            print(f"hyprctl dispatch failed: {err}", file=sys.stderr)
            return proc.returncode
        print(f"Dispatched {found['directory']} on workspace {args.workspace} (silent)")
        return 0

    subprocess.Popen(
        cmd,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"Opened {found['directory']}: {args.url}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chrome_profile.py",
        description="Inspect Google Chrome Stable profiles, remote debugging status, and open a profile window.",
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=None,
        help="Override Chrome user data directory (default: OS Chrome Stable path).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--config-dir",
        type=Path,
        default=argparse.SUPPRESS,
        help="Override Chrome user data directory (default: OS Chrome Stable path).",
    )

    p_list = sub.add_parser("list", parents=[common], help="List Chrome profiles from Local State.")
    p_list.add_argument("--json", action="store_true", help="Output JSON.")
    p_list.set_defaults(func=cmd_list)

    p_find = sub.add_parser("find", parents=[common], help="Print the profile directory for an email or directory name.")
    p_find.add_argument("query", help="Account email or Chrome profile directory name.")
    p_find.set_defaults(func=cmd_find)

    p_status = sub.add_parser("status", parents=[common], help="Check Chrome Stable process and DevTools listening state.")
    p_status.add_argument("--json", action="store_true", help="Output JSON.")
    p_status.set_defaults(func=cmd_status)

    p_open = sub.add_parser("open", parents=[common], help="Open a window in the chosen Chrome profile.")
    p_open.add_argument("profile", help="Account email or Chrome profile directory name.")
    p_open.add_argument("url", nargs="?", default="about:blank", help="URL to open (default: about:blank).")
    p_open.add_argument("--workspace", default=None, help="Hyprland workspace to launch silently on (Linux).")
    p_open.add_argument("--dry-run", action="store_true", help="Print the command without running it.")
    p_open.set_defaults(func=cmd_open)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.config_dir is None:
        args.config_dir = default_config_dir()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
