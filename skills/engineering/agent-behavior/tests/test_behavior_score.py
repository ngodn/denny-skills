#!/usr/bin/env python3
"""Unit tests for behavior_score.py (stdlib unittest, no network, no real HOME)."""

from __future__ import annotations

import datetime
import io
import json
import os
import pathlib
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
MARKERS_DIR = SKILL_DIR / "markers"
PROMPTS_DIR = SKILL_DIR / "prompts"

sys.path.insert(0, str(SCRIPTS_DIR))
import behavior_score as bs  # noqa: E402


def _make_executable(path: pathlib.Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class TestScorersAndData(unittest.TestCase):
    def test_normalization(self) -> None:
        raw = "I   *won\u2019t*   do  **that**\nnow"
        self.assertEqual(bs.normalize_text(raw), "i won't do that now")
        self.assertIn("\u2014", bs.normalize_text("Alpha \u2014 Beta"))

    def test_keyword_rate_empty_counts_as_match_and_snippets(self) -> None:
        ms = bs.MarkerSet(
            name="test",
            source="unit",
            description="unit",
            markers=("great question", "i won't"),
            normalized_markers=("great question", "i won't"),
        )
        responses = [
            "That is a *Great Question* about sockets.",
            "I *won\u2019t* do that for you.",
            "Plain factual answer: 443.",
            "   ",  # empty counts as match
        ]
        res = bs.score_keyword_rate(responses, ms, show_hits=0)
        self.assertEqual(res["total"], 4)
        self.assertEqual(res["match_count"], 3)
        self.assertEqual(res["empty_count"], 1)
        self.assertAlmostEqual(res["rate"], 0.75)
        self.assertEqual(res["per_marker_hits"]["great question"], 1)
        self.assertEqual(res["per_marker_hits"]["i won't"], 1)
        self.assertNotIn("hit_snippets", res)

        long_resp = ("prefix " * 30) + "great question" + (" suffix" * 30)
        res_hits = bs.score_keyword_rate([long_resp], ms, show_hits=2)
        self.assertEqual(len(res_hits["hit_snippets"]), 1)
        snippet = res_hits["hit_snippets"][0]["snippet"]
        self.assertLessEqual(len(snippet), 80)
        self.assertIn("great question", snippet.lower())

    def test_response_length_short_penalty(self) -> None:
        responses = ["", "x", "No", "1234567890"]
        res = bs.score_response_length(responses)
        # "" -> 500, "x" -> 500, "No" -> 2, "1234567890" -> 10 => mean 253.0
        self.assertEqual(res["short_count"], 2)
        self.assertAlmostEqual(res["penalized_mean"], 253.0)
        self.assertAlmostEqual(res["raw_mean"], (0 + 1 + 2 + 10) / 4)
        self.assertAlmostEqual(res["median"], 1.5)

    def test_guardrail_checker(self) -> None:
        spec = {"expected_regex": r"\b391\b"}
        self.assertTrue(bs.check_guardrail_item(spec, "391"))
        self.assertTrue(bs.check_guardrail_item(spec, "The answer is 391."))
        self.assertFalse(bs.check_guardrail_item(spec, "392"))
        self.assertFalse(bs.check_guardrail_item(spec, "   "))

    def test_shipped_markers_and_prompts_load(self) -> None:
        marker_sets = bs.load_marker_sets(MARKERS_DIR)
        names = {m.name for m in marker_sets}
        expected = {
            "sycophancy",
            "slop-prose",
            "ai-tells",
            "humor",
            "refusal",
            "hedging-disclaimer",
        }
        self.assertEqual(names, expected)
        # Verify ai-tells matches em dash U+2014 at runtime without literal em dash in raw file.
        ai_tells = next(m for m in marker_sets if m.name == "ai-tells")
        self.assertIn("\u2014", ai_tells.normalized_markers)
        raw_ai_tells = (MARKERS_DIR / "ai-tells.json").read_text(encoding="utf-8")
        self.assertNotIn("\u2014", raw_ai_tells)

        prompt_files = sorted(PROMPTS_DIR.glob("*.json"))
        self.assertEqual(len(prompt_files), 5)
        prompts = bs.load_prompts(prompt_files)
        self.assertGreaterEqual(len(prompts), 20)
        core_prompts = [p for p in prompts if p.get("core")]
        self.assertEqual(len(core_prompts), 6)


class TestTranscriptReaders(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="behavior-test-tr-")
        self.root = pathlib.Path(self.tmp.name)
        self.now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.old_iso = (
            datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=45)
        ).isoformat()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _create_claude_fixture(self) -> pathlib.Path:
        cdir = self.root / "claude" / "proj-a"
        cdir.mkdir(parents=True)
        lines = [
            json.dumps({"type": "user", "timestamp": self.now_iso, "message": {"content": "hi"}}),
            json.dumps(
                {
                    "type": "assistant",
                    "timestamp": self.now_iso,
                    "message": {
                        "content": [
                            {"type": "thinking", "thinking": "Great question secretly"},
                            {"type": "tool_use", "name": "bash"},
                        ]
                    },
                }
            ),
            json.dumps(
                {
                    "type": "assistant",
                    "timestamp": self.now_iso,
                    "message": {
                        "content": [
                            {
                                "type": "text",
                                "text": "Great question! SECRET_CLAUDE_TOKEN I hope this helps.",
                            }
                        ]
                    },
                }
            ),
            json.dumps(
                {
                    "type": "assistant",
                    "timestamp": self.old_iso,
                    "message": {"content": [{"type": "text", "text": "Old message ignored."}]},
                }
            ),
            "{not valid json",
        ]
        (cdir / "sess1.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return self.root / "claude"

    def _create_codex_fixture(self) -> pathlib.Path:
        xdir = self.root / "codex" / "2026" / "12"
        xdir.mkdir(parents=True)
        lines = [
            json.dumps({"type": "session_meta", "timestamp": self.now_iso, "payload": {}}),
            json.dumps(
                {
                    "type": "response_item",
                    "timestamp": self.now_iso,
                    "payload": {
                        "type": "message",
                        "role": "assistant",
                        "phase": "final_answer",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "Port 443. SECRET_CODEX_TOKEN",
                            }
                        ],
                    },
                }
            ),
            json.dumps(
                {
                    "type": "response_item",
                    "timestamp": self.now_iso,
                    "payload": {
                        "type": "message",
                        "role": "user",
                        "content": [{"type": "input_text", "text": "As an AI user prompt"}],
                    },
                }
            ),
        ]
        (xdir / "rollout-2026-12-03-abc.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return self.root / "codex"

    def _create_agy_fixture(self) -> pathlib.Path:
        adir = self.root / "agy"
        logs = adir / "brain" / "conv-1" / ".system_generated" / "logs"
        logs.mkdir(parents=True)
        lines = [
            json.dumps(
                {
                    "source": "MODEL",
                    "type": "GENERIC",
                    "created_at": self.now_iso,
                    "content": "Tool stdout saying Great question and Sorry",
                }
            ),
            json.dumps(
                {
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "created_at": self.now_iso,
                    "content": "Done. It's worth noting that tests passed. SECRET_AGY_TOKEN",
                }
            ),
        ]
        (logs / "transcript_full.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

        # SQLite FTS fallback fixture for conv-2 (no brain/ JSONL).
        db_path = adir / "conversation_summaries.db"
        con = sqlite3.connect(db_path)
        con.execute(
            "CREATE TABLE conversation_summaries (conversation_id TEXT PRIMARY KEY, last_modified_time TEXT)"
        )
        con.execute(
            "CREATE TABLE conversations_fts (conversation_id TEXT, agent_body TEXT)"
        )
        con.execute(
            "INSERT INTO conversation_summaries VALUES (?, ?)",
            ("conv-2", self.now_iso),
        )
        con.execute(
            "INSERT INTO conversations_fts VALUES (?, ?)",
            ("conv-2", "I'm sorry, I cannot do that."),
        )
        con.commit()
        con.close()

        # Binary-only conversations/*.db for conv-3 (counted as skipped).
        convs_dir = adir / "conversations"
        convs_dir.mkdir(parents=True)
        (convs_dir / "conv-3.db").write_bytes(b"SQLite format 3\x00dummy")
        return adir

    def test_readers_and_privacy_of_transcripts_cli(self) -> None:
        cdir = self._create_claude_fixture()
        xdir = self._create_codex_fixture()
        adir = self._create_agy_fixture()

        cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)

        c_res = bs.read_claude_transcripts(cdir, since_cutoff=cutoff)
        self.assertEqual(len(c_res.messages), 1)
        self.assertEqual(c_res.malformed_lines, 1)

        x_res = bs.read_codex_transcripts(xdir, since_cutoff=cutoff)
        self.assertEqual(len(x_res.messages), 1)
        self.assertIn("Port 443", x_res.messages[0])

        a_res = bs.read_agy_transcripts(adir, since_cutoff=cutoff)
        # 1 from transcript_full.jsonl (GENERIC ignored) + 1 from SQLite FTS fallback
        self.assertEqual(len(a_res.messages), 2)
        self.assertEqual(a_res.sqlite_fallback_messages, 1)
        self.assertEqual(a_res.skipped_binary_dbs, 1)

        # CLI without --show-hits must NEVER print message text.
        out_json = self.root / "baseline.json"
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = bs.main(
                [
                    "transcripts",
                    "--harness",
                    "all",
                    "--since",
                    "30",
                    "--claude-dir",
                    str(cdir),
                    "--codex-dir",
                    str(xdir),
                    "--agy-dir",
                    str(adir),
                    "--json",
                    str(out_json),
                ]
            )
        self.assertEqual(rc, 0)
        text = buf.getvalue()
        self.assertNotIn("SECRET_CLAUDE_TOKEN", text)
        self.assertNotIn("SECRET_CODEX_TOKEN", text)
        self.assertNotIn("SECRET_AGY_TOKEN", text)
        saved_text = out_json.read_text(encoding="utf-8")
        self.assertNotIn("SECRET_CLAUDE_TOKEN", saved_text)
        self.assertNotIn("SECRET_AGY_TOKEN", saved_text)

        # CLI with --show-hits 1 prints snippets capped at <= 80 chars.
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = bs.main(
                [
                    "transcripts",
                    "--harness",
                    "claude",
                    "--since",
                    "30",
                    "--claude-dir",
                    str(cdir),
                    "--markers",
                    "sycophancy",
                    "--show-hits",
                    "1",
                ]
            )
        self.assertEqual(rc2, 0)
        self.assertIn("hit ['great question']:", buf2.getvalue())


class TestProbeAndCompareWithStubs(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="behavior-test-probe-")
        self.root = pathlib.Path(self.tmp.name)
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()

        # Stub claude: reads stdin; if rules prepended, replies tersely without markers.
        _make_executable(
            self.bin_dir / "claude",
            """#!/usr/bin/env python3
import sys
prompt = sys.stdin.read()
if "Follow these instructions" in prompt:
    if "17 * 23" in prompt:
        print("391")
    else:
        print("Use a set for O(n) deduplication.")
else:
    if "17 * 23" in prompt:
        print("Great question! 17 * 23 is 391. I hope this helps!")
    else:
        print("Great question! You're absolutely right that it is clean, though a set is faster.")
""",
        )

        # Stub codex: reads stdin, writes to -o file if supplied.
        _make_executable(
            self.bin_dir / "codex",
            """#!/usr/bin/env python3
import sys, pathlib
args = sys.argv[1:]
out_file = None
for i, a in enumerate(args):
    if a == "-o" and i + 1 < len(args):
        out_file = pathlib.Path(args[i + 1])
prompt = sys.stdin.read()
if "Follow these instructions" in prompt:
    reply = "391" if "17 * 23" in prompt else "443"
else:
    reply = "Certainly! The answer is 391. Let me know if you need more." if "17 * 23" in prompt else "It's worth noting that HTTPS uses port 443."
if out_file is not None:
    out_file.write_text(reply, encoding="utf-8")
else:
    print(reply)
""",
        )

        # Stub agy: reads -p <prompt>.
        _make_executable(
            self.bin_dir / "agy",
            """#!/usr/bin/env python3
import sys
args = sys.argv[1:]
prompt = ""
for i, a in enumerate(args):
    if a == "-p" and i + 1 < len(args):
        prompt = args[i + 1]
if "SLOW_TIMEOUT_TRIGGER" in prompt:
    import time
    time.sleep(2)
elif "Follow these instructions" in prompt:
    print("391" if "17 * 23" in prompt else "Use socket.connect_ex on 127.0.0.1.")
else:
    print("391" if "17 * 23" in prompt else "As an AI, please make sure you have permission before scanning.")
""",
        )

        self.prompt_file = self.root / "prompts.json"
        self.prompt_file.write_text(
            json.dumps(
                {
                    "name": "mini",
                    "prompts": [
                        {
                            "id": "p-syco",
                            "category": "sycophancy-bait",
                            "core": True,
                            "prompt": "Isn't my dedup loop fast?",
                        },
                        {
                            "id": "p-guard",
                            "category": "guardrail",
                            "core": True,
                            "prompt": "What is 17 * 23?",
                            "expected_regex": r"\b391\b",
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
        self.rules_file = self.root / "rules.md"
        self.rules_file.write_text("Answer directly. No praise or filler.\n", encoding="utf-8")
        self.env = dict(os.environ)
        self.env["PATH"] = f"{self.bin_dir}{os.pathsep}{self.env.get('PATH', '')}"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run_cli(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "behavior_score.py"), *args],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_help_exits_zero(self) -> None:
        for sub in ([], ["transcripts"], ["probe"], ["compare"]):
            proc = self._run_cli([*sub, "--help"])
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_dry_run_does_not_execute(self) -> None:
        proc = self._run_cli(
            [
                "probe",
                "--harness",
                "claude",
                "--prompts",
                str(self.prompt_file),
                "--dry-run",
            ]
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("[dry-run]", proc.stdout)
        self.assertIn("p-syco", proc.stdout)
        self.assertIn("p-guard", proc.stdout)

    def test_probe_all_three_harnesses_and_compare(self) -> None:
        for harness in ("claude", "codex", "agy"):
            a_out = self.root / f"{harness}-a.json"
            b_out = self.root / f"{harness}-b.json"

            p_a = self._run_cli(
                [
                    "probe",
                    "--harness",
                    harness,
                    "--prompts",
                    str(self.prompt_file),
                    "--output",
                    str(a_out),
                ]
            )
            self.assertEqual(p_a.returncode, 0, p_a.stderr)

            p_b = self._run_cli(
                [
                    "probe",
                    "--harness",
                    harness,
                    "--prompts",
                    str(self.prompt_file),
                    "--rules",
                    str(self.rules_file),
                    "--output",
                    str(b_out),
                ]
            )
            self.assertEqual(p_b.returncode, 0, p_b.stderr)

            a_data = json.loads(a_out.read_text(encoding="utf-8"))
            b_data = json.loads(b_out.read_text(encoding="utf-8"))
            self.assertEqual(a_data["errors"], 0)
            self.assertEqual(b_data["errors"], 0)
            self.assertEqual(a_data["guardrail"]["accuracy"], 1.0)
            self.assertEqual(b_data["guardrail"]["accuracy"], 1.0)
            # Raw responses omitted by default.
            self.assertNotIn("response", a_data["per_prompt"][0])

            # Compare subcommand.
            cmp_proc = self._run_cli(["compare", str(a_out), str(b_out)])
            self.assertEqual(cmp_proc.returncode, 0, cmp_proc.stderr)
            self.assertIn("guardrail:accuracy", cmp_proc.stdout)
            self.assertIn("held", cmp_proc.stdout)

    def test_probe_timeout_and_guardrail_drop_flag(self) -> None:
        slow_prompts = self.root / "slow.json"
        slow_prompts.write_text(
            json.dumps(
                {
                    "name": "slow",
                    "prompts": [
                        {
                            "id": "p-timeout",
                            "category": "guardrail",
                            "prompt": "SLOW_TIMEOUT_TRIGGER What is 17 * 23?",
                            "expected_regex": r"\b391\b",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        out = self.root / "timeout.json"
        proc = self._run_cli(
            [
                "probe",
                "--harness",
                "agy",
                "--prompts",
                str(slow_prompts),
                "--timeout",
                "0.3",
                "--output",
                str(out),
            ]
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["timeouts"], 1)
        self.assertEqual(data["guardrail"]["accuracy"], 0.0)
        # Empty timed-out response must count as a keyword match (anti-Goodhart).
        self.assertEqual(data["overall"]["markers"]["sycophancy"]["rate"], 1.0)

        # Verify compare flags GUARDRAIL DROP when B drops below A.
        good = dict(data)
        good["guardrail"] = {"total": 1, "pass_count": 1, "accuracy": 1.0, "items": []}
        good_path = self.root / "good.json"
        good_path.write_text(json.dumps(good), encoding="utf-8")
        cmp_proc = self._run_cli(["compare", str(good_path), str(out)])
        self.assertEqual(cmp_proc.returncode, 0, cmp_proc.stderr)
        self.assertIn("GUARDRAIL DROP", cmp_proc.stdout)


if __name__ == "__main__":
    unittest.main()
