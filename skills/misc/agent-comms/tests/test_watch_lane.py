"""Unit tests for watch_lane.py: event formatting for claude, codex, and agy streams."""
import json
import sys
import unittest

from helpers import IsolatedTestCase, SCRIPTS_DIR

sys.path.insert(0, str(SCRIPTS_DIR))
import watch_lane  # noqa: E402


class TestWatchLane(IsolatedTestCase):
    def test_claude_stream_formatting(self):
        lines = []
        w = watch_lane.LaneWatcher("claude", "tools", emit=lines.append)
        events = [
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Starting build\nstep 1"}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "input": {"command": "rg foo src/"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "input": {"command": "pytest tests/"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True}]}},
            {"type": "result", "is_error": True, "result": "Usage limit hit"},
        ]
        for ev in events:
            w.handle(ev)

        self.assertEqual(lines, [
            "TOOLS says: Starting build step 1",
            "TOOLS command failed (exit error): pytest tests/",
            "TOOLS ERROR: Usage limit hit",
        ])

    def test_claude_refusal_is_reported_once_with_category(self):
        lines = []
        w = watch_lane.LaneWatcher("claude", "re", emit=lines.append)
        w.handle({"type": "assistant", "message": {"content": [], "stop_reason": "refusal",
                                                   "stop_details": {"type": "refusal", "category": "cyber"}}})
        w.handle({"type": "result", "is_error": False, "stop_reason": "refusal", "safety_stops": 1})
        self.assertEqual(len(lines), 1)
        self.assertIn("REFUSED", lines[0])
        self.assertIn("category cyber", lines[0])

        lines.clear()
        w2 = watch_lane.LaneWatcher("claude", "re", emit=lines.append)
        w2.handle({"type": "result", "is_error": False, "stop_reason": "end_turn", "safety_stops": 2})
        self.assertEqual(lines, ["RE REFUSED by safeguards (2 safety stop(s) this turn): "
                                 "reroute this step, do not resume with a reworded brief"])
        w2.handle({"type": "result", "is_error": False, "stop_reason": "end_turn", "safety_stops": 0})
        self.assertEqual(len(lines), 1)

    def test_codex_stream_formatting(self):
        lines = []
        w = watch_lane.LaneWatcher("codex", "study", emit=lines.append)
        events = [
            {"type": "item.completed", "item": {"type": "command_execution", "command": "bash -lc 'grep foo a.txt'", "exit_code": 1}},
            {"type": "item.completed", "item": {"type": "command_execution", "command": "bash -lc 'make test'", "exit_code": 0}},
            {"type": "item.completed", "item": {"type": "command_execution", "command": "bash -lc 'make build'", "exit_code": 2}},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "Build failed; fixing."}},
            {"type": "turn.failed", "error": {"message": "context exceeded"}},
        ]
        for ev in events:
            w.handle(ev)

        self.assertEqual(lines[0], "STUDY command failed (exit 2): bash -lc 'make build'")
        self.assertEqual(lines[1], "STUDY says: Build failed; fixing.")
        self.assertTrue(lines[2].startswith("STUDY ERROR: "))
        self.assertIn("context exceeded", lines[2])
        self.assertEqual(len(lines), 3)

    def test_agy_stream_formatting(self):
        lines = []
        w = watch_lane.LaneWatcher("agy", "infra", emit=lines.append)
        events = [
            {"step_update": {"step_type": "agent_response", "step_index": 3, "text_delta": "Hello ", "state": "RUNNING"}},
            {"step_update": {"step_type": "agent_response", "step_index": 3, "text_delta": "world!", "state": "DONE"}},
            {"step_update": {"step_type": "tool", "state": "DONE", "tool_info": {"parameters": {"CommandLine": "grep -rn foo ."}, "output": "Command exited with code 1"}}},
            {"step_update": {"step_type": "tool", "state": "DONE", "tool_info": {"parameters": {"CommandLine": "npm test"}, "output": "Command exited with code 1"}}},
            {"event": "result", "result": {"status": "SUCCESS"}},
            {"event": "result", "result": {"status": "ERROR", "message": "boom"}},
        ]
        for ev in events:
            w.handle(ev)

        self.assertEqual(lines[0], "INFRA says: Hello world!")
        self.assertEqual(lines[1], "INFRA command failed (exit 1): npm test")
        self.assertTrue(lines[2].startswith("INFRA ERROR: "))
        self.assertIn("boom", lines[2])
        self.assertEqual(len(lines), 3)

    def test_unsupported_vendor_rejected(self):
        with self.assertRaises(ValueError):
            watch_lane.LaneWatcher("unknown-vendor", "x")

    def test_cli_processes_fixture_run_dir_and_exits_on_dead_pid(self):
        run = self.tmp / "demo-20261203-100000"
        run.mkdir()
        (run / "vendor.txt").write_text("claude\n", encoding="utf-8")
        (run / "pid.txt").write_text("99999999\n", encoding="utf-8")
        (run / "exit.txt").write_text("0\n", encoding="utf-8")
        (run / "events.jsonl").write_text(
            "not valid json\n"
            + json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "All done."}]}})
            + "\n",
            encoding="utf-8",
        )

        res = self.run_script("watch_lane.py", str(run), timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)
        out_lines = [l.strip() for l in res.stdout.splitlines() if l.strip()]
        self.assertEqual(out_lines, ["DEMO says: All done.", "DEMO finished, exit 0"])

        # --from-end skips existing lines and still reports exit.
        res_end = self.run_script("watch_lane.py", str(run), "custom", "--from-end", timeout=10)
        self.assertEqual(res_end.returncode, 0, res_end.stderr)
        self.assertEqual(res_end.stdout.strip(), "CUSTOM finished, exit 0")


if __name__ == "__main__":
    unittest.main()
