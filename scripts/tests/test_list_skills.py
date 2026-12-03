#!/usr/bin/env python3
"""Tests for scripts/list-skills.sh."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = REPO_ROOT / "scripts" / "list-skills.sh"


def _touch(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\nname: x\ndescription: x\n---\n", encoding="utf-8")


class ListSkillsTests(unittest.TestCase):
    def test_help_exits_zero(self) -> None:
        proc = subprocess.run(["bash", str(SCRIPT), "--help"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Usage:", proc.stdout)

    def test_unknown_option_fails(self) -> None:
        proc = subprocess.run(["bash", str(SCRIPT), "--bogus"], capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)

    def test_scopes_to_skills_and_skips_deprecated_and_backup(self) -> None:
        with tempfile.TemporaryDirectory(prefix="list-skills-test-") as tmp:
            root = Path(tmp)
            _touch(root / "skills/engineering/alpha/SKILL.md")
            _touch(root / "skills/misc/beta/SKILL.md")
            _touch(root / "skills/deprecated/old/SKILL.md")
            _touch(root / "skills/engineering/node_modules/pkg/SKILL.md")
            _touch(root / "backup/20260101/dirs/001-alpha/SKILL.md")
            _touch(root / ".scratchpad/draft/SKILL.md")

            proc = subprocess.run(
                ["bash", str(SCRIPT), "--root", str(root)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout.splitlines(),
                [
                    "skills/engineering/alpha/SKILL.md",
                    "skills/misc/beta/SKILL.md",
                ],
            )


if __name__ == "__main__":
    unittest.main()
