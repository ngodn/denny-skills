"""Unit tests for office-browser/scripts/chrome_profile.py."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPT_PATH = TESTS_DIR.parent / "scripts" / "chrome_profile.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("chrome_profile", SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


cp = _load_module()


SAMPLE_LOCAL_STATE = {
    "profile": {
        "last_used": "Profile 4",
        "last_active_profiles": ["Profile 4"],
        "info_cache": {
            "Profile 10": {
                "name": "Sandbox",
                "user_name": "",
            },
            "Default": {
                "name": "Personal",
                "user_name": "personal@example.test",
            },
            "Profile 2": {
                "name": "Employer B",
                "user_name": "worker@employer-b.test",
            },
            "Profile 4": {
                "name": "Employer A",
                "user_name": "worker@employer-a.test",
            },
        },
    }
}


class ChromeProfileTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="office-browser-test-")
        self.config_dir = Path(self._tmp.name) / "google-chrome"
        self.config_dir.mkdir()
        (self.config_dir / "Local State").write_text(
            json.dumps(SAMPLE_LOCAL_STATE), encoding="utf-8"
        )

    def tearDown(self):
        self._tmp.cleanup()

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT_PATH), *args],
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_default_config_dir_paths(self):
        home = Path("/home/tester")
        self.assertEqual(
            cp.default_config_dir("linux", env={}, home=home),
            home / ".config" / "google-chrome",
        )
        self.assertEqual(
            cp.default_config_dir("linux", env={"XDG_CONFIG_HOME": "/xdg"}, home=home),
            Path("/xdg/google-chrome"),
        )
        self.assertEqual(
            cp.default_config_dir("darwin", env={}, home=home),
            home / "Library" / "Application Support" / "Google" / "Chrome",
        )
        self.assertEqual(
            cp.default_config_dir("win32", env={"LOCALAPPDATA": "/localapp"}, home=home),
            Path("/localapp/Google/Chrome/User Data"),
        )
        self.assertEqual(
            cp.default_config_dir("linux", env={"CHROME_CONFIG_DIR": "/custom"}, home=home),
            Path("/custom"),
        )

    def test_list_json_and_text_order(self):
        proc = self._run_cli("list", "--json", "--config-dir", str(self.config_dir))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        items = json.loads(proc.stdout)
        self.assertEqual(
            [i["directory"] for i in items],
            ["Default", "Profile 2", "Profile 4", "Profile 10"],
        )
        by_dir = {i["directory"]: i for i in items}
        self.assertTrue(by_dir["Profile 4"]["last_active"])
        self.assertFalse(by_dir["Profile 2"]["last_active"])
        self.assertEqual(by_dir["Profile 2"]["display_name"], "Employer B")
        self.assertEqual(by_dir["Profile 2"]["email"], "worker@employer-b.test")

        text_proc = self._run_cli("--config-dir", str(self.config_dir), "list")
        self.assertEqual(text_proc.returncode, 0, text_proc.stderr)
        self.assertIn("Profile 4", text_proc.stdout)
        self.assertIn("worker@employer-a.test", text_proc.stdout)
        self.assertIn("yes", text_proc.stdout)

    def test_find_by_email_directory_and_missing(self):
        p1 = self._run_cli("find", "WORKER@EMPLOYER-B.TEST", "--config-dir", str(self.config_dir))
        self.assertEqual(p1.returncode, 0, p1.stderr)
        self.assertEqual(p1.stdout.strip(), "Profile 2")

        p2 = self._run_cli("find", "profile 4", "--config-dir", str(self.config_dir))
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertEqual(p2.stdout.strip(), "Profile 4")

        p3 = self._run_cli("find", "missing@example.test", "--config-dir", str(self.config_dir))
        self.assertEqual(p3.returncode, 1)
        self.assertIn("worker@employer-a.test", p3.stderr)
        self.assertIn("worker@employer-b.test", p3.stderr)
        self.assertIn("Profile 4", p3.stderr)

    def test_chrome_stable_process_detection_excludes_chromium_and_helpers(self):
        self.assertFalse(
            cp.is_chrome_stable_running(
                "linux",
                proc_argvs=[
                    ["/usr/lib/chromium/chromium", "--enable-features=foo"],
                    ["/opt/google/chrome/chrome_crashpad_handler", "--monitor-self"],
                    ["/opt/google/chrome/chrome", "--type=renderer"],
                    ["/opt/google/chrome/chrome --type=zygote --no-zygote-sandbox"],
                    ["node", "chrome-devtools-mcp", "--autoConnect"],
                ],
            )
        )
        self.assertTrue(
            cp.is_chrome_stable_running(
                "linux",
                proc_argvs=[
                    ["/usr/lib/chromium/chromium"],
                    ["/opt/google/chrome/chrome", "--no-default-browser-check"],
                ],
            )
        )
        # Linux Chrome rewrites /proc/<pid>/cmdline with spaces instead of NULs.
        self.assertTrue(
            cp.is_chrome_stable_running(
                "linux",
                proc_argvs=[
                    ["/opt/google/chrome/chrome --disable-features=AsyncDns --no-default-browser-check"],
                ],
            )
        )
        self.assertTrue(
            cp.is_chrome_stable_running(
                "darwin",
                proc_argvs=[[cp.MACOS_CHROME]],
            )
        )
        self.assertFalse(
            cp.is_chrome_stable_running(
                "darwin",
                proc_argvs=[[cp.MACOS_CHROME, "--type=gpu-process"]],
            )
        )

    def test_proc_net_tcp_passive_listener_parser(self):
        fake_tcp = Path(self._tmp.name) / "tcp"
        # 9222 == 0x2406; state 0A is TCP_LISTEN, 01 is ESTABLISHED
        fake_tcp.write_text(
            "  sl  local_address rem_address   st tx_queue rx_queue\n"
            "   0: 0100007F:2406 00000000:0000 0A 00000000:00000000\n"
            "   1: 0100007F:1F90 0100007F:9999 01 00000000:00000000\n",
            encoding="utf-8",
        )
        self.assertTrue(cp.is_port_listening(9222, "linux", proc_net_paths=(fake_tcp,)))
        self.assertFalse(cp.is_port_listening(8080, "linux", proc_net_paths=(fake_tcp,)))
        self.assertFalse(cp.is_port_listening(9223, "linux", proc_net_paths=(fake_tcp,)))

    def test_status_states_and_never_leaks_ws_path(self):
        secret_ws = "/devtools/browser/00000000-secret-token"
        (self.config_dir / "DevToolsActivePort").write_text(f"9222\n{secret_ws}\n", encoding="utf-8")

        st_ready = cp.get_status(
            self.config_dir,
            platform="linux",
            chrome_running=True,
            port_listener=lambda p: p == 9222,
        )
        self.assertTrue(st_ready["ready"])
        self.assertFalse(st_ready["stale_port_file"])
        self.assertEqual(st_ready["port"], 9222)
        self.assertNotIn(secret_ws, json.dumps(st_ready))

        st_stale_stopped = cp.get_status(
            self.config_dir,
            platform="linux",
            chrome_running=False,
            port_listener=lambda _p: False,
        )
        self.assertFalse(st_stale_stopped["ready"])
        self.assertTrue(st_stale_stopped["stale_port_file"])
        self.assertIn("stale", st_stale_stopped["next"].lower())

        (self.config_dir / "DevToolsActivePort").unlink()
        st_no_file = cp.get_status(
            self.config_dir,
            platform="linux",
            chrome_running=True,
            port_listener=lambda _p: False,
        )
        self.assertFalse(st_no_file["ready"])
        self.assertFalse(st_no_file["devtools_file"])
        self.assertIn("chrome://inspect/#remote-debugging", st_no_file["next"])

    def test_open_dry_run_and_workspace_lua_dispatch(self):
        p_direct = self._run_cli(
            "open",
            "worker@employer-a.test",
            "https://example.test/app",
            "--dry-run",
            "--config-dir",
            str(self.config_dir),
        )
        self.assertEqual(p_direct.returncode, 0, p_direct.stderr)
        self.assertIn("--profile-directory=Profile 4", p_direct.stdout)
        self.assertIn("https://example.test/app", p_direct.stdout)

        cmd_ws = cp.build_open_command(
            "Profile 4",
            "about:blank",
            workspace="5",
            platform="linux",
        )
        self.assertEqual(cmd_ws[:2], ["hyprctl", "dispatch"])
        self.assertIn("hl.dsp.exec_cmd(", cmd_ws[2])
        self.assertIn('{ workspace = "5 silent" }', cmd_ws[2])
        self.assertIn("--profile-directory=Profile 4", cmd_ws[2])

        p_ws = self._run_cli(
            "open",
            "Profile 2",
            "--workspace",
            "5",
            "--dry-run",
            "--config-dir",
            str(self.config_dir),
        )
        self.assertEqual(p_ws.returncode, 0, p_ws.stderr)
        self.assertIn("hyprctl dispatch", p_ws.stdout)
        self.assertIn('workspace = "5 silent"', p_ws.stdout)

        with self.assertRaises(ValueError):
            cp.build_open_command("Profile 4", workspace="5; bad", platform="linux")
        with self.assertRaises(ValueError):
            cp.build_open_command("Profile 4", workspace="5", platform="darwin")

        cmd_mac = cp.build_open_command("Profile 2", "about:blank", platform="darwin")
        self.assertEqual(cmd_mac[0], cp.MACOS_CHROME)
        self.assertEqual(cmd_mac[1], "--profile-directory=Profile 2")


if __name__ == "__main__":
    unittest.main()
