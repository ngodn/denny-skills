"""Unit tests for lane_usage.py: window math and session size from fixture streams."""
import json
import os
import time
import unittest

from helpers import IsolatedTestCase


def write_jsonl(path, records):
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")


class TestLaneUsage(IsolatedTestCase):
    def make_run(self, root, lane, stamp, records, model="opus high", mtime=None):
        run = root / "work" / "agents" / f"{lane}-{stamp}"
        run.mkdir(parents=True, exist_ok=True)
        (run / "model.txt").write_text(model + "\n", encoding="utf-8")
        ev = run / "events.jsonl"
        write_jsonl(ev, records)
        if mtime is not None:
            os.utime(ev, (mtime, mtime))
        return run

    def test_context_wake_cost_and_window_from_small_stream(self):
        root = self.tmp / "proj"
        now = time.time()
        # Rate limit event is on line 1 of a small file, guarding against tail_bytes skipping line 1.
        run = self.make_run(
            root,
            "builder",
            "20261203-100000",
            [
                {
                    "type": "rate_limit_event",
                    "rate_limit_info": {
                        "unifiedWindows": {
                            "five_hour": {"utilization": 0.42, "resetsAt": int(now + 3600)},
                            "seven_day": {"utilization": 0.65, "resetsAt": int(now + 86400)},
                        }
                    },
                },
                {
                    "type": "assistant",
                    "message": {
                        "usage": {
                            "input_tokens": 1000,
                            "cache_read_input_tokens": 20000,
                            "cache_creation_input_tokens": 50000,
                        }
                    },
                },
                {
                    "type": "assistant",
                    "message": {
                        "usage": {
                            "input_tokens": 2500,
                            "cache_read_input_tokens": 280000,
                            "cache_creation_input_tokens": 17500,
                        }
                    },
                },
                {"type": "result", "total_cost_usd": 1.75},
            ],
        )

        # --context prints last assistant usage total (2500 + 280000 + 17500 = 300000).
        ctx = self.run_script("lane_usage.py", "--context", str(run))
        self.assertEqual(ctx.returncode, 0, ctx.stderr)
        self.assertEqual(ctx.stdout.strip(), "300000")

        # --json reports both windows and lane stats accurately.
        js = self.run_script("lane_usage.py", str(root), "--json")
        self.assertEqual(js.returncode, 0, js.stderr)
        data = json.loads(js.stdout)
        self.assertAlmostEqual(data["windows"]["five_hour"]["utilization"], 0.42)
        self.assertAlmostEqual(data["windows"]["seven_day"]["utilization"], 0.65)
        self.assertEqual(len(data["lanes"]), 1)
        lane = data["lanes"][0]
        self.assertEqual(lane["lane"], "builder")
        self.assertEqual(lane["context"], 300000)
        self.assertEqual(lane["wake"], 50000)
        self.assertAlmostEqual(lane["cost"], 1.75)

        # --line flags lanes exceeding --fresh-above (default 250000).
        line = self.run_script("lane_usage.py", str(root), "--line")
        self.assertEqual(line.returncode, 0, line.stderr)
        self.assertIn("five-hour 42%", line.stdout)
        self.assertIn("week 65%", line.stdout)
        self.assertIn("restart fresh: builder", line.stdout)

        # --check passes below threshold and exits 1 when over threshold.
        ok = self.run_script("lane_usage.py", str(root), "--check", "0.85", "0.90")
        self.assertEqual(ok.returncode, 0, ok.stdout)
        self.assertIn("usage ok", ok.stdout)

        over_5h = self.run_script("lane_usage.py", str(root), "--check", "0.40", "0.90")
        self.assertEqual(over_5h.returncode, 1)
        self.assertIn("five-hour", over_5h.stdout)

        over_wk = self.run_script("lane_usage.py", str(root), "--check", "0.85", "0.60")
        self.assertEqual(over_wk.returncode, 1)
        self.assertIn("week", over_wk.stdout)

    def test_cached_claude_json_wins_when_newer_than_stream(self):
        root = self.tmp / "proj2"
        older = time.time() - 600
        self.make_run(
            root,
            "oldlane",
            "20261203-090000",
            [
                {
                    "type": "rate_limit_event",
                    "rate_limit_info": {
                        "unifiedWindows": {
                            "five_hour": {"utilization": 0.10, "resetsAt": int(older + 3600)},
                            "seven_day": {"utilization": 0.20, "resetsAt": int(older + 86400)},
                        }
                    },
                }
            ],
            mtime=older,
        )
        # Newer ~/.claude.json uses 0..100 percentages.
        (self.home / ".claude.json").write_text(
            json.dumps({
                "cachedUsageUtilization": {
                    "fetchedAtMs": int((older + 300) * 1000),
                    "utilization": {
                        "five_hour": {"utilization": 88, "resets_at": "2026-12-03T18:00:00+00:00"},
                        "seven_day": {"utilization": 73, "resets_at": "2026-12-07T00:00:00+00:00"},
                    },
                }
            }),
            encoding="utf-8",
        )

        js = self.run_script("lane_usage.py", str(root), "--json")
        self.assertEqual(js.returncode, 0, js.stderr)
        win = json.loads(js.stdout)["windows"]
        self.assertAlmostEqual(win["five_hour"]["utilization"], 0.88)
        self.assertAlmostEqual(win["seven_day"]["utilization"], 0.73)

        # CLAUDE_CONFIG_DIR redirects where .claude.json is read from.
        alt = self.tmp / "alt-claude"
        alt.mkdir()
        (alt / ".claude.json").write_text(
            json.dumps({
                "cachedUsageUtilization": {
                    "fetchedAtMs": int((older + 500) * 1000),
                    "utilization": {
                        "five_hour": {"utilization": 15, "resets_at": "2026-12-03T18:00:00+00:00"},
                        "seven_day": {"utilization": 25, "resets_at": "2026-12-07T00:00:00+00:00"},
                    },
                }
            }),
            encoding="utf-8",
        )
        js_alt = self.run_script(
            "lane_usage.py", str(root), "--json", env={"CLAUDE_CONFIG_DIR": str(alt)},
        )
        self.assertEqual(js_alt.returncode, 0, js_alt.stderr)
        win_alt = json.loads(js_alt.stdout)["windows"]
        self.assertAlmostEqual(win_alt["five_hour"]["utilization"], 0.15)
        self.assertAlmostEqual(win_alt["seven_day"]["utilization"], 0.25)


if __name__ == "__main__":
    unittest.main()
