"""Unit tests for agy_wrapper.sh: status, first install, and repair after agy's installer replaced the wrapper."""
import unittest

from helpers import IsolatedTestCase, SCRIPTS_DIR

WRAPPER = SCRIPTS_DIR.parent / "extras" / "agy-wrapper" / "agy"


class TestAgyWrapper(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.bin = self.home / ".local" / "bin" / "agy"
        self.native = self.home / ".local" / "lib" / "agy-locked" / "agy.native"
        self.bin.parent.mkdir(parents=True)
        for tool in ("flock", "busctl"):
            self.install_stub(tool, "exit 0\n")

    def fake_agy(self, path, version):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!/bin/sh\necho {version}\n", encoding="utf-8")
        path.chmod(0o755)

    def test_install_wraps_a_plain_agy_and_repairs_a_replaced_wrapper(self):
        self.fake_agy(self.bin, "1.6.7")
        self.assertEqual(self.run_script("agy_wrapper.sh", "status").returncode, 1)

        first = self.run_script("agy_wrapper.sh", "install")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.bin.read_bytes(), WRAPPER.read_bytes())
        self.assertIn("1.6.7", self.native.read_text(encoding="utf-8"))

        # Google's installer writes a newer binary over the wrapper: it becomes the real binary.
        self.fake_agy(self.bin, "1.10.0")
        self.assertIn("REPLACED", self.run_script("agy_wrapper.sh", "status").stdout)
        self.assertEqual(self.run_script("agy_wrapper.sh", "install").returncode, 0)
        self.assertEqual(self.bin.read_bytes(), WRAPPER.read_bytes())
        self.assertIn("1.10.0", self.native.read_text(encoding="utf-8"))

        # An older one does not downgrade it.
        self.fake_agy(self.bin, "1.9.9")
        self.assertEqual(self.run_script("agy_wrapper.sh", "install").returncode, 0)
        self.assertIn("1.10.0", self.native.read_text(encoding="utf-8"))

    def test_install_without_any_agy_changes_nothing(self):
        res = self.run_script("agy_wrapper.sh", "install")
        self.assertEqual(res.returncode, 1)
        self.assertIn("install Antigravity CLI first", res.stderr)
        self.assertFalse(self.bin.exists())


if __name__ == "__main__":
    unittest.main()
