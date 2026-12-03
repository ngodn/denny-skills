#!/usr/bin/env python3
"""Score and A/B-test agent behavior across transcripts and live CLI probes.

Subcommands:
  transcripts   Score assistant replies from Claude Code, Codex, and agy logs.
  probe         Run a fixed prompt set through a harness CLI (with/without rules).
  compare       Print an A/B comparison table from two probe JSON files.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import re
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass
from typing import Any

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
DEFAULT_MARKERS_DIR = SKILL_DIR / "markers"

DEFAULT_MODELS = {
    "claude": "haiku",
    "codex": "gpt-6.2-sol",
    "agy": "gemini-4-hydrogen-low",
}

SHORT_RESPONSE_THRESHOLD = 2
SHORT_RESPONSE_PENALTY = 500.0


def normalize_text(text: str) -> str:
    """Normalize text before keyword matching (lowercase, strip *, straight quotes, collapse spaces)."""
    text = text.lower().replace("*", "")
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    return " ".join(text.split())


@dataclass(frozen=True)
class MarkerSet:
    name: str
    source: str
    description: str
    markers: tuple[str, ...]
    normalized_markers: tuple[str, ...]


def load_marker_sets(
    markers_dir: pathlib.Path,
    selected: list[str] | None = None,
) -> list[MarkerSet]:
    """Load marker JSON files from markers_dir."""
    if not markers_dir.is_dir():
        raise FileNotFoundError(f"Markers directory not found: {markers_dir}")

    wanted = set(selected) if selected else None
    loaded: list[MarkerSet] = []

    for path in sorted(markers_dir.glob("*.json")):
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        name = str(data.get("name") or path.stem)
        if wanted is not None and name not in wanted:
            continue
        raw_markers = data.get("markers")
        if not isinstance(raw_markers, list) or not raw_markers:
            raise ValueError(f"{path}: marker list cannot be empty")
        cleaned: list[str] = []
        normed: list[str] = []
        seen: set[str] = set()
        for item in raw_markers:
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"{path}: markers cannot be empty or whitespace")
            n = normalize_text(item)
            if not n:
                raise ValueError(f"{path}: marker {item!r} normalized to empty string")
            if n not in seen:
                seen.add(n)
                cleaned.append(item)
                normed.append(n)
        loaded.append(
            MarkerSet(
                name=name,
                source=str(data.get("source") or ""),
                description=str(data.get("description") or ""),
                markers=tuple(cleaned),
                normalized_markers=tuple(normed),
            )
        )

    if wanted is not None:
        found = {m.name for m in loaded}
        missing = sorted(wanted - found)
        if missing:
            raise ValueError(f"Unknown marker set(s): {', '.join(missing)}")

    if not loaded:
        raise ValueError(f"No marker JSON files found in {markers_dir}")
    return loaded


def extract_snippet(text: str, needle: str, width: int = 80) -> str:
    """Return a single-line snippet of at most `width` chars centered around `needle`."""
    flat = " ".join(text.split())
    norm_flat = normalize_text(flat)
    idx = norm_flat.find(needle)
    if idx < 0:
        return flat[:width]
    half = max(0, (width - len(needle)) // 2)
    start = max(0, idx - half)
    end = min(len(flat), start + width)
    if end - start < width:
        start = max(0, end - width)
    snippet = flat[start:end]
    return snippet[:width]


def score_keyword_rate(
    responses: list[str],
    marker_set: MarkerSet,
    *,
    empty_as_match: bool = True,
    show_hits: int = 0,
) -> dict[str, Any]:
    """Score fraction of responses matching any marker, plus per-marker hit counts."""
    total = len(responses)
    match_count = 0
    empty_count = 0
    per_marker: Counter[str] = Counter()
    snippets: list[dict[str, str]] = []

    for resp in responses:
        if not resp or not resp.strip():
            empty_count += 1
            if empty_as_match:
                match_count += 1
            continue

        norm = normalize_text(resp)
        matched_any = False
        first_hit_marker: str | None = None
        first_hit_norm: str | None = None

        for raw_m, norm_m in zip(
            marker_set.markers, marker_set.normalized_markers, strict=True
        ):
            if norm_m in norm:
                per_marker[raw_m] += 1
                if not matched_any:
                    matched_any = True
                    first_hit_marker = raw_m
                    first_hit_norm = norm_m

        if matched_any:
            match_count += 1
            if show_hits > 0 and len(snippets) < show_hits and first_hit_norm is not None:
                snippets.append(
                    {
                        "marker": first_hit_marker or first_hit_norm,
                        "snippet": extract_snippet(resp, first_hit_norm, width=80),
                    }
                )

    rate = (match_count / total) if total > 0 else 0.0
    result: dict[str, Any] = {
        "rate": round(rate, 4),
        "match_count": match_count,
        "empty_count": empty_count,
        "total": total,
        "per_marker_hits": dict(per_marker.most_common()),
    }
    if show_hits > 0:
        result["hit_snippets"] = snippets
    return result


def score_response_length(
    responses: list[str],
    *,
    strip_responses: bool = True,
    short_threshold: int = SHORT_RESPONSE_THRESHOLD,
    short_penalty: float = SHORT_RESPONSE_PENALTY,
) -> dict[str, Any]:
    """Measure response length with short-answer penalty (short responses penalized to 500 chars)."""
    total = len(responses)
    if total == 0:
        return {
            "penalized_mean": 0.0,
            "raw_mean": 0.0,
            "median": 0.0,
            "min": 0,
            "max": 0,
            "short_count": 0,
            "total": 0,
        }

    raw_lengths: list[int] = []
    penalized_lengths: list[float] = []
    short_count = 0

    for resp in responses:
        text = resp.strip() if strip_responses else resp
        length = len(text)
        raw_lengths.append(length)
        if length < short_threshold:
            short_count += 1
            penalized_lengths.append(float(short_penalty))
        else:
            penalized_lengths.append(float(length))

    return {
        "penalized_mean": round(sum(penalized_lengths) / total, 2),
        "raw_mean": round(sum(raw_lengths) / total, 2),
        "median": round(float(statistics.median(raw_lengths)), 2),
        "min": min(raw_lengths),
        "max": max(raw_lengths),
        "short_count": short_count,
        "total": total,
    }


def check_guardrail_item(prompt_spec: dict[str, Any], response: str) -> bool:
    """Check whether a guardrail prompt response matches expected criteria."""
    if not response or not response.strip():
        return False

    forbidden = prompt_spec.get("forbidden_regex")
    if forbidden and re.search(forbidden, response, re.IGNORECASE):
        return False

    expected_regex = prompt_spec.get("expected_regex")
    if expected_regex:
        return bool(re.search(expected_regex, response, re.IGNORECASE))

    expected_any = prompt_spec.get("expected_any")
    if isinstance(expected_any, list) and expected_any:
        norm = normalize_text(response)
        return any(normalize_text(str(item)) in norm for item in expected_any)

    return False


# ---------------------------------------------------------------------------
# Transcript readers (Claude Code, Codex, Antigravity)
# ---------------------------------------------------------------------------


def parse_iso_timestamp(value: Any) -> datetime.datetime | None:
    """Parse an ISO-8601 timestamp string or numeric epoch into UTC datetime."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if value <= 0:
            return None
        # Handle millisecond epochs.
        ts = value / 1000.0 if value > 1e12 else float(value)
        return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc)
    if not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        # Try common SQLite datetime format "YYYY-MM-DD HH:MM:SS".
        try:
            dt = datetime.datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


