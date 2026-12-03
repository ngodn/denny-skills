#!/usr/bin/env python3
"""What the lanes cost: the account's usage windows and each Claude lane's session size.

usage: lane_usage.py [<root>...] [--json] [--line] [--fresh-above TOKENS] [--fresh-above-haiku TOKENS] [--days N]
       lane_usage.py [<root>...] --check FIVE_HOUR WEEK     exit 1 when either window is at or over its fraction
       lane_usage.py --context <run folder>                 print one run's session size in tokens

Two numbers decide how long a set of lanes lasts.

The usage windows (five hours, seven days) are shared by every Claude Code session of the account. They come
from the newest `rate_limit_event` in any lane's `events.jsonl`, or from `~/.claude.json` when that copy is
newer (`$CLAUDE_CONFIG_DIR/.claude.json` for a session on another account). A fraction of 1.0 stops every lane and the lead in the same minute.

The session size is what a lane re-reads on every request: the input, cache-read and cache-write tokens of its
last assistant message. `run $` is what the newest run cost at list price. `wake` is the cache the first request of the run had to write again, which is what a
wake costs after the cache has expired. A lane above --fresh-above (default 250000) is cheaper to restart
fresh from its handoff file than to resume (lane_handoff.sh); a Haiku lane above --fresh-above-haiku (default
90000), since Haiku 5.5 bills a request over 100K prompt tokens at five times its rate.

<root> defaults to the current folder; lanes are read from <root>/work/agents/<lane>-<stamp>/.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

STAMP = re.compile(r"^(?P<lane>.+)-\d{8}-\d{6}$")


def events(run, tail_bytes=None):
    """Parsed JSON lines of a run's event stream; tail_bytes reads only the end of a large file."""
    path = Path(run) / "events.jsonl"
    try:
        with open(path, "rb") as f:
            if tail_bytes:
                f.seek(0, 2)
                pos = max(0, f.tell() - tail_bytes)
                f.seek(pos)
                if pos > 0:
                    f.readline()
            for raw in f:
                try:
                    yield json.loads(raw)
                except ValueError:
                    continue
    except OSError:
        return


def size(usage):
    return sum(int(usage.get(k) or 0) for k in
               ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))


def run_facts(run):
    """Session size, wake cost, turn cost and the newest usage windows of one run."""
    first = last = None
    cost = None
    windows = None
    for ev in events(run):
        kind = ev.get("type")
        if kind == "assistant":
            usage = (ev.get("message") or {}).get("usage") or {}
            if usage:
                first = first or usage
                last = usage
        elif kind == "result":
            cost = ev.get("total_cost_usd", cost)
        elif kind == "rate_limit_event":
            info = ev.get("rate_limit_info") or {}
            windows = info.get("unifiedWindows") or windows
    return {
        "context": size(last) if last else None,
        "wake": int(first.get("cache_creation_input_tokens") or 0) if first else None,
        "cost": cost,
        "windows": windows,
    }


def lanes(root, days):
    """{lane: newest run folder with an event stream} under <root>/work/agents, runs of the last `days` only."""
    out, oldest = {}, time.time() - days * 86400
    for run in sorted((Path(root) / "work" / "agents").glob("*")):
        m = STAMP.match(run.name)
        if m and run.is_dir() and (run / "events.jsonl").exists():
            out[m.group("lane")] = run
    return {lane: run for lane, run in out.items() if (run / "events.jsonl").stat().st_mtime >= oldest}


def running(lane, run):
    try:
        units = subprocess.run(["systemctl", "--user", "list-units", f"lane-{lane}-*", "--no-legend", "--plain"],
                               capture_output=True, text=True, timeout=10).stdout
        if "running" in units:
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        pid = int((run / "pid.txt").read_text().strip())
        return Path(f"/proc/{pid}").exists()
    except (OSError, ValueError):
        return False


def local(iso):
    """An ISO time as local weekday and time, like the stream's own reset times."""
    try:
        from datetime import datetime
        return datetime.fromisoformat(iso).astimezone().strftime("%a %H:%M")
    except (TypeError, ValueError):
        return iso


def cached_windows():
    """The copy Claude Code keeps in ~/.claude.json: percent values and ISO reset times."""
    try:
        # A session on another account runs with CLAUDE_CONFIG_DIR set and keeps its copy there.
        home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home())
        data = json.loads((home / ".claude.json").read_text())["cachedUsageUtilization"]
        util = data["utilization"]
        out = {}
        for key in ("five_hour", "seven_day"):
            part = util.get(key) or {}
            if part.get("utilization") is not None:
                out[key] = {"utilization": float(part["utilization"]) / 100.0, "resets": local(part.get("resets_at"))}
        return out, float(data.get("fetchedAtMs", 0)) / 1000.0
    except (OSError, ValueError, KeyError, TypeError):
        return {}, 0.0


