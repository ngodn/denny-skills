#!/usr/bin/env python3
"""Append-only, file-locked JSONL job journal for resumable long-running jobs.

Stdlib only (Python 3.10+). Uses fcntl.flock on POSIX and msvcrt.locking on
Windows. Importable via JobJournal or callable as a CLI:
  journal.py start|record|finish|status|resume-point <journal.jsonl> ...
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None  # type: ignore[assignment]

try:
    import msvcrt
except ImportError:  # POSIX
    msvcrt = None  # type: ignore[assignment]

VALID_STEP_STATUSES = ("ok", "failed", "skipped")
VALID_FINISH_STATUSES = ("finished", "aborted", "failed")


class JournalStateError(RuntimeError):
    """Raised on an invalid job lifecycle transition."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


@contextlib.contextmanager
def _locked_open(path: Path, mode: str, *, exclusive: bool) -> Iterator[Any]:
    """Open path and hold a cross-platform advisory file lock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Use binary mode so seeking to byte 0 and inspecting trailing '\n' is exact.
    fh = path.open(mode)
    locked = False
    try:
        if fcntl is not None:
            lock_op = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
            fcntl.flock(fh.fileno(), lock_op)
            locked = True
        elif msvcrt is not None:
            # Windows msvcrt.locking locks byte range from current offset.
            deadline = time.monotonic() + 30.0
            while True:
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.01)
        yield fh
    finally:
        try:
            if locked:
                if fcntl is not None:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                elif msvcrt is not None:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            fh.close()


def _read_lines_locked(fh: Any) -> tuple[list[dict[str, Any]], int]:
    fh.seek(0)
    records: list[dict[str, Any]] = []
    corrupt = 0
    for raw in fh.read().splitlines():
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            corrupt += 1
            continue
        if not isinstance(obj, dict) or "type" not in obj:
            corrupt += 1
            continue
        records.append(obj)
    return records, corrupt


def _append_record_locked(fh: Any, record: dict[str, Any]) -> None:
    fh.seek(0, os.SEEK_END)
    size = fh.tell()
    prefix = b""
    if size > 0:
        fh.seek(size - 1)
        if fh.read(1) != b"\n":
            prefix = b"\n"
        fh.seek(0, os.SEEK_END)
    line = json.dumps(record, separators=(",", ":"), sort_keys=False).encode("utf-8") + b"\n"
    fh.write(prefix + line)
    fh.flush()
    os.fsync(fh.fileno())


def _latest_epoch(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    start_indices = [i for i, r in enumerate(records) if r.get("type") == "start"]
    if not start_indices:
        return [], 0
    return records[start_indices[-1] :], len(start_indices)


def _compute_state(records: list[dict[str, Any]], corrupt_lines: int, path: Path, exists: bool) -> dict[str, Any]:
    epoch, epoch_count = _latest_epoch(records)
    if not epoch:
        return {
            "path": str(path),
            "exists": exists,
            "state": "not_started",
            "run_id": None,
            "started_at": None,
            "finished_at": None,
            "total": None,
            "meta": None,
            "summary": None,
            "completed_steps": [],
            "failed_steps": [],
            "completed_count": 0,
            "failed_count": 0,
            "step_events": 0,
            "last_step": None,
            "next_index": 0,
            "corrupt_lines": corrupt_lines,
            "epochs": epoch_count,
            "recommended_action": "start",
        }

    start_ev = epoch[0]
    run_id = start_ev.get("run_id")
    state = "in_progress"
    finished_at: str | None = None
    summary: Any = None

    step_status: dict[str, str] = {}
    step_order: list[str] = []
    step_events = 0
    last_step: str | None = None

    for ev in epoch[1:]:
        ev_type = ev.get("type")
        if ev.get("run_id") is not None and ev.get("run_id") != run_id:
            continue
        if ev_type == "step":
            key = str(ev.get("step", ""))
            st = str(ev.get("status", "ok"))
            step_events += 1
            last_step = key
            if key not in step_status:
                step_order.append(key)
            step_status[key] = st
        elif ev_type == "finish":
            state = str(ev.get("status", "finished"))
            finished_at = ev.get("ts")
            summary = ev.get("summary")

    completed_steps = [k for k in step_order if step_status[k] in ("ok", "skipped")]
    failed_steps = [k for k in step_order if step_status[k] == "failed"]

    if state == "finished":
        recommended = "inspect"
    elif state in ("in_progress", "aborted", "failed"):
        recommended = "continue"
    else:
        recommended = "start"

    return {
        "path": str(path),
        "exists": exists,
        "state": state,
        "run_id": run_id,
        "started_at": start_ev.get("ts"),
        "finished_at": finished_at,
        "total": start_ev.get("total"),
        "meta": start_ev.get("meta"),
        "summary": summary,
        "completed_steps": completed_steps,
        "failed_steps": failed_steps,
        "completed_count": len(completed_steps),
        "failed_count": len(failed_steps),
        "step_events": step_events,
        "last_step": last_step,
        "next_index": len(completed_steps),
        "corrupt_lines": corrupt_lines,
        "epochs": epoch_count,
        "recommended_action": recommended,
    }


class JobJournal:
    """Append-only file-locked JSONL journal for a single long-running job."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def start(
        self,
        *,
        job_id: str | None = None,
        total: int | None = None,
        meta: dict[str, Any] | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        with _locked_open(self.path, "a+b", exclusive=True) as fh:
            records, corrupt = _read_lines_locked(fh)
            info = _compute_state(records, corrupt, self.path, True)
            if info["state"] == "in_progress" and not force:
                raise JournalStateError(
                    f"Run '{info['run_id']}' is still in_progress "
                    f"({info['completed_count']} completed); resume it or pass force=True to restart."
                )
            run_id = job_id or uuid.uuid4().hex[:12]
            event: dict[str, Any] = {
                "type": "start",
                "run_id": run_id,
                "ts": _utc_now(),
                "total": total,
                "meta": meta,
            }
            _append_record_locked(fh, event)
            return event

    def record(
        self,
        step: str,
        *,
        status: str = "ok",
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if status not in VALID_STEP_STATUSES:
            raise ValueError(f"Invalid step status '{status}'; expected one of {VALID_STEP_STATUSES}")
        if not step:
            raise ValueError("step key must be non-empty")
        with _locked_open(self.path, "a+b", exclusive=True) as fh:
            records, corrupt = _read_lines_locked(fh)
            info = _compute_state(records, corrupt, self.path, True)
            if info["state"] != "in_progress":
                raise JournalStateError(
                    f"Cannot record step '{step}': journal state is '{info['state']}' (expected 'in_progress')."
                )
            event: dict[str, Any] = {
                "type": "step",
                "run_id": info["run_id"],
                "step": str(step),
                "status": status,
                "ts": _utc_now(),
                "data": data,
            }
            _append_record_locked(fh, event)
            return event

    def finish(
        self,
        *,
        status: str = "finished",
        summary: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if status not in VALID_FINISH_STATUSES:
            raise ValueError(f"Invalid finish status '{status}'; expected one of {VALID_FINISH_STATUSES}")
        with _locked_open(self.path, "a+b", exclusive=True) as fh:
            records, corrupt = _read_lines_locked(fh)
            info = _compute_state(records, corrupt, self.path, True)
            if info["state"] != "in_progress":
                raise JournalStateError(
                    f"Cannot finish run: journal state is '{info['state']}' (expected 'in_progress')."
                )
            event: dict[str, Any] = {
                "type": "finish",
                "run_id": info["run_id"],
                "status": status,
                "ts": _utc_now(),
                "summary": summary,
            }
            _append_record_locked(fh, event)
            return event

    def status(self) -> dict[str, Any]:
        if not self.path.exists():
            return _compute_state([], 0, self.path, False)
        with _locked_open(self.path, "rb", exclusive=False) as fh:
            records, corrupt = _read_lines_locked(fh)
        info = _compute_state(records, corrupt, self.path, True)
        # Keep status concise; full step lists live in resume_point().
        return {k: v for k, v in info.items() if k not in ("completed_steps", "failed_steps")}

    def resume_point(self) -> dict[str, Any]:
        if not self.path.exists():
            info = _compute_state([], 0, self.path, False)
        else:
            with _locked_open(self.path, "rb", exclusive=False) as fh:
                records, corrupt = _read_lines_locked(fh)
            info = _compute_state(records, corrupt, self.path, True)
        return {
            "state": info["state"],
            "run_id": info["run_id"],
            "total": info["total"],
            "completed_count": info["completed_count"],
            "failed_count": info["failed_count"],
            "next_index": info["next_index"],
            "last_step": info["last_step"],
            "completed_steps": info["completed_steps"],
            "failed_steps": info["failed_steps"],
            "corrupt_lines": info["corrupt_lines"],
            "recommended_action": info["recommended_action"],
        }

    def events(self, *, all_epochs: bool = False) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        with _locked_open(self.path, "rb", exclusive=False) as fh:
            records, _ = _read_lines_locked(fh)
        if all_epochs:
            return records
        epoch, _ = _latest_epoch(records)
        return epoch


def _parse_json_arg(raw: str | None, flag: str) -> dict[str, Any] | None:
    if raw is None:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON for {flag}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"{flag} must be a JSON object")
    return parsed


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="journal.py",
        description="Append-only file-locked JSONL job journal (stdlib only, Python 3.10+).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_start = sub.add_parser("start", help="Start a new job run in the journal.")
    p_start.add_argument("path", help="Path to the JSONL journal file.")
    p_start.add_argument("--job-id", help="Explicit run identifier (default: random 12-char hex).")
    p_start.add_argument("--total", type=int, help="Optional expected total step count.")
    p_start.add_argument("--meta", help="Optional JSON object with run metadata.")
    p_start.add_argument(
        "--force",
        action="store_true",
        help="Start a new run epoch even if the previous run is still in_progress.",
    )

    p_rec = sub.add_parser("record", help="Record a completed/failed/skipped step under file lock.")
    p_rec.add_argument("path", help="Path to the JSONL journal file.")
    p_rec.add_argument("--step", required=True, help="Unique key for the step/item.")
    p_rec.add_argument(
        "--status",
        choices=VALID_STEP_STATUSES,
        default="ok",
        help="Step outcome (default: ok).",
    )
    p_rec.add_argument("--data", help="Optional JSON object with step result payload.")

    p_fin = sub.add_parser("finish", help="Mark the active run finished, aborted, or failed.")
    p_fin.add_argument("path", help="Path to the JSONL journal file.")
    p_fin.add_argument(
        "--status",
        choices=VALID_FINISH_STATUSES,
        default="finished",
        help="Final run status (default: finished).",
    )
    p_fin.add_argument("--summary", help="Optional JSON object with run summary.")

    p_stat = sub.add_parser("status", help="Inspect current run state and progress counts.")
    p_stat.add_argument("path", help="Path to the JSONL journal file.")
    p_stat.add_argument("--json", action="store_true", dest="as_json", help="Emit status as JSON.")

    p_res = sub.add_parser("resume-point", help="Show completed steps and resume cursor for the active run.")
    p_res.add_argument("path", help="Path to the JSONL journal file.")
    p_res.add_argument("--json", action="store_true", dest="as_json", help="Emit resume point as JSON.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    journal = JobJournal(args.path)

    try:
        if args.command == "start":
            meta = _parse_json_arg(args.meta, "--meta")
            ev = journal.start(job_id=args.job_id, total=args.total, meta=meta, force=args.force)
            print(f"Started run {ev['run_id']} in {journal.path}")
            return 0

        if args.command == "record":
            data = _parse_json_arg(args.data, "--data")
            ev = journal.record(args.step, status=args.status, data=data)
            print(f"Recorded step {ev['step']} ({ev['status']}) for run {ev['run_id']}")
            return 0

        if args.command == "finish":
            summary = _parse_json_arg(args.summary, "--summary")
            ev = journal.finish(status=args.status, summary=summary)
            print(f"Finished run {ev['run_id']} ({ev['status']})")
            return 0

        if args.command == "status":
            info = journal.status()
            if args.as_json:
                print(json.dumps(info, indent=2))
            else:
                total_str = f"/{info['total']}" if info["total"] is not None else ""
                print(
                    f"state={info['state']} run_id={info['run_id']} "
                    f"completed={info['completed_count']}{total_str} "
                    f"failed={info['failed_count']} corrupt_lines={info['corrupt_lines']} "
                    f"recommended={info['recommended_action']}"
                )
            return 0

        if args.command == "resume-point":
            rp = journal.resume_point()
            if args.as_json:
                print(json.dumps(rp, indent=2))
            else:
                print(
                    f"state={rp['state']} run_id={rp['run_id']} "
                    f"next_index={rp['next_index']} last_step={rp['last_step']} "
                    f"recommended={rp['recommended_action']}"
                )
            return 0
    except (JournalStateError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