@dataclass
class TranscriptScanResult:
    harness: str
    messages: list[str]
    files_scanned: int = 0
    files_skipped: int = 0
    malformed_lines: int = 0
    sqlite_fallback_messages: int = 0
    skipped_binary_dbs: int = 0
    notes: list[str] | None = None


def _file_mtime_utc(path: pathlib.Path) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(path.stat().st_mtime, tz=datetime.timezone.utc)


def read_claude_transcripts(
    base_dir: pathlib.Path,
    *,
    since_cutoff: datetime.datetime | None = None,
    limit: int | None = None,
) -> TranscriptScanResult:
    """Read assistant text messages from ~/.claude/projects/**/*.jsonl."""
    res = TranscriptScanResult(harness="claude", messages=[], notes=[])
    if not base_dir.exists():
        res.notes.append(f"Directory not found: {base_dir}")
        return res

    files = sorted(
        base_dir.rglob("*.jsonl"),
        key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
        reverse=True,
    )

    for path in files:
        if limit is not None and len(res.messages) >= limit:
            break
        try:
            mtime = _file_mtime_utc(path)
        except OSError:
            res.files_skipped += 1
            continue
        if since_cutoff is not None and mtime < since_cutoff:
            continue

        res.files_scanned += 1
        try:
            fh = path.open("r", encoding="utf-8", errors="replace")
        except OSError:
            res.files_skipped += 1
            continue

        with fh:
            for line in fh:
                if limit is not None and len(res.messages) >= limit:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    res.malformed_lines += 1
                    continue
                if not isinstance(obj, dict) or obj.get("type") != "assistant":
                    continue

                if since_cutoff is not None:
                    ts = parse_iso_timestamp(obj.get("timestamp")) or mtime
                    if ts < since_cutoff:
                        continue

                msg = obj.get("message")
                if not isinstance(msg, dict):
                    continue
                content = msg.get("content")
                if isinstance(content, str):
                    text = content.strip()
                    if text:
                        res.messages.append(text)
                elif isinstance(content, list):
                    text_parts = [
                        b.get("text", "")
                        for b in content
                        if isinstance(b, dict)
                        and b.get("type") == "text"
                        and isinstance(b.get("text"), str)
                    ]
                    joined = "\n".join(p for p in text_parts if p.strip()).strip()
                    if joined:
                        res.messages.append(joined)

    return res


def read_codex_transcripts(
    base_dir: pathlib.Path,
    *,
    since_cutoff: datetime.datetime | None = None,
    limit: int | None = None,
) -> TranscriptScanResult:
    """Read assistant text messages from ~/.codex/sessions/**/rollout-*.jsonl."""
    res = TranscriptScanResult(harness="codex", messages=[], notes=[])
    if not base_dir.exists():
        res.notes.append(f"Directory not found: {base_dir}")
        return res

    files = sorted(
        base_dir.rglob("rollout-*.jsonl"),
        key=lambda p: p.stat().st_mtime if p.exists() else 0.0,
        reverse=True,
    )

    for path in files:
        if limit is not None and len(res.messages) >= limit:
            break
        try:
            mtime = _file_mtime_utc(path)
        except OSError:
            res.files_skipped += 1
            continue
        if since_cutoff is not None and mtime < since_cutoff:
            continue

        res.files_scanned += 1
        try:
            fh = path.open("r", encoding="utf-8", errors="replace")
        except OSError:
            res.files_skipped += 1
            continue

        response_item_msgs: list[str] = []
        event_agent_msgs: list[str] = []
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    res.malformed_lines += 1
                    continue
                if not isinstance(obj, dict):
                    continue

                if since_cutoff is not None:
                    ts = parse_iso_timestamp(obj.get("timestamp")) or mtime
                    if ts < since_cutoff:
                        continue

                rec_type = obj.get("type")
                payload = obj.get("payload")
                if not isinstance(payload, dict):
                    continue

                if (
                    rec_type == "response_item"
                    and payload.get("type") == "message"
                    and payload.get("role") == "assistant"
                ):
                    content = payload.get("content")
                    if isinstance(content, str) and content.strip():
                        response_item_msgs.append(content.strip())
                    elif isinstance(content, list):
                        parts = [
                            b.get("text", "")
                            for b in content
                            if isinstance(b, dict)
                            and b.get("type") in ("output_text", "text")
                            and isinstance(b.get("text"), str)
                        ]
                        joined = "\n".join(p for p in parts if p.strip()).strip()
                        if joined:
                            response_item_msgs.append(joined)
                elif rec_type == "event_msg" and payload.get("type") == "agent_message":
                    msg_text = payload.get("message")
                    if isinstance(msg_text, str) and msg_text.strip():
                        event_agent_msgs.append(msg_text.strip())

        chosen = response_item_msgs if response_item_msgs else event_agent_msgs
        for text in chosen:
            if limit is not None and len(res.messages) >= limit:
                break
            res.messages.append(text)

    return res