def account(runs):
    """The newest usage windows from any lane's stream, or ~/.claude.json when that is newer."""
    best, seen = {}, 0.0
    for run in runs:
        try:
            at = (run / "events.jsonl").stat().st_mtime
        except OSError:
            continue
        if at <= seen:
            continue
        windows = None
        for ev in events(run, tail_bytes=400000):
            if ev.get("type") == "rate_limit_event":
                windows = (ev.get("rate_limit_info") or {}).get("unifiedWindows") or windows
        if windows:
            best, seen = {}, at
            for key in ("five_hour", "seven_day"):
                part = windows.get(key) or {}
                if part.get("utilization") is not None:
                    resets = part.get("resetsAt")
                    best[key] = {"utilization": float(part["utilization"]),
                                 "resets": time.strftime("%a %H:%M", time.localtime(resets)) if resets else None}
    cached, at = cached_windows()
    if cached and at > seen:
        return cached, at
    return best, seen


def pct(value):
    return "?" if value is None else f"{round(value * 100)}%"


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("roots", nargs="*", default=["."])
    p.add_argument("--json", action="store_true")
    p.add_argument("--line", action="store_true", help="one line, for a watcher's heartbeat")
    p.add_argument("--fresh-above", type=int, default=250000)
    p.add_argument("--fresh-above-haiku", type=int, default=90000,
                   help="threshold for Haiku lanes, which pay five times the rate once a prompt passes 100K tokens")
    p.add_argument("--days", type=float, default=7.0, help="leave out lanes whose newest run is older")
    p.add_argument("--check", nargs=2, type=float, metavar=("FIVE_HOUR", "WEEK"))
    p.add_argument("--context", metavar="RUN")
    a = p.parse_args()

    if a.context:
        print(run_facts(a.context)["context"] or 0)
        return 0

    rows = []
    for root in a.roots:
        for lane, run in sorted(lanes(root, a.days).items()):
            facts = run_facts(run)
            rows.append({"lane": lane, "run": str(run), "running": running(lane, run),
                         "model": (run / "model.txt").read_text().strip() if (run / "model.txt").exists() else "",
                         **{k: facts[k] for k in ("context", "wake", "cost")}})
    windows, at = account([Path(r["run"]) for r in rows])
    five = (windows.get("five_hour") or {}).get("utilization")
    week = (windows.get("seven_day") or {}).get("utilization")

    if a.check:
        over = [name for name, value, limit in (("five-hour", five, a.check[0]), ("week", week, a.check[1]))
                if value is not None and value >= limit]
        if over:
            print(f"usage too high: {', '.join(over)} (five-hour {pct(five)}, week {pct(week)})")
            return 1
        print(f"usage ok (five-hour {pct(five)}, week {pct(week)})")
        return 0
    if a.json:
        print(json.dumps({"windows": windows, "read_at": at, "lanes": rows}, indent=1))
        return 0
    age = f", read {round((time.time() - at) / 60)} min ago" if at else ""
    head = (f"five-hour {pct(five)} (resets {(windows.get('five_hour') or {}).get('resets') or '?'}), "
            f"week {pct(week)} (resets {(windows.get('seven_day') or {}).get('resets') or '?'}){age}")
    def limit(r):
        return a.fresh_above_haiku if r["model"].split()[:1] and "haiku" in r["model"].split()[0] else a.fresh_above

    big = [r["lane"] for r in rows if (r["context"] or 0) > limit(r)]
    if a.line:
        print(head + (f"; restart fresh: {' '.join(big)}" if big else ""))
        return 0
    print(head)
    for r in rows:
        mark = "running" if r["running"] else "stopped"
        ctx = "?" if r["context"] is None else f"{r['context'] // 1000}k"
        wake = "?" if r["wake"] is None else f"{r['wake'] // 1000}k"
        cost = "" if r["cost"] is None else f"  run ${r['cost']:.2f}"
        flag = "  <- restart fresh from its handoff" if (r["context"] or 0) > limit(r) else ""
        print(f"  {r['lane']:<28} {mark:<8} {r['model']:<12} session {ctx:>6}  wake {wake:>6}{cost}{flag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
