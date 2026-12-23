"""Tests for latest_model.py and the scripts that ask it for a Claude version."""
import json
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from helpers import IsolatedTestCase, SCRIPTS_DIR

sys.path.insert(0, str(SCRIPTS_DIR))
import latest_model  # noqa: E402

PAGE = """# Models
claude-opus-9-9 appears before the lineup
## Latest models
| `claude-fable-5-2` | `claude-opus-5-6` | `claude-opus-5-10` | `claude-sonnet-5-6` | `claude-haiku-5-5` |
## All models
| claude-opus-7 (limited) |
"""
AGY = "claude-opus-5-5-low\tClaude Opus 5.5 (Low)\nclaude-opus-5-5-high\tx\nclaude-opus-5-high\tx\nclaude-sonnet-5-5-medium\tx\n"


class TestLatestModel(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.page = self.tmp / "models.md"
        self.page.write_text(PAGE, encoding="utf-8")
        self.cache = self.home / ".cache/agent-comms/latest-models.json"
        self.url = {"CLAUDE_MODELS_URL": self.page.as_uri()}
        self.gone = {"CLAUDE_MODELS_URL": (self.tmp / "missing.md").as_uri()}

    def age_cache(self):
        data = json.loads(self.cache.read_text())
        for entry in data.values():
            entry["at"] = time.time() - 10 * latest_model.TTL
        self.cache.write_text(json.dumps(data))

    def test_versions_compare_as_numbers_and_dates_are_ignored(self):
        got = latest_model.newest("claude-opus-5-6 claude-opus-5-10 claude-opus-5 claude-opus-4-20250514")
        self.assertEqual(got, {"opus": "claude-opus-5-10"})
        self.assertEqual(latest_model.newest("claude-opus-4-20250514"), {})

    def test_reads_only_the_current_lineup(self):
        res = self.run_python("latest_model.py", "opus", env=self.url)
        self.assertEqual(res.stdout.strip(), "claude-opus-5-10")

    def test_cache_then_last_known_then_alias(self):
        res = self.run_python("latest_model.py", "opus", env=self.gone)
        self.assertEqual((res.returncode, res.stdout.strip()), (0, "opus"))
        self.assertIn("own alias", res.stderr)
        self.run_python("latest_model.py", "opus", env=self.url)
        res = self.run_python("latest_model.py", "sonnet", env=self.gone)
        self.assertEqual((res.stdout.strip(), res.stderr), ("claude-sonnet-5-6", ""))
        self.age_cache()
        res = self.run_python("latest_model.py", "opus", env=self.gone)
        self.assertEqual(res.stdout.strip(), "claude-opus-5-10")
        self.assertIn("last known", res.stderr)

    def test_agy_list_and_its_absence(self):
        res = self.run_python("latest_model.py", "--agy", "opus")
        self.assertEqual(res.returncode, 1)
        self.install_stub("agy", f"printf '%s' '{AGY}'\n")
        res = self.run_python("latest_model.py", "--agy", "opus")
        self.assertEqual(res.stdout.strip(), "claude-opus-5-5")

    def test_run_lane_resolves_at_launch_and_records_what_was_asked(self):
        self.install_stub("claude", 'echo "$@" > "$HOME/claude-args"\n')
        self.install_stub("agy", f'[ "$1" = models ] && {{ printf "%s" "{AGY}"; exit 0; }}\necho "$@" > "$HOME/agy-args"\n')
        brief = self.tmp / "brief.md"
        brief.write_text("x\n", encoding="utf-8")
        for vendor, model, effort, ran in (("claude", "opus", "high", "claude-opus-5-10"),
                                           ("agy", "agy-sonnet", "medium", "claude-sonnet-5-5-medium"),
                                           ("claude", "claude-opus-5-5", "low", "claude-opus-5-5")):
            with self.subTest(vendor=vendor, model=model):
                res = self.run_script("run_lane.sh", vendor, model, effort, str(self.tmp), f"l-{vendor}-{effort}",
                                      str(brief), env=self.url)
                self.assertEqual(res.returncode, 0, res.stderr)
                run = res.stdout.splitlines()[0]
                self.assertEqual(Path(run, "model.txt").read_text().strip(), f"{model} {effort}")
                self.assertEqual(Path(run, "model-id.txt").read_text().strip(), ran)
                self.assertIn(f"--model {ran} ", (self.home / f"{vendor}-args").read_text())


class TestAgyBridgeClaude(unittest.TestCase):
    def test_short_names_and_resumes_take_the_newest(self):
        import agy_bridge
        with mock.patch.object(latest_model, "latest", side_effect=lambda f, s: f"claude-{f}-6-1"):
            norm = agy_bridge.normalize_agy_model
            self.assertEqual(norm("agy-opus"), "claude-opus-6-1-high")
            self.assertEqual(norm("agy-sonnet-low"), "claude-sonnet-6-1-low")
            self.assertEqual(norm("Claude Opus 5.5 (Medium)", strict=False), "claude-opus-6-1-medium")
            self.assertEqual(norm("claude-opus-5-5-high"), "claude-opus-5-5-high")


if __name__ == "__main__":
    unittest.main()