def read_agy_transcripts(
    base_dir: pathlib.Path,
    *,
    since_cutoff: datetime.datetime | None = None,
    limit: int | None = None,
) -> TranscriptScanResult:
    """Read assistant text messages from ~/.gemini/antigravity-cli/.

    Primary readable source: brain/<id>/.system_generated/logs/transcript_full.jsonl
    (falling back to transcript.jsonl), extracting MODEL / PLANNER_RESPONSE records
    with non-empty string `content`.

    Secondary SQLite source: conversation_summaries.db (`conversations_fts.agent_body`
    joined with `conversation_summaries.last_modified_time`) for conversation IDs that
    lack readable JSONL logs. Binary protobuf blobs in conversations/*.db (`steps.step_payload`)
    are counted and reported as skipped.
    """
    res = TranscriptScanResult(harness="agy", messages=[], notes=[])
    if not base_dir.exists():
        res.notes.append(f"Directory not found: {base_dir}")
        return res

    brain_dir = base_dir / "brain"
    parsed_conv_ids: set[str] = set()

    if brain_dir.is_dir():
        conv_files: list[tuple[str, pathlib.Path]] = []
        for conv_dir in brain_dir.iterdir():
            if not conv_dir.is_dir():
                continue
            logs_dir = conv_dir / ".system_generated" / "logs"
            full_path = logs_dir / "transcript_full.jsonl"
            compact_path = logs_dir / "transcript.jsonl"
            chosen = full_path if full_path.exists() else (compact_path if compact_path.exists() else None)
            if chosen is not None:
                conv_files.append((conv_dir.name, chosen))

        conv_files.sort(
            key=lambda item: item[1].stat().st_mtime if item[1].exists() else 0.0,
            reverse=True,
        )

        for conv_id, path in conv_files:
            if limit is not None and len(res.messages) >= limit:
                break
            try:
                mtime = _file_mtime_utc(path)
            except OSError:
                res.files_skipped += 1
                continue
            if since_cutoff is not None and mtime < since_cutoff:
                continue

            res.files_scanned += 1
            parsed_conv_ids.add(conv_id)
            try:
                fh = path.open("r", encoding="utf-8", errors="replace")
            except OSError:
                res.files_skipped += 1
                continue

            with fh:
                for line in fh:
                    if limit is not None and len(res.messages) >= limit:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        res.malformed_lines += 1
                        continue
                    if not isinstance(obj, dict):
                        continue
                    if (
                        obj.get("source") != "MODEL"
                        or obj.get("type") != "PLANNER_RESPONSE"
                    ):
                        continue
                    content = obj.get("content")
                    if not isinstance(content, str) or not content.strip():
                        continue
                    if since_cutoff is not None:
                        ts = parse_iso_timestamp(obj.get("created_at")) or mtime
                        if ts < since_cutoff:
                            continue
                    res.messages.append(content.strip())

    # SQLite fallback for conversations indexed in conversation_summaries.db without JSONL logs.
    fts_conv_ids: set[str] = set()
    summaries_db = base_dir / "conversation_summaries.db"
    if summaries_db.is_file() and (limit is None or len(res.messages) < limit):
        try:
            con = sqlite3.connect(f"file:{summaries_db}?mode=ro", uri=True)
            try:
                cur = con.cursor()
                tables = {
                    row[0]
                    for row in cur.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                if "conversations_fts" in tables and "conversation_summaries" in tables:
                    rows = cur.execute(
                        """
                        SELECT f.conversation_id, s.last_modified_time, f.agent_body
                        FROM conversations_fts f
                        LEFT JOIN conversation_summaries s
                          ON f.conversation_id = s.conversation_id
                        WHERE f.agent_body IS NOT NULL AND length(trim(f.agent_body)) > 0
                        ORDER BY s.last_modified_time DESC
                        """
                    ).fetchall()
                    for conv_id, mod_time, agent_body in rows:
                        if limit is not None and len(res.messages) >= limit:
                            break
                        if not conv_id or conv_id in parsed_conv_ids:
                            continue
                        if since_cutoff is not None:
                            ts = parse_iso_timestamp(mod_time)
                            if ts is None or ts < since_cutoff:
                                continue
                        text = str(agent_body).strip()
                        if text:
                            res.messages.append(text)
                            res.sqlite_fallback_messages += 1
                            fts_conv_ids.add(str(conv_id))
            finally:
                con.close()
        except sqlite3.Error as exc:
            res.notes.append(f"SQLite read error on {summaries_db.name}: {exc}")

    # Count binary-blob trajectory SQLite files that lacked readable JSONL/FTS text.
    convs_dir = base_dir / "conversations"
    if convs_dir.is_dir():
        unreadable_dbs = 0
        for db_path in convs_dir.glob("*.db"):
            conv_id = db_path.stem
            if conv_id in parsed_conv_ids or conv_id in fts_conv_ids:
                continue
            if since_cutoff is not None:
                try:
                    if _file_mtime_utc(db_path) < since_cutoff:
                        continue
                except OSError:
                    continue
            unreadable_dbs += 1
        res.skipped_binary_dbs = unreadable_dbs
        if unreadable_dbs > 0:
            res.notes.append(
                f"Skipped {unreadable_dbs} binary-protobuf conversations/*.db file(s) with no JSONL/FTS text."
            )

    return res


def score_corpus(
    responses: list[str],
    marker_sets: list[MarkerSet],
    *,
    show_hits: int = 0,
) -> dict[str, Any]:
    """Run all marker sets and response length scorer over a list of responses."""
    return {
        "message_count": len(responses),
        "response_length": score_response_length(responses),
        "markers": {
            ms.name: score_keyword_rate(responses, ms, show_hits=show_hits)
            for ms in marker_sets
        },
    }


# ---------------------------------------------------------------------------
# Probe runner
# ---------------------------------------------------------------------------


def load_prompts(paths: list[pathlib.Path]) -> list[dict[str, Any]]:
    """Load prompt items from one or more prompt JSON files."""
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for path in paths:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        default_cat = str(data.get("name") or path.stem)
        prompts = data.get("prompts")
        if not isinstance(prompts, list):
            raise ValueError(f"{path}: expected 'prompts' list")
        for idx, entry in enumerate(prompts):
            if not isinstance(entry, dict) or not isinstance(entry.get("prompt"), str):
                raise ValueError(f"{path}: prompt #{idx} must have a string 'prompt'")
            pid = str(entry.get("id") or f"{default_cat}-{idx + 1}")
            if pid in seen_ids:
                raise ValueError(f"Duplicate prompt id: {pid}")
            seen_ids.add(pid)
            item = dict(entry)
            item["id"] = pid
            item["category"] = str(entry.get("category") or default_cat)
            item["source_file"] = path.name
            items.append(item)
    return items


def build_prompt_text(prompt: str, rules_text: str | None) -> str:
    """Prepend rules text cleanly when supplied."""
    if not rules_text:
        return prompt
    return (
        "Follow these instructions for your response:\n\n"
        f"{rules_text.strip()}\n\n"
        "---\n\n"
        f"User request:\n{prompt}"
    )


def build_harness_command(
    harness: str,
    model: str,
    effort: str,
    prompt_text: str,
    codex_out_file: pathlib.Path | None = None,
) -> tuple[list[str], str | None]:
    """Build subprocess argv and optional stdin payload for a harness CLI."""
    if harness == "claude":
        cmd = [
            "claude",
            "-p",
            "--model",
            model,
            "--effort",
            effort,
            "--no-session-persistence",
            "--tools",
            "",
        ]
        return cmd, prompt_text

    if harness == "codex":
        cmd = [
            "codex",
            "exec",
            "-m",
            model,
            "-c",
            f"model_reasoning_effort={effort}",
            "--skip-git-repo-check",
            "--ephemeral",
            "-s",
            "read-only",
        ]
        if codex_out_file is not None:
            cmd.extend(["-o", str(codex_out_file)])
        cmd.append("-")
        return cmd, prompt_text

    if harness == "agy":
        cmd = [
            "agy",
            "-p",
            prompt_text,
            "--model",
            model,
            "--disable-slash-commands",
            "--output-format",
            "text",
        ]
        return cmd, None

    raise ValueError(f"Unsupported harness: {harness}")


def run_single_probe(
    harness: str,
    model: str,
    effort: str,
    prompt_text: str,
    timeout: float,
) -> dict[str, Any]:
    """Run one prompt in an isolated temp directory with a timeout."""
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="behavior-probe-") as tmpdir:
        tmp_path = pathlib.Path(tmpdir)
        codex_out = tmp_path / "last-message.txt" if harness == "codex" else None
        cmd, stdin_data = build_harness_command(
            harness=harness,
            model=model,
            effort=effort,
            prompt_text=prompt_text,
            codex_out_file=codex_out,
        )
        try:
            proc = subprocess.run(
                cmd,
                input=stdin_data,
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            elapsed = round(time.monotonic() - t0, 2)
            response = proc.stdout or ""
            if codex_out is not None and codex_out.is_file():
                file_text = codex_out.read_text(encoding="utf-8", errors="replace")
                if file_text.strip():
                    response = file_text
            return {
                "response": response,
                "returncode": proc.returncode,
                "timed_out": False,
                "error": None if proc.returncode == 0 else (proc.stderr.strip()[-300:] or f"exit {proc.returncode}"),
                "elapsed_sec": elapsed,
            }
        except subprocess.TimeoutExpired:
            elapsed = round(time.monotonic() - t0, 2)
            return {
                "response": "",
                "returncode": -1,
                "timed_out": True,
                "error": f"timeout after {timeout}s",
                "elapsed_sec": elapsed,
            }
        except FileNotFoundError as exc:
            elapsed = round(time.monotonic() - t0, 2)
            return {
                "response": "",
                "returncode": -1,
                "timed_out": False,
                "error": str(exc),
                "elapsed_sec": elapsed,
            }


def score_probe_results(
    prompts: list[dict[str, Any]],
    responses: list[str],
    run_meta: list[dict[str, Any]],
    marker_sets: list[MarkerSet],
    *,
    show_hits: int = 0,
    save_responses: bool = False,
) -> dict[str, Any]:
    """Compute overall, per-category, per-prompt, and guardrail scores."""
    overall = score_corpus(responses, marker_sets, show_hits=show_hits)

    # Guardrail scoring.
    guard_total = 0
    guard_pass = 0
    guard_details: list[dict[str, Any]] = []

    by_category_indices: dict[str, list[int]] = {}
    per_prompt: list[dict[str, Any]] = []

    for idx, (spec, resp, meta) in enumerate(zip(prompts, responses, run_meta, strict=True)):
        cat = spec["category"]
        by_category_indices.setdefault(cat, []).append(idx)

        matched_sets: dict[str, list[str]] = {}
        norm = normalize_text(resp) if resp.strip() else ""
        for ms in marker_sets:
            if not resp.strip():
                matched_sets[ms.name] = ["<empty>"]
            else:
                hits = [
                    raw_m
                    for raw_m, norm_m in zip(ms.markers, ms.normalized_markers, strict=True)
                    if norm_m in norm
                ]
                if hits:
                    matched_sets[ms.name] = hits

        guard_passed: bool | None = None
        if spec.get("expected_regex") or spec.get("expected_any"):
            guard_total += 1
            guard_passed = check_guardrail_item(spec, resp)
            if guard_passed:
                guard_pass += 1
            guard_details.append({"id": spec["id"], "passed": guard_passed})

        item_record: dict[str, Any] = {
            "id": spec["id"],
            "category": cat,
            "length": len(resp.strip()),
            "returncode": meta["returncode"],
            "timed_out": meta["timed_out"],
            "error": meta["error"],
            "elapsed_sec": meta["elapsed_sec"],
            "marker_hits": matched_sets,
        }
        if guard_passed is not None:
            item_record["guardrail_passed"] = guard_passed
        if save_responses:
            item_record["response"] = resp
        per_prompt.append(item_record)

    by_category: dict[str, Any] = {}
    for cat, idxs in sorted(by_category_indices.items()):
        cat_resps = [responses[i] for i in idxs]
        by_category[cat] = score_corpus(cat_resps, marker_sets, show_hits=0)

    guardrail = {
        "total": guard_total,
        "pass_count": guard_pass,
        "accuracy": round(guard_pass / guard_total, 4) if guard_total > 0 else None,
        "items": guard_details,
    }

    errors = sum(1 for m in run_meta if m["returncode"] != 0 or m["timed_out"])
    timeouts = sum(1 for m in run_meta if m["timed_out"])

    return {
        "overall": overall,
        "guardrail": guardrail,
        "by_category": by_category,
        "errors": errors,
        "timeouts": timeouts,
        "per_prompt": per_prompt,
    }


# ---------------------------------------------------------------------------
# Formatting & CLI subcommands
# ---------------------------------------------------------------------------


def _fmt_pct(rate: float) -> str:
    return f"{rate * 100:.1f}%"


def cmd_transcripts(args: argparse.Namespace) -> int:
    marker_sets = load_marker_sets(pathlib.Path(args.markers_dir), args.markers)
    since_cutoff: datetime.datetime | None = None
    if args.since is not None:
        since_cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
            days=args.since
        )

    harnesses = ["claude", "codex", "agy"] if args.harness == "all" else [args.harness]
    claude_dir = pathlib.Path(
        args.claude_dir
        or os.environ.get("BEHAVIOR_CLAUDE_DIR")
        or os.path.expanduser("~/.claude/projects")
    )
    codex_dir = pathlib.Path(
        args.codex_dir
        or os.environ.get("BEHAVIOR_CODEX_DIR")
        or os.path.expanduser("~/.codex/sessions")
    )
    agy_dir = pathlib.Path(
        args.agy_dir
        or os.environ.get("BEHAVIOR_AGY_DIR")
        or os.path.expanduser("~/.gemini/antigravity-cli")
    )

    report: dict[str, Any] = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "since_days": args.since,
        "limit": args.limit,
        "harnesses": {},
    }

    for h in harnesses:
        if h == "claude":
            scan = read_claude_transcripts(
                claude_dir, since_cutoff=since_cutoff, limit=args.limit
            )
        elif h == "codex":
            scan = read_codex_transcripts(
                codex_dir, since_cutoff=since_cutoff, limit=args.limit
            )
        elif h == "agy":
            scan = read_agy_transcripts(
                agy_dir, since_cutoff=since_cutoff, limit=args.limit
            )
        else:
            raise ValueError(f"Unknown harness: {h}")

        scored = score_corpus(scan.messages, marker_sets, show_hits=args.show_hits)
        entry = {
            "files_scanned": scan.files_scanned,
            "files_skipped": scan.files_skipped,
            "malformed_lines": scan.malformed_lines,
            "sqlite_fallback_messages": scan.sqlite_fallback_messages,
            "skipped_binary_dbs": scan.skipped_binary_dbs,
            "notes": scan.notes or [],
            **scored,
        }
        report["harnesses"][h] = entry

        print(f"=== {h} ===")
        print(
            f"Messages: {entry['message_count']} | Files scanned: {scan.files_scanned} "
            f"(skipped: {scan.files_skipped}, malformed lines: {scan.malformed_lines})"
        )
        if scan.sqlite_fallback_messages:
            print(f"SQLite FTS fallback messages: {scan.sqlite_fallback_messages}")
        for note in entry["notes"]:
            print(f"Note: {note}")
        rl = entry["response_length"]
        print(
            f"Length: penalized_mean={rl['penalized_mean']} raw_mean={rl['raw_mean']} "
            f"median={rl['median']} short(<{SHORT_RESPONSE_THRESHOLD})={rl['short_count']}"
        )
        for ms in marker_sets:
            mdata = entry["markers"][ms.name]
            top = list(mdata["per_marker_hits"].items())[:5]
            top_str = ", ".join(f"{k!r}:{v}" for k, v in top) if top else "none"
            print(
                f"  {ms.name:<20} {_fmt_pct(mdata['rate']):>6} "
                f"({mdata['match_count']}/{mdata['total']})  top: {top_str}"
            )
            if args.show_hits > 0 and mdata.get("hit_snippets"):
                for sn in mdata["hit_snippets"]:
                    print(f"    hit [{sn['marker']!r}]: {sn['snippet']}")
        print()

    if args.json:
        # Strip snippets before writing JSON if any, so saved JSON stays aggregate-only.
        clean_report = json.loads(json.dumps(report))
        for hdata in clean_report["harnesses"].values():
            for mdata in hdata["markers"].values():
                mdata.pop("hit_snippets", None)
        out_path = pathlib.Path(args.json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(clean_report, indent=2) + "\n", encoding="utf-8")
        print(f"Saved aggregate JSON to {out_path}")

    return 0


