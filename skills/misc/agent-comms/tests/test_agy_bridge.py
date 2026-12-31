"""Unit tests for agy_bridge.py: argument handling, model aliases, and refusal list."""
import contextlib
import io
import json
import sys
import unittest

from helpers import IsolatedTestCase, SCRIPTS_DIR

sys.path.insert(0, str(SCRIPTS_DIR))
import agy_bridge  # noqa: E402


class TestAgyBridge(IsolatedTestCase):
    def test_model_normalization_and_efforts(self):
        self.assertEqual(agy_bridge.normalize_agy_model(None), "gemini-4-neon-high")
        self.assertEqual(agy_bridge.normalize_agy_model("unknown"), "gemini-4-neon-high")
        self.assertEqual(agy_bridge.normalize_agy_model("neon"), "gemini-4-neon-high")
        self.assertEqual(agy_bridge.normalize_agy_model("neon-medium"), "gemini-4-neon-medium")
        self.assertEqual(agy_bridge.normalize_agy_model("carbon"), "gemini-4-carbon-medium")
        self.assertEqual(agy_bridge.normalize_agy_model("hydrogen-low"), "gemini-4-hydrogen-low")
        self.assertEqual(agy_bridge.normalize_agy_model("orch"), "gemini-pro-orchestrator-neon")
        self.assertEqual(agy_bridge.normalize_agy_model("orch-carbon"), "gemini-pro-orchestrator")
        self.assertEqual(agy_bridge.normalize_agy_model("helium"), "gemini-helium-medium")
        self.assertEqual(agy_bridge.normalize_agy_model("helium-low"), "gemini-helium-low")
        self.assertEqual(agy_bridge.normalize_agy_model("Orchestrator (Neon)"), "gemini-pro-orchestrator-neon")
        self.assertEqual(agy_bridge.normalize_agy_model("Orchestrator (Carbon)"), "gemini-pro-orchestrator")
        # agy 1.6.7 dropped the "4" from its labels; both forms are still on disk.
        self.assertEqual(agy_bridge.normalize_agy_model("Gemini 4 Carbon (High)"), "gemini-4-carbon-high")
        self.assertEqual(agy_bridge.normalize_agy_model("Gemini Carbon (High)"), "gemini-4-carbon-high")
        self.assertEqual(agy_bridge.normalize_agy_model("Gemini Helium (Low)"), "gemini-helium-low")
        self.assertEqual(agy_bridge.normalize_agy_model("gemini-helium"), "gemini-helium-medium")
        self.assertEqual(agy_bridge.normalize_agy_model("Gemini Neon (XHigh)", strict=False), "gemini-4-neon-high")

        # with_effort
        self.assertEqual(agy_bridge.with_effort("gemini-4-neon-high", "low"), "gemini-4-neon-low")
        self.assertEqual(
            agy_bridge.with_effort("gemini-pro-orchestrator-neon", "high"),
            "gemini-pro-orchestrator-neon",
        )
        with self.assertRaises(SystemExit) as ctx:
            agy_bridge.with_effort("gemini-4-neon-high", "xhigh")
        self.assertIn("low, medium, high", str(ctx.exception))

    def test_retired_models_refused_in_strict_mode_and_fallback_when_non_strict(self):
        retired_cases = [
            ("argon", "carbon"),
            ("argon-high", "carbon"),
            ("gemini-4-argon-medium", "carbon"),
            ("orch-argon", "orch-carbon"),
            ("gemini-pro-orchestrator-argon", "orch-carbon"),
            ("flash", "hydrogen-low"),
            ("gemini-3.8-flash-high", "hydrogen-low"),
            ("gpt-oss", "hydrogen-low"),
            ("gpt-oss-120b", "hydrogen-low"),
        ]
        for model, expected_hint in retired_cases:
            with self.subTest(model=model):
                with self.assertRaises(SystemExit) as ctx:
                    agy_bridge.normalize_agy_model(model, strict=True)
                self.assertIn(expected_hint, str(ctx.exception))
                err_buf = io.StringIO()
                with contextlib.redirect_stderr(err_buf):
                    fallback = agy_bridge.normalize_agy_model(model, strict=False)
                self.assertEqual(fallback, agy_bridge.AGY_DEFAULT_MODEL)
                self.assertIn("is gone from agy", err_buf.getvalue())

    def test_deliver_refuses_retired_model_before_marking_mail_read(self):
        sent = self.run_script("mail.py", "send", "agy-box", "important task", "--from", "lead")
        self.assertEqual(sent.returncode, 0, sent.stderr)

        bad = self.run_script("agy_bridge.py", "deliver", "agy-box", "--model", "gpt-oss")
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("hydrogen-low", bad.stderr)

        # Mail must still be unread because the model check happened first.
        peek = self.run_script("mail.py", "read", "agy-box", "--keep", "--json")
        self.assertEqual(len(json.loads(peek.stdout)), 1)

        # Now deliver with a valid model and stubbed agy CLI.
        log_file = self.tmp / "agy.args"
        self.install_stub(
            "agy",
            f'printf "%s\\n" "$@" > "{log_file}"\n'
            'echo \'{"conversation_id":"conv-123","response":"Done."}\'\n',
        )
        ok = self.run_script("agy_bridge.py", "deliver", "agy-box", "--model", "hydrogen-low")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        res = json.loads(ok.stdout)
        self.assertEqual(res["mode"], "headless-resume")
        self.assertEqual(res["model"], "gemini-4-hydrogen-low")
        self.assertEqual(res["response"], "Done.")
        self.assertIn("gemini-4-hydrogen-low", log_file.read_text(encoding="utf-8"))

        # Mail is now marked read.
        after = self.run_script("mail.py", "read", "agy-box")
        self.assertEqual(after.stdout.strip(), "No unread messages for agy-box.")

    def test_subcommand_help_and_daemon_status_stopped(self):
        for args in (("deliver", "--help"), ("daemon", "--help")):
            res = self.run_script("agy_bridge.py", *args)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("agy_bridge.py", res.stdout)

        st = self.run_script("agy_bridge.py", "daemon", "status", "nobody")
        self.assertEqual(st.returncode, 0, st.stderr)
        self.assertEqual(json.loads(st.stdout)["status"], "stopped")


if __name__ == "__main__":
    unittest.main()
