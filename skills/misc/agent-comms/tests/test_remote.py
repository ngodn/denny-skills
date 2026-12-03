"""Unit tests for remote.py: host registry parsing and tailnet lookup without SSH."""
import json
import sys
import unittest

from helpers import IsolatedTestCase, SCRIPTS_DIR

sys.path.insert(0, str(SCRIPTS_DIR))
import remote  # noqa: E402


class TestRemoteRegistry(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.hosts_file = self.tmp / "hosts.json"
        self.env["AGENT_HOSTS_FILE"] = str(self.hosts_file)
        self.stub_tailscale = {
            "Self": {"DNSName": "desktop.tail123.ts.net.", "HostName": "desktop"},
            "Peer": {
                "p1": {"DNSName": "laptop-t14.tail123.ts.net.", "HostName": "t14", "Online": True},
                "p2": {"DNSName": "spare-box.tail123.ts.net.", "HostName": "spare-box", "Online": False},
            },
        }
        self.install_stub("tailscale", f"cat <<'EOF'\n{json.dumps(self.stub_tailscale)}\nEOF\n")

    def write_registry(self, hosts):
        self.hosts_file.write_text(json.dumps({"hosts": hosts}, indent=2) + "\n", encoding="utf-8")

    def test_self_and_empty_hosts_without_ssh(self):
        res_self = self.run_script("remote.py", "self")
        self.assertEqual(res_self.returncode, 0, res_self.stderr)
        self.assertEqual(res_self.stdout.strip(), "desktop")

        res_hosts = self.run_script("remote.py", "hosts", "--json")
        self.assertEqual(res_hosts.returncode, 0, res_hosts.stderr)
        data = json.loads(res_hosts.stdout)
        self.assertEqual(data["self"], "desktop")
        self.assertEqual(data["hosts"], [])

    def test_registry_find_aliases_and_remove_cli(self):
        self.write_registry({
            "laptop": {"host": "laptop-t14", "user": "alice", "aliases": ["t14", "work-nb"]},
            "server": {"host": "home-srv", "user": "bob", "aliases": []},
        })

        orig_config, orig_tailnet = remote.CONFIG, remote._tailnet
        try:
            remote.CONFIG = str(self.hosts_file)
            remote._tailnet = {
                "self": "desktop",
                "peers": {"laptop-t14": True, "t14": True, "spare-box": False},
            }
            # Lookup by key, host, and alias (case-insensitive)
            self.assertEqual(remote.find("laptop")[0], "laptop")
            self.assertEqual(remote.find("LAPTOP-T14")[0], "laptop")
            self.assertEqual(remote.find("Work-NB")[0], "laptop")
            self.assertIsNone(remote.find("nonexistent"))

            # Unregistered tailnet peer detected, registered peer is not.
            self.assertTrue(remote.unregistered_tailnet_host("spare-box"))
            self.assertFalse(remote.unregistered_tailnet_host("laptop-t14"))

            # ProxyCommand added only for tailnet peers.
            opts_ts = remote.ssh_options({"host": "laptop-t14", "user": "alice"})
            self.assertIn("ProxyCommand=tailscale nc %h %p", opts_ts)
            opts_plain = remote.ssh_options({"host": "home-srv", "user": "bob"})
            self.assertNotIn("ProxyCommand=tailscale nc %h %p", opts_plain)
        finally:
            remote.CONFIG = orig_config
            remote._tailnet = orig_tailnet

        # CLI remove by alias removes the entry cleanly.
        rm = self.run_script("remote.py", "remove", "work-nb")
        self.assertEqual(rm.returncode, 0, rm.stderr)
        self.assertIn("removed laptop", rm.stdout)
        remaining = json.loads(self.hosts_file.read_text(encoding="utf-8"))["hosts"]
        self.assertEqual(list(remaining.keys()), ["server"])

        # Removing an unknown host exits non-zero cleanly.
        rm2 = self.run_script("remote.py", "remove", "laptop")
        self.assertNotEqual(rm2.returncode, 0)
        self.assertIn("no such machine", rm2.stderr)

    def test_mail_split_host_rejects_unregistered_tailnet_host_and_allows_self(self):
        self.write_registry({
            "laptop": {"host": "laptop-t14", "user": "alice", "aliases": ["t14"]},
        })

        # Sending to self (@desktop) delivers locally instead of trying SSH.
        local = self.run_script("mail.py", "send", "mybox@desktop", "local note", "--from", "lead")
        self.assertEqual(local.returncode, 0, local.stderr)
        data = json.loads(local.stdout)
        self.assertEqual(data["to"], "mybox")

        # Sending to an unregistered tailnet host fails fast with registration hint.
        unreg = self.run_script("mail.py", "send", "peer@spare-box", "hello", "--from", "lead")
        self.assertNotEqual(unreg.returncode, 0)
        self.assertIn("not registered", unreg.stderr)
        self.assertIn("remote.py", unreg.stderr)


if __name__ == "__main__":
    unittest.main()