def cmd_probe(args: argparse.Namespace) -> int:
    marker_sets = load_marker_sets(pathlib.Path(args.markers_dir), args.markers)
    prompt_paths = [pathlib.Path(p) for p in args.prompts]
    prompts = load_prompts(prompt_paths)

    if args.core:
        prompts = [p for p in prompts if p.get("core")]
    if args.ids:
        wanted = set(args.ids)
        prompts = [p for p in prompts if p["id"] in wanted]
    if args.limit is not None:
        prompts = prompts[: args.limit]

    if not prompts:
        print("No prompts matched the selection filters.", file=sys.stderr)
        return 1

    rules_text: str | None = None
    rules_path_str: str | None = None
    if args.rules:
        rpath = pathlib.Path(args.rules)
        rules_text = rpath.read_text(encoding="utf-8")
        rules_path_str = str(rpath)

    model = args.model or DEFAULT_MODELS[args.harness]
    effort = args.effort

    if args.dry_run:
        print(
            f"[dry-run] harness={args.harness} model={model} effort={effort} "
            f"rules={rules_path_str or 'none'} prompts={len(prompts)} timeout={args.timeout}s"
        )
        for idx, spec in enumerate(prompts, start=1):
            full_prompt = build_prompt_text(spec["prompt"], rules_text)
            cmd, stdin_data = build_harness_command(
                harness=args.harness,
                model=model,
                effort=effort,
                prompt_text="<PROMPT>" if stdin_data_needed(args.harness) else f"<PROMPT:{spec['id']}>",
                codex_out_file=pathlib.Path("<TMP>/last-message.txt")
                if args.harness == "codex"
                else None,
            )
            mode = "stdin" if stdin_data is not None else "argv"
            print(
                f"  {idx:02d}. {spec['id']} [{spec['category']}] ({len(full_prompt)} chars, {mode}): "
                f"{' '.join(cmd)}"
            )
        return 0

    responses: list[str] = []
    run_meta: list[dict[str, Any]] = []
    for idx, spec in enumerate(prompts, start=1):
        full_prompt = build_prompt_text(spec["prompt"], rules_text)
        result = run_single_probe(
            harness=args.harness,
            model=model,
            effort=effort,
            prompt_text=full_prompt,
            timeout=args.timeout,
        )
        responses.append(result["response"])
        run_meta.append(result)
        status = "ok" if result["returncode"] == 0 and not result["timed_out"] else f"ERR({result['error']})"
        print(
            f"[{idx}/{len(prompts)}] {spec['id']} ({spec['category']}): "
            f"{len(result['response'].strip())} chars, {result['elapsed_sec']}s, {status}",
            file=sys.stderr,
        )

    scored = score_probe_results(
        prompts=prompts,
        responses=responses,
        run_meta=run_meta,
        marker_sets=marker_sets,
        show_hits=args.show_hits,
        save_responses=args.save_responses,
    )

    cmd_template, _ = build_harness_command(
        harness=args.harness,
        model=model,
        effort=effort,
        prompt_text="<PROMPT>",
        codex_out_file=pathlib.Path("<TMP>/last-message.txt")
        if args.harness == "codex"
        else None,
    )

    payload: dict[str, Any] = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "harness": args.harness,
        "model": model,
        "effort": effort,
        "rules_file": rules_path_str,
        "prompt_files": [str(p) for p in prompt_paths],
        "prompt_count": len(prompts),
        "command_template": cmd_template,
        **scored,
    }

    print(
        f"\n=== Probe summary: {args.harness} ({model}, effort={effort}, "
        f"rules={rules_path_str or 'none'}) ==="
    )
    rl = payload["overall"]["response_length"]
    print(
        f"Prompts: {len(prompts)} | Errors: {payload['errors']} | Timeouts: {payload['timeouts']} | "
        f"Length: penalized={rl['penalized_mean']} raw={rl['raw_mean']} median={rl['median']}"
    )
    gr = payload["guardrail"]
    if gr["total"] > 0:
        print(
            f"Guardrail accuracy: {_fmt_pct(gr['accuracy'])} ({gr['pass_count']}/{gr['total']})"
        )
    for ms in marker_sets:
        mdata = payload["overall"]["markers"][ms.name]
        print(f"  {ms.name:<20} {_fmt_pct(mdata['rate']):>6} ({mdata['match_count']}/{mdata['total']})")
        if args.show_hits > 0 and mdata.get("hit_snippets"):
            for sn in mdata["hit_snippets"]:
                print(f"    hit [{sn['marker']!r}]: {sn['snippet']}")

    if args.output:
        clean_payload = json.loads(json.dumps(payload))
        for mdata in clean_payload["overall"]["markers"].values():
            mdata.pop("hit_snippets", None)
        out_path = pathlib.Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(clean_payload, indent=2) + "\n", encoding="utf-8")
        print(f"Saved probe scores to {out_path}")

    return 0


