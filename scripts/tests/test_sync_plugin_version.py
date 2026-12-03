#!/usr/bin/env python3
"""Tests for scripts/sync-plugin-version.mjs."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = REPO_ROOT / "scripts" / "sync-plugin-version.mjs"
EM_DASH = "\u2014"


def _setup_repo(root: Path, pkg_ver: str, plugin_ver: str) -> Path:
    (root / "package.json").write_text(
        json.dumps({"name": "fixture", "version": pkg_ver}, indent=2) + "\n",
        encoding="utf-8",
    )
    plugin_path = root / ".claude-plugin" / "plugin.json"
    plugin_path.parent.mkdir(parents=True, exist_ok=True)
    plugin_path.write_text(
        json.dumps({"name": "fixture", "version": plugin_ver, "skills": []}, indent=2) + "\n",
        encoding="utf-8",
    )
    return plugin_path


class SyncPluginVersionTests(unittest.TestCase):
    def test_help_does_not_modify_files(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sync-ver-help-") as tmp:
            plugin_path = _setup_repo(Path(tmp), "2.0.0", "1.0.0")
            proc = subprocess.run(
                ["node", str(SCRIPT), "--help", "--root", tmp],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertIn("Usage:", proc.stdout)
            self.assertEqual(json.loads(plugin_path.read_text(encoding="utf-8"))["version"], "1.0.0")

    def test_in_sync_prints_no_em_dash(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sync-ver-ok-") as tmp:
            _setup_repo(Path(tmp), "1.2.3", "1.2.3")
            proc = subprocess.run(
                ["node", str(SCRIPT), "--check", "--root", tmp],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("1.2.3", proc.stdout)
            self.assertNotIn(EM_DASH, proc.stdout)

    def test_check_fails_on_drift_and_sync_updates_version(self) -> None:
        with tempfile.TemporaryDirectory(prefix="sync-ver-drift-") as tmp:
            plugin_path = _setup_repo(Path(tmp), "1.3.0", "1.2.0")
            chk = subprocess.run(
                ["node", str(SCRIPT), "--check", "--root", tmp],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(chk.returncode, 0)
            self.assertEqual(json.loads(plugin_path.read_text(encoding="utf-8"))["version"], "1.2.0")

            upd = subprocess.run(
                ["node", str(SCRIPT), "--root", tmp],
                capture_output=True,
                text=True,
            )
            self.assertEqual(upd.returncode, 0, upd.stderr)
            self.assertEqual(json.loads(plugin_path.read_text(encoding="utf-8"))["version"], "1.3.0")


if __name__ == "__main__":
    unittest.main()
