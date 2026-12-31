"""Unit tests for list_peers.py: parsing fixture session files for claude, codex, and agy."""
import json
import os
import sqlite3
import sys
import unittest
from pathlib import Path

from helpers import IsolatedTestCase, SCRIPTS_DIR

sys.path.insert(0, str(SCRIPTS_DIR))
import list_peers  # noqa: E402


class TestListPeers(IsolatedTestCase):
    def test_help_mentions_hosts_and_host(self):
        res = self.run_script("list_peers.py", "--help")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("--hosts", res.stdout)
        self.assertIn("--host", res.stdout)

    def test_claude_live_and_recent_fixture_parsing(self):
        cwd = str(self.tmp / "repo")
        live_sid = "aaaa1111-2222-3333-4444-555555555555"
        stopped_sid = "bbbb1111-2222-3333-4444-555555555555"
        proj = cwd.replace("/", "-").replace(".", "-")
        proj_dir = self.home / ".claude" / "projects" / proj
        proj_dir.mkdir(parents=True)

        # Live session transcript: custom-title should override ai-title, latest model picked.
        (proj_dir / f"{live_sid}.jsonl").write_text(
            "\n".join([
                json.dumps({"type": "ai-title", "aiTitle": "Auto Title"}),
                json.dumps({"type": "custom-title", "customTitle": "Pinned Tab"}),
                json.dumps({"type": "assistant", "message": {"model": "claude-opus-5-5"}}),
            ]) + "\n",
            encoding="utf-8",
        )
        # Stopped recent session transcript.
        (proj_dir / f"{stopped_sid}.jsonl").write_text(
            "\n".join([
                json.dumps({"type": "ai-title", "aiTitle": "Old Session"}),
                json.dumps({"type": "assistant", "message": {"model": "claude-sonnet-5-5"}}),
            ]) + "\n",
            encoding="utf-8",
        )

        # Live session file using our own live PID, plus a dead PID that must be ignored.
        sess_dir = self.home / ".claude" / "sessions"
        sess_dir.mkdir(parents=True)
        (sess_dir / f"{os.getpid()}.json").write_text(
            json.dumps({"sessionId": live_sid, "name": "peer-live", "cwd": cwd, "status": "waiting"}),
            encoding="utf-8",
        )
        (sess_dir / "99999999.json").write_text(
            json.dumps({"sessionId": "dead-sid", "name": "peer-dead", "cwd": cwd, "status": "idle"}),
            encoding="utf-8",
        )

        res = self.run_script("list_peers.py", "--no-orca", "--recent", "2", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        peers = json.loads(res.stdout)["peers"]
        by_id = {p["id"]: p for p in peers if p["harness"] == "claude"}

        self.assertIn(live_sid, by_id)
        self.assertNotIn("dead-sid", by_id)
        self.assertEqual(by_id[live_sid]["title"], "Pinned Tab")
        self.assertEqual(by_id[live_sid]["model"], "claude-opus-5-5")
        self.assertEqual(by_id[live_sid]["address"], "peer-live")
        self.assertEqual(by_id[live_sid]["status"], "waiting")
        self.assertTrue(by_id[live_sid]["live"])

        self.assertIn(stopped_sid, by_id)
        self.assertEqual(by_id[stopped_sid]["title"], "Old Session")
        self.assertEqual(by_id[stopped_sid]["model"], "claude-sonnet-5-5")
        self.assertFalse(by_id[stopped_sid]["live"])

    def test_codex_rollout_and_session_index_parsing(self):
        tid1 = "11111111-aaaa-bbbb-cccc-000000000001"
        tid2 = "22222222-aaaa-bbbb-cccc-000000000002"
        codex_dir = self.home / ".codex"
        sess_dir = codex_dir / "sessions" / "2026" / "12" / "03"
        sess_dir.mkdir(parents=True)

        (codex_dir / "session_index.jsonl").write_text(
            json.dumps({"id": tid1, "thread_name": "Indexed Codex Thread"}) + "\n",
            encoding="utf-8",
        )

        rollout1 = sess_dir / f"rollout-2026-12-03T10-00-00-{tid1}.jsonl"
        rollout1.write_text(
            "\n".join([
                json.dumps({"type": "session_meta", "payload": {"id": tid1, "cwd": "/work/proj1"}}),
                json.dumps({"type": "turn_context", "payload": {"model": "gpt-6.2-sol", "effort": "high"}}),
                json.dumps({"type": "event_msg", "payload": {"type": "task_started"}}),
            ]) + "\n",
            encoding="utf-8",
        )

        rollout2 = sess_dir / f"rollout-2026-12-03T11-00-00-{tid2}.jsonl"
        rollout2.write_text(
            "\n".join([
                json.dumps({"type": "session_meta", "payload": {"id": tid2, "cwd": "/work/proj2"}}),
                json.dumps({"type": "turn_context", "payload": {"model": "gpt-6.2-astra", "effort": "medium"}}),
                json.dumps({
                    "type": "response_item",
                    "payload": {
                        "type": "message",
                        "role": "user",
                        "content": [
                            {"text": "# AGENTS.md instructions here"},
                            {"text": "<environment_context>ignore</environment_context>"},
                            {"text": "Fix the login retry loop"},
                        ],
                    },
                }),
                json.dumps({"type": "event_msg", "payload": {"type": "task_started"}}),
                json.dumps({"type": "event_msg", "payload": {"type": "task_complete"}}),
            ]) + "\n",
            encoding="utf-8",
        )

        # Direct parser checks (in_turn, title preference, prompt filtering).
        info1 = list_peers.parse_codex_rollout(str(rollout1), {tid1: "Indexed Codex Thread"})
        self.assertTrue(info1["in_turn"])
        self.assertEqual(info1["model"], "gpt-6.2-sol (high)")
        self.assertEqual(info1["title"], "Indexed Codex Thread")

        info2 = list_peers.parse_codex_rollout(str(rollout2), {tid1: "Indexed Codex Thread"})
        self.assertFalse(info2["in_turn"])
        self.assertEqual(info2["model"], "gpt-6.2-astra (medium)")
        self.assertEqual(info2["title"], "Fix the login retry loop")

        # Subprocess CLI with --recent picks up both fixture rollouts.
        res = self.run_script("list_peers.py", "--no-orca", "--recent", "5", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        codex_peers = {p["id"]: p for p in json.loads(res.stdout)["peers"] if p["harness"] == "codex"}
        self.assertIn(tid1, codex_peers)
        self.assertIn(tid2, codex_peers)
        self.assertEqual(codex_peers[tid1]["title"], "Indexed Codex Thread")
        self.assertEqual(codex_peers[tid2]["title"], "Fix the login retry loop")

    def test_agy_sqlite_and_annotation_fixture_parsing(self):
        app_dir = self.home / ".gemini" / "antigravity-cli"
        (app_dir / "conversations").mkdir(parents=True)
        (app_dir / "annotations").mkdir(parents=True)

        cid1 = "cccc1111-2222-3333-4444-555555555555"
        cid2 = "dddd1111-2222-3333-4444-555555555555"

        # Build conversation_summaries.db
        sconn = sqlite3.connect(app_dir / "conversation_summaries.db")
        sconn.execute(
            "CREATE TABLE conversation_summaries "
            "(conversation_id TEXT, title TEXT, workspace_uris TEXT, status TEXT, not_fully_idle INT, last_modified_time INT)"
        )
        sconn.execute(
            "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?)",
            (cid1, "Agy Neon Chat", json.dumps(["file:///work/my%20repo"]), "IDLE", 0, 200),
        )
        sconn.execute(
            "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?)",
            (cid2, "", json.dumps(["file:///work/orch-repo"]), "IDLE", 0, 100),
        )
        sconn.commit()
        sconn.close()

        # Fallback title from annotations/<cid2>.pbtxt
        (app_dir / "annotations" / f"{cid2}.pbtxt").write_text('title: "Annotated Orch"\n', encoding="utf-8")

        # Build conversations/<cid>.db with gen_metadata blobs
        for cid, blob in (
            (cid1, b"\x08\x01Gemini 4 Neon (High)\x10\x02"),
            (cid2, b"\x08\x01Orchestrator (Neon)\x10\x02"),
        ):
            cconn = sqlite3.connect(app_dir / "conversations" / f"{cid}.db")
            cconn.execute("CREATE TABLE gen_metadata (idx INT, data BLOB)")
            cconn.execute("INSERT INTO gen_metadata VALUES (1, ?)", (blob,))
            cconn.commit()
            cconn.close()

        # Direct summary check for annotation fallback.
        title2, cwd2, _, _ = list_peers.agy_summary_for_conv(str(app_dir), cid2)
        self.assertEqual(title2, "Annotated Orch")
        self.assertEqual(cwd2, "/work/orch-repo")

        res = self.run_script("list_peers.py", "--no-orca", "--recent", "5", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        agy_peers = {p["id"]: p for p in json.loads(res.stdout)["peers"] if p["harness"] == "agy"}
        self.assertIn(cid1, agy_peers)
        self.assertIn(cid2, agy_peers)
        self.assertEqual(agy_peers[cid1]["model"], "gemini-4-neon-high")
        self.assertEqual(agy_peers[cid1]["cwd"], "/work/my repo")
        self.assertEqual(agy_peers[cid1]["title"], "Agy Neon Chat")
        self.assertEqual(agy_peers[cid2]["model"], "gemini-pro-orchestrator-neon")

    def test_agy_model_comes_from_the_selected_field_not_the_catalog(self):
        def field(number, data):
            tag = number << 3 | 2
            head = bytes([tag]) if tag < 128 else bytes([tag & 127 | 128, tag >> 7])
            return head + bytes([len(data)]) + data

        catalog = field(1, field(2, b"Gemini Carbon (High)") + field(3, b"gemini-3.5-flash-lite"))
        blob = catalog + field(3, field(28, b"gemini-helium-low"))
        self.assertEqual(list_peers.agy_model_from_metadata(blob), "gemini-helium-low")
        labelled = field(1, field(2, b"Gemini Carbon (High)") + field(21, b"Gemini Neon (High)"))
        self.assertEqual(list_peers.agy_model_from_metadata(labelled), "gemini-4-neon-high")
        self.assertIsNone(list_peers.agy_model_from_metadata(b"\xff\xff"))

    def test_last_record_reads_backwards_and_skips_lines_that_only_mention_the_key(self):
        path = self.tmp / "t.jsonl"
        path.write_text("\n".join(json.dumps(r) for r in (
            {"type": "custom-title", "customTitle": "Old"},
            {"type": "custom-title", "customTitle": "New"},
            {"type": "ai-title", "aiTitle": "Ignored"},
            {"type": "assistant", "message": {"model": "claude-opus-5-6"}},
            {"type": "user", "toolUseResult": {"model": "not-this", "kind": "custom-title"}},
            {"type": "assistant", "message": {"model": "<synthetic>"}},
        )) + '\n{"type":"custom-title","customT', encoding="utf-8")
        self.assertEqual(list_peers.claude_meta_from_transcript(str(path)), ("New", "claude-opus-5-6"))
        path.write_text("", encoding="utf-8")
        self.assertEqual(list_peers.claude_meta_from_transcript(str(path)), (None, None))

    def test_quota_reads_fixtures_and_stubbed_agy(self):
        # Claude quota fixture
        (self.home / ".claude.json").write_text(
            json.dumps({
                "cachedUsageUtilization": {
                    "utilization": {
                        "five_hour": {"utilization": 25},
                        "seven_day": {"utilization": 40, "resets_at": "2026-12-07T00:00:00Z"},
                    }
                }
            }),
            encoding="utf-8",
        )
        # Codex rollout rate_limits fixture
        sess_dir = self.home / ".codex" / "sessions" / "2026" / "12" / "03"
        sess_dir.mkdir(parents=True)
        (sess_dir / "rollout-q.jsonl").write_text(
            json.dumps({
                "type": "event_msg",
                "payload": {
                    "rate_limits": {
                        "plan_type": "pro",
                        "primary": {"used_percent": 12.5, "resets_at": 1796600000},
                    }
                },
            }) + "\n",
            encoding="utf-8",
        )
        # Stubbed agy /usage
        agy_resp = {
            "command": {
                "data": {
                    "groups": [{
                        "name": "Gemini",
                        "buckets": [{
                            "id": "gemini-weekly",
                            "window": "7d",
                            "remaining_fraction": 0.82,
                            "reset_time": "2026-12-10T00:00:00Z",
                        }],
                    }]
                }
            }
        }
        self.install_stub("agy", f"cat <<'EOF'\n{json.dumps(agy_resp)}\nEOF\n")

        res = self.run_script("list_peers.py", "--no-orca", "--quota", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        quotas = json.loads(res.stdout)["quotas"]
        self.assertEqual(quotas["claude"]["five_hour_remaining_pct"], 75)
        self.assertEqual(quotas["claude"]["seven_day_remaining_pct"], 60)
        self.assertEqual(quotas["codex"]["weekly_remaining_pct"], 87.5)
        self.assertEqual(quotas["agy"]["gemini-weekly"]["remaining_pct"], 82.0)


if __name__ == "__main__":
    unittest.main()