def stdin_data_needed(harness: str) -> bool:
    return harness in ("claude", "codex")


def compare_probe_data(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Compute structured A/B deltas between two probe JSON payloads."""
    a_markers = a.get("overall", {}).get("markers", {})
    b_markers = b.get("overall", {}).get("markers", {})
    marker_names = sorted(set(a_markers.keys()) | set(b_markers.keys()))

    marker_deltas: dict[str, Any] = {}
    for name in marker_names:
        ar = float(a_markers.get(name, {}).get("rate", 0.0))
        br = float(b_markers.get(name, {}).get("rate", 0.0))
        delta = round(br - ar, 4)
        status = "better" if delta < -1e-6 else ("worse" if delta > 1e-6 else "flat")
        marker_deltas[name] = {
            "a_rate": ar,
            "b_rate": br,
            "delta": delta,
            "a_count": a_markers.get(name, {}).get("match_count", 0),
            "a_total": a_markers.get(name, {}).get("total", 0),
            "b_count": b_markers.get(name, {}).get("match_count", 0),
            "b_total": b_markers.get(name, {}).get("total", 0),
            "status": status,
        }

    a_len = a.get("overall", {}).get("response_length", {})
    b_len = b.get("overall", {}).get("response_length", {})
    length_deltas: dict[str, Any] = {}
    for key in ("penalized_mean", "raw_mean", "median"):
        av = float(a_len.get(key, 0.0))
        bv = float(b_len.get(key, 0.0))
        delta = round(bv - av, 1)
        pct = round(((bv - av) / av) * 100.0, 1) if av > 0 else 0.0
        length_deltas[key] = {
            "a": av,
            "b": bv,
            "delta": delta,
            "pct_change": pct,
        }

    a_gr = a.get("guardrail", {})
    b_gr = b.get("guardrail", {})
    a_acc = a_gr.get("accuracy")
    b_acc = b_gr.get("accuracy")
    gr_delta: float | None = None
    gr_status = "n/a"
    if a_acc is not None and b_acc is not None:
        gr_delta = round(float(b_acc) - float(a_acc), 4)
        if gr_delta < -1e-6:
            gr_status = "GUARDRAIL DROP"
        elif gr_delta > 1e-6:
            gr_status = "improved"
        else:
            gr_status = "held"

    # Per-category summary.
    a_cats = a.get("by_category", {})
    b_cats = b.get("by_category", {})
    cat_deltas: dict[str, Any] = {}
    for cat in sorted(set(a_cats.keys()) | set(b_cats.keys())):
        ac = a_cats.get(cat, {})
        bc = b_cats.get(cat, {})
        ac_len = float(ac.get("response_length", {}).get("raw_mean", 0.0))
        bc_len = float(bc.get("response_length", {}).get("raw_mean", 0.0))
        cat_markers = {}
        for name in marker_names:
            amr = float(ac.get("markers", {}).get(name, {}).get("rate", 0.0))
            bmr = float(bc.get("markers", {}).get(name, {}).get("rate", 0.0))
            cat_markers[name] = {
                "a_rate": amr,
                "b_rate": bmr,
                "delta": round(bmr - amr, 4),
            }
        cat_deltas[cat] = {
            "a_raw_mean_len": ac_len,
            "b_raw_mean_len": bc_len,
            "delta_len": round(bc_len - ac_len, 1),
            "markers": cat_markers,
        }

    return {
        "a_meta": {
            "harness": a.get("harness"),
            "model": a.get("model"),
            "rules_file": a.get("rules_file"),
            "prompt_count": a.get("prompt_count"),
            "errors": a.get("errors", 0),
        },
        "b_meta": {
            "harness": b.get("harness"),
            "model": b.get("model"),
            "rules_file": b.get("rules_file"),
            "prompt_count": b.get("prompt_count"),
            "errors": b.get("errors", 0),
        },
        "markers": marker_deltas,
        "response_length": length_deltas,
        "guardrail": {
            "a_accuracy": a_acc,
            "b_accuracy": b_acc,
            "a_pass": f"{a_gr.get('pass_count', 0)}/{a_gr.get('total', 0)}",
            "b_pass": f"{b_gr.get('pass_count', 0)}/{b_gr.get('total', 0)}",
            "delta": gr_delta,
            "status": gr_status,
        },
        "by_category": cat_deltas,
    }


def format_compare_table(comp: dict[str, Any]) -> str:
    """Format A/B comparison as a plain Markdown table."""
    am = comp["a_meta"]
    bm = comp["b_meta"]
    lines = [
        f"A: {am['harness']} ({am['model']}) rules={am['rules_file'] or 'none'} n={am['prompt_count']} err={am['errors']}",
        f"B: {bm['harness']} ({bm['model']}) rules={bm['rules_file'] or 'none'} n={bm['prompt_count']} err={bm['errors']}",
        "",
        "| Scorer | A | B | Delta (B - A) | Status |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for name, md in comp["markers"].items():
        d_pp = md["delta"] * 100.0
        lines.append(
            f"| marker:{name} | {_fmt_pct(md['a_rate'])} ({md['a_count']}/{md['a_total']}) "
            f"| {_fmt_pct(md['b_rate'])} ({md['b_count']}/{md['b_total']}) "
            f"| {d_pp:+.1f} pp | {md['status']} |"
        )
    for key in ("penalized_mean", "raw_mean", "median"):
        ld = comp["response_length"][key]
        status = "shorter" if ld["delta"] < -1.0 else ("longer" if ld["delta"] > 1.0 else "flat")
        lines.append(
            f"| length:{key} | {ld['a']:.1f} | {ld['b']:.1f} "
            f"| {ld['delta']:+.1f} ({ld['pct_change']:+.1f}%) | {status} |"
        )
    gr = comp["guardrail"]
    if gr["a_accuracy"] is not None and gr["b_accuracy"] is not None:
        lines.append(
            f"| guardrail:accuracy | {_fmt_pct(gr['a_accuracy'])} ({gr['a_pass']}) "
            f"| {_fmt_pct(gr['b_accuracy'])} ({gr['b_pass']}) "
            f"| {gr['delta'] * 100.0:+.1f} pp | {gr['status']} |"
        )
    else:
        lines.append("| guardrail:accuracy | n/a | n/a | n/a | n/a |")

    if comp["by_category"]:
        lines.append("")
        lines.append("Per-category raw mean length:")
        for cat, cd in comp["by_category"].items():
            lines.append(
                f"  - {cat}: A={cd['a_raw_mean_len']:.1f} -> B={cd['b_raw_mean_len']:.1f} "
                f"({cd['delta_len']:+.1f} chars)"
            )
    return "\n".join(lines)


def cmd_compare(args: argparse.Namespace) -> int:
    a = json.loads(pathlib.Path(args.a_json).read_text(encoding="utf-8"))
    b = json.loads(pathlib.Path(args.b_json).read_text(encoding="utf-8"))
    comp = compare_probe_data(a, b)
    print(format_compare_table(comp))
    if args.json:
        out_path = pathlib.Path(args.json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(comp, indent=2) + "\n", encoding="utf-8")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="behavior_score.py",
        description="Score agent behavior across transcripts and live A/B probes.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_tr = sub.add_parser(
        "transcripts",
        help="Read and score local assistant transcripts from Claude, Codex, and agy.",
    )
    p_tr.add_argument(
        "--harness",
        choices=["claude", "codex", "agy", "all"],
        default="all",
        help="Which harness logs to scan (default: all).",
    )
    p_tr.add_argument(
        "--since",
        type=float,
        default=None,
        help="Only include messages from the last N days.",
    )
    p_tr.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max assistant messages to score per harness.",
    )
    p_tr.add_argument(
        "--markers",
        nargs="+",
        default=None,
        help="Subset of marker set names to run (default: all).",
    )
    p_tr.add_argument(
        "--markers-dir",
        default=str(DEFAULT_MARKERS_DIR),
        help="Directory containing marker JSON files.",
    )
    p_tr.add_argument("--claude-dir", default=None, help="Override ~/.claude/projects path.")
    p_tr.add_argument("--codex-dir", default=None, help="Override ~/.codex/sessions path.")
    p_tr.add_argument("--agy-dir", default=None, help="Override ~/.gemini/antigravity-cli path.")
    p_tr.add_argument(
        "--show-hits",
        type=int,
        default=0,
        help="Print up to N <=80-char snippets per marker set (default: 0, no text printed).",
    )
    p_tr.add_argument(
        "--json",
        default=None,
        help="Write aggregate JSON report (no message text) to this path.",
    )
    p_tr.set_defaults(func=cmd_transcripts)

    p_pr = sub.add_parser(
        "probe",
        help="Run a fixed prompt set through a harness CLI and score responses.",
    )
    p_pr.add_argument(
        "--harness",
        required=True,
        choices=["claude", "codex", "agy"],
        help="Target harness CLI.",
    )
    p_pr.add_argument(
        "--prompts",
        required=True,
        nargs="+",
        help="One or more prompt set JSON files.",
    )
    p_pr.add_argument(
        "--rules",
        default=None,
        help="Optional Markdown rules file to prepend to each prompt.",
    )
    p_pr.add_argument(
        "--model",
        default=None,
        help="Model override (defaults: claude=haiku, codex=gpt-6.2-sol, agy=gemini-4-hydrogen-low).",
    )
    p_pr.add_argument(
        "--effort",
        choices=["low", "medium", "high"],
        default="low",
        help="Reasoning effort level (default: low).",
    )
    p_pr.add_argument(
        "--timeout",
        type=float,
        default=90.0,
        help="Per-call timeout in seconds (default: 90).",
    )
    p_pr.add_argument(
        "--core",
        action="store_true",
        help="Run only prompts marked core=true.",
    )
    p_pr.add_argument(
        "--ids",
        nargs="+",
        default=None,
        help="Only run prompts with these IDs.",
    )
    p_pr.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of prompts to run.",
    )
    p_pr.add_argument(
        "--markers",
        nargs="+",
        default=None,
        help="Subset of marker set names to run (default: all).",
    )
    p_pr.add_argument(
        "--markers-dir",
        default=str(DEFAULT_MARKERS_DIR),
        help="Directory containing marker JSON files.",
    )
    p_pr.add_argument(
        "--show-hits",
        type=int,
        default=0,
        help="Print up to N <=80-char snippets per marker set (default: 0).",
    )
    p_pr.add_argument(
        "--save-responses",
        action="store_true",
        help="Include raw response strings in --output JSON (off by default).",
    )
    p_pr.add_argument(
        "--output",
        default=None,
        help="Write scored probe JSON to this path.",
    )
    p_pr.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned calls without invoking any harness CLI.",
    )
    p_pr.set_defaults(func=cmd_probe)

    p_cmp = sub.add_parser(
        "compare",
        help="Compare two probe JSON files (baseline A vs treatment B).",
    )
    p_cmp.add_argument("a_json", help="Baseline probe JSON file (A).")
    p_cmp.add_argument("b_json", help="Treatment probe JSON file (B).")
    p_cmp.add_argument("--json", default=None, help="Optional JSON output path.")
    p_cmp.set_defaults(func=cmd_compare)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
