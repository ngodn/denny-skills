"""Unit tests for mail.py: send/read/watch --once round trip and name resolution warnings."""
import json
import subprocess
import sys
import time
import unittest

from helpers import IsolatedTestCase, SCRIPTS_DIR


class TestMail(IsolatedTestCase):
    def test_send_read_round_trip_and_unknown_name_warning(self):
        # First send to an unclaimed unknown mailbox triggers a typo warning on stderr and in JSON.
        res = self.run_script(
            "mail.py", "send", "worker-alpha", "hello", "world",
            "--from", "lead", "--harness", "claude", "--model", "opus",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["to"], "worker-alpha")
        self.assertEqual(data["target_harness"], "unknown")
        self.assertIn("warning", data)
        self.assertIn("mail.py: warning:", res.stderr)

        # Second send to the now-existing mailbox produces no warning.
        res2 = self.run_script(
            "mail.py", "send", "worker-alpha", "-",
            "--from", "lead", "--reply-to", data["id"],
            stdin="line one\nline two\n",
        )
        self.assertEqual(res2.returncode, 0, res2.stderr)
        data2 = json.loads(res2.stdout)
        self.assertNotIn("warning", data2)
        self.assertEqual(res2.stderr, "")

        # --keep reads without consuming.
        peek = self.run_script("mail.py", "read", "worker-alpha", "--keep", "--json")
        self.assertEqual(peek.returncode, 0, peek.stderr)
        msgs = json.loads(peek.stdout)
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["body"], "hello world")
        self.assertEqual(msgs[1]["body"], "line one\nline two")
        self.assertEqual(msgs[1]["header"]["reply_to"], data["id"])

        # Normal read prints both messages and moves them to read/.
        read = self.run_script("mail.py", "read", "worker-alpha")
        self.assertEqual(read.returncode, 0, read.stderr)
        self.assertIn("hello world", read.stdout)
        self.assertIn("line one / line two", read.stdout)
        self.assertIn(f"reply_to={data['id']}", read.stdout)

        # Re-read sees empty mailbox.
        again = self.run_script("mail.py", "read", "worker-alpha")
        self.assertEqual(again.returncode, 0)
        self.assertEqual(again.stdout.strip(), "No unread messages for worker-alpha.")

    def test_watch_once_claims_name_and_delivers_message(self):
        # Empty mailbox with --once --timeout exits 124 and claims the mailbox directory.
        empty = self.run_script(
            "mail.py", "watch", "claimed-lane", "--once", "--timeout", "0.2", "--interval", "0.05",
        )
        self.assertEqual(empty.returncode, 124, empty.stderr)

        # Sending after watch claimed the name emits no warning.
        sent = self.run_script("mail.py", "send", "claimed-lane", "ping", "--from", "lead")
        self.assertEqual(sent.returncode, 0, sent.stderr)
        self.assertEqual(sent.stderr, "")
        self.assertNotIn("warning", json.loads(sent.stdout))

        # watch --once --ack picks up the queued message immediately and marks it read.
        got = self.run_script(
            "mail.py", "watch", "claimed-lane", "--once", "--ack", "--timeout", "2", "--interval", "0.05",
        )
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("ping", got.stdout)
        after = self.run_script("mail.py", "read", "claimed-lane")
        self.assertEqual(after.stdout.strip(), "No unread messages for claimed-lane.")

    def test_watch_once_wakes_on_incoming_message(self):
        proc = subprocess.Popen(
            [
                sys.executable, "-I", str(SCRIPTS_DIR / "mail.py"),
                "watch", "async-lane", "--once", "--ack", "--timeout", "5", "--interval", "0.05",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=self.env,
        )
        try:
            time.sleep(0.15)
            sent = self.run_script("mail.py", "send", "async-lane", "wake up", "--from", "lead")
            self.assertEqual(sent.returncode, 0, sent.stderr)
            out, err = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 0, err)
            self.assertIn("wake up", out)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def test_deliver_codex_and_claude_relay_use_stubbed_clis(self):
        log_file = self.tmp / "cli.log"
        self.install_stub("codex", f'echo "codex $*" >> "{log_file}"\necho "Queued"\n')
        self.install_stub("claude", f'cat > "{log_file}.claude"\necho "SENT"\n')

        tid = "11111111-2222-3333-4444-555555555555"
        res = self.run_script(
            "mail.py", "send", f"codex:{tid}", "check build", "--from", "lead", "--deliver",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual(out["delivery"]["bridge"], "codex_queue")
        self.assertEqual(out["delivery"]["queue_exit"], 0)
        self.assertIn(f"codex queue --thread {tid}", log_file.read_text(encoding="utf-8"))

        res_cc = self.run_script(
            "mail.py", "send", "claude:peer-01", "urgent note", "--from", "lead", "--claude-relay",
        )
        self.assertEqual(res_cc.returncode, 0, res_cc.stderr)
        out_cc = json.loads(res_cc.stdout)
        self.assertEqual(out_cc["delivery"]["bridge"], "claude_relay")
        self.assertEqual(out_cc["delivery"]["stdout"], "SENT")
        self.assertIn("peer-01", (self.tmp / "cli.log.claude").read_text(encoding="utf-8"))

    def test_resolves_fixture_agy_db_prefix_without_warning(self):
        cid = "abcdef12-3456-7890-abcd-ef1234567890"
        conv_dir = self.home / ".gemini" / "antigravity-cli" / "conversations"
        conv_dir.mkdir(parents=True)
        (conv_dir / f"{cid}.db").write_bytes(b"")

        res = self.run_script("mail.py", "send", "abcdef12", "hi agy", "--from", "lead")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["to"], cid)
        self.assertEqual(data["target_harness"], "agy")
        self.assertNotIn("warning", data)


if __name__ == "__main__":
    unittest.main()
