"""CLI contract tests: executable bits, fast side-effect-free --help, and arg validation."""
import os
import unittest

from helpers import IsolatedTestCase, SCRIPTS_DIR

MANAGED_SCRIPTS = sorted(
    p.name for p in SCRIPTS_DIR.iterdir()
    if p.is_file() and p.name != "run_lane.sh"
)


class TestCliContract(IsolatedTestCase):
    def test_all_scripts_executable(self):
        self.assertGreaterEqual(len(MANAGED_SCRIPTS), 16)
        for name in MANAGED_SCRIPTS:
            with self.subTest(script=name):
                path = SCRIPTS_DIR / name
                self.assertTrue(os.access(path, os.X_OK), f"{name} is not executable")

    def test_help_flags_exit_zero_without_side_effects(self):
        for name in MANAGED_SCRIPTS:
            for flag in ("-h", "--help"):
                with self.subTest(script=name, flag=flag):
                    before = sorted(p.relative_to(self.home) for p in self.home.rglob("*"))
                    res = self.run_script(name, flag, timeout=5)
                    after = sorted(p.relative_to(self.home) for p in self.home.rglob("*"))
                    self.assertEqual(res.returncode, 0, f"{name} {flag}: stderr={res.stderr!r}")
                    self.assertTrue(res.stdout.strip(), f"{name} {flag} produced empty output")
                    self.assertEqual(before, after, f"{name} {flag} modified HOME: {after}")

    def test_invalid_arguments_fail_cleanly_without_tracebacks(self):
        cases = [
            ("watch_lane.py", ()),
            ("watch_lane.py", ("--bogus",)),
            ("watch_sessions.py", ("--stall-minutes",)),
            ("watch_sessions.py", ("--stall-minutes", "notanumber")),
            ("watch_sessions.py", ("--bogus",)),
            ("list_peers.py", ("--bogus",)),
            ("list_peers.py", ("--host",)),
            ("list_peers.py", ("--recent", "abc")),
            ("orca_lane.py", ()),
            ("orca_lane.py", ("start", "/tmp/x", "claude")),
            ("orca_env.py", ("send",)),
            ("orca_env.py", ("send", "--wait")),
            ("orca_env.py", ("send", "--wait", "abc", "t1", "hi")),
            ("mail.py", ("bogus",)),
            ("mail.py", ("send",)),
            ("mail.py", ("send", "peer", "hi", "--from")),
            ("mail.py", ("read", "--bogus")),
            ("mail.py", ("watch", "--timeout", "bad")),
            ("agy_bridge.py", ("bogus",)),
            ("agy_bridge.py", ("deliver",)),
            ("agy_bridge.py", ("deliver", "--timeout", "bad", "box")),
            ("agy_bridge.py", ("daemon", "bogus", "box")),
            ("remote.py", ("remove",)),
            ("lane_guard.sh", ()),
            ("lane_guard.sh", ("status",)),
            ("lane_guard.sh", ("arm", str(self.tmp))),
            ("lane_guard.sh", ("arm", str(self.tmp), "lane1", "--max-five-hour")),
            ("lane_handoff.sh", ()),
            ("lane_handoff.sh", ("path", str(self.tmp))),
            ("mailwake.sh", ()),
            ("mailwake.sh", (str(self.tmp),)),
            ("resource_lock.sh", ()),
            ("resource_lock.sh", ("--who",)),
            ("resource_lock.sh", ("gpu", "--wait")),
            ("run_lane_unit.sh", ()),
            ("run_lane_unit.sh", ("claude", "opus")),
            ("leadwatch.sh", ("--units",)),
            ("leadwatch.sh", ("--bogus",)),
        ]
        for script_name, args in cases:
            with self.subTest(script=script_name, args=args):
                res = self.run_script(script_name, *args, timeout=5)
                self.assertEqual(
                    res.returncode,
                    2,
                    f"{script_name} {args}: expected rc=2, got {res.returncode} (stdout={res.stdout!r} stderr={res.stderr!r})",
                )
                self.assertNotIn("Traceback (most recent call last)", res.stderr)
                self.assertNotIn("unbound variable", res.stderr)


if __name__ == "__main__":
    unittest.main()
