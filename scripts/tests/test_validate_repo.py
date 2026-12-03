#!/usr/bin/env python3
"""Fixture-based unit tests for scripts/validate-repo.py."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
VALIDATOR_PATH = REPO_ROOT / "scripts" / "validate-repo.py"
EM_DASH = "\u2014"


def _load_validator():
    spec = importlib.util.spec_from_file_location("validate_repo", VALIDATOR_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


validator = _load_validator()


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def make_good_repo(root: Path) -> Path:
    """Create a minimal valid denny-skills-shaped repository under root."""
    # Promoted user-invoked skill: engineering/alpha
    _write(
        root / "skills/engineering/alpha/SKILL.md",
        "---\n"
        "name: alpha\n"
        'description: "Run alpha workflow: step one and two."\n'
        "disable-model-invocation: true\n"
        "---\n\n"
        "# Alpha\n\n"
        "See [REF.md](./REF.md) and example `[fake](./missing.md)`.\n",
    )
    _write(root / "skills/engineering/alpha/REF.md", "# Ref\n")
    _write(
        root / "skills/engineering/alpha/agents/openai.yaml",
        'interface:\n  display_name: "Alpha"\n  short_description: "Run alpha"\n'
        "policy:\n  allow_implicit_invocation: false\n",
    )

    # Promoted model-invoked skill: productivity/beta
    _write(
        root / "skills/productivity/beta/SKILL.md",
        "---\n"
        "name: beta\n"
        "description: Help with beta tasks.\n"
        "---\n\n"
        "# Beta\n",
    )
    _write(
        root / "skills/productivity/beta/agents/openai.yaml",
        'interface:\n  display_name: "Beta"\n  short_description: "Help with beta"\n',
    )

    # Non-promoted skill: misc/gamma (with passing selftest)
    _write(
        root / "skills/misc/gamma/SKILL.md",
        "---\n"
        "name: gamma\n"
        "description: Gamma helper.\n"
        "---\n\n"
        "# Gamma\n",
    )
    _write(
        root / "skills/misc/gamma/agents/openai.yaml",
        'interface:\n  display_name: "Gamma"\n  short_description: "Gamma helper"\n',
    )
    _write(
        root / "skills/misc/gamma/scripts/tool.py",
        "import sys\n"
        "if len(sys.argv) > 1 and sys.argv[1] == 'selftest':\n"
        "    print('ok')\n"
        "    raise SystemExit(0)\n",
    )

    # Non-promoted skill: in-progress/delta
    _write(
        root / "skills/in-progress/delta/SKILL.md",
        "---\n"
        "name: delta\n"
        "description: Experimental delta skill.\n"
        "disable-model-invocation: true\n"
        "---\n\n"
        "# Delta\n",
    )
    _write(
        root / "skills/in-progress/delta/agents/openai.yaml",
        'interface:\n  display_name: "Delta"\n  short_description: "Delta"\n'
        "policy:\n  allow_implicit_invocation: false\n",
    )

    # Bucket READMEs
    _write(
        root / "skills/engineering/README.md",
        "# Engineering\n\n## User-invoked\n\n"
        "- **[alpha](./alpha/SKILL.md)**: Run alpha.\n\n"
        "## Model-invoked\n",
    )
    _write(
        root / "skills/productivity/README.md",
        "# Productivity\n\n## User-invoked\n\n"
        "## Model-invoked\n\n"
        "- **[beta](./beta/SKILL.md)**: Help with beta.\n",
    )
    _write(
        root / "skills/misc/README.md",
        "# Misc\n\n- **[gamma](./gamma/SKILL.md)**: Gamma helper.\n",
    )
    _write(
        root / "skills/in-progress/README.md",
        "# In Progress\n\n- **[delta](./delta/SKILL.md)**: Delta. User-invoked.\n",
    )
    _write(root / "skills/deprecated/README.md", "# Deprecated\n\nEmpty.\n")

    # Docs pages for promoted skills only
    _write(
        root / "docs/engineering/alpha.md",
        "## What it does\n\nRuns alpha.\n\n"
        "## When to reach for it\n\nType `/alpha`.\n\n"
        "## Common questions\n\n**Why?** Because.\n\n"
        "## It's working if\n\n- Output is clean.\n\n"
        "## Where it fits\n\nStandalone. See [beta](../productivity/beta.md).\n",
    )
    _write(
        root / "docs/productivity/beta.md",
        "## What it does\n\nHelps with beta.\n\n"
        "## When to reach for it\n\nType `/beta` or let the agent fire it.\n\n"
        "## Where it fits\n\nStandalone. See [alpha](../engineering/alpha.md).\n",
    )

    # Top-level README, plugin.json, package.json, templates, scripts
    _write(
        root / "README.md",
        "# Fixture Skills\n\n"
        "## Reference\n\n"
        "### Engineering\n\n"
        "**User-invoked**\n\n"
        "- **[alpha](./skills/engineering/alpha/SKILL.md)**: Run alpha.\n\n"
        "**Model-invoked**\n\n"
        "### Productivity\n\n"
        "**User-invoked**\n\n"
        "**Model-invoked**\n\n"
        "- **[beta](./skills/productivity/beta/SKILL.md)**: Help with beta.\n\n"
        "### Not promoted\n\n"
        "- [`skills/misc/`](./skills/misc/README.md)\n",
    )
    _write(
        root / ".claude-plugin/plugin.json",
        json.dumps(
            {
                "name": "fixture",
                "version": "1.0.0",
                "skills": [
                    "./skills/engineering/alpha",
                    "./skills/productivity/beta",
                ],
            },
            indent=2,
        )
        + "\n",
    )
    _write(
        root / "package.json",
        json.dumps({"name": "fixture", "version": "1.0.0"}, indent=2) + "\n",
    )
    _write(root / "templates/global/voice.md", "# Global rules\n\nKeep prose clean.\n")
    _write(root / "scripts/helper.sh", "#!/usr/bin/env bash\nset -euo pipefail\necho ok\n")
    _write(root / "scripts/helper.mjs", "console.log('ok');\n")
    _write(
        root / "scripts/tests/test_sample.py",
        "import unittest\n\nclass SampleTest(unittest.TestCase):\n    def test_ok(self):\n        self.assertEqual(1 + 1, 2)\n",
    )
    return root


class ValidateRepoTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="validate-repo-test-")
        self.root = make_good_repo(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _checks_failed(self, *, use_pyyaml: bool = True, skip_tests: bool = False) -> list[str]:
        issues, _, _ = validator.validate_repo(
            self.root, use_pyyaml=use_pyyaml, skip_tests=skip_tests
        )
        return [i.check for i in issues]

    def test_good_repo_passes_pyyaml_and_fallback(self) -> None:
        for use_pyyaml in (True, False):
            issues, count, checks = validator.validate_repo(self.root, use_pyyaml=use_pyyaml)
            self.assertEqual(issues, [], f"unexpected issues (use_pyyaml={use_pyyaml}): {issues}")
            self.assertEqual(count, 4)
            self.assertEqual(checks, 9)

    def test_cli_help_and_fix_hints(self) -> None:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        help_proc = subprocess.run(
            [sys.executable, str(VALIDATOR_PATH), "--help"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(help_proc.returncode, 0)
        self.assertIn("--fix-hints", help_proc.stdout)

        ok_proc = subprocess.run(
            [sys.executable, str(VALIDATOR_PATH), "--root", str(self.root)],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(ok_proc.returncode, 0, ok_proc.stdout + ok_proc.stderr)
        self.assertIn("PASSED", ok_proc.stdout)

        # Break frontmatter and confirm non-zero exit + fix hints
        _write(
            self.root / "skills/productivity/beta/SKILL.md",
            "---\nname: beta\ndescription: bad: unquoted colon\n---\n",
        )
        fail_proc = subprocess.run(
            [sys.executable, str(VALIDATOR_PATH), "--root", str(self.root), "--fix-hints", "--skip-tests"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertNotEqual(fail_proc.returncode, 0)
        self.assertIn("FAIL [frontmatter]", fail_proc.stdout)
        self.assertIn("hint:", fail_proc.stdout)

    def test_frontmatter_unquoted_colon_fails_both_parsers(self) -> None:
        _write(
            self.root / "skills/productivity/beta/SKILL.md",
            "---\nname: beta\ndescription: Has unquoted colon: breaks YAML\n---\n",
        )
        for use_pyyaml in (True, False):
            self.assertIn("frontmatter", self._checks_failed(use_pyyaml=use_pyyaml, skip_tests=True))

    def test_frontmatter_name_mismatch_and_missing_description(self) -> None:
        _write(
            self.root / "skills/productivity/beta/SKILL.md",
            "---\nname: wrong-name\n---\n",
        )
        issues, _, _ = validator.validate_repo(self.root, skip_tests=True)
        msgs = [i.message for i in issues if i.check == "frontmatter"]
        self.assertTrue(any("does not match folder" in m for m in msgs), msgs)
        self.assertTrue(any("description" in m for m in msgs), msgs)

    def test_openai_yaml_missing_and_invocation_mismatch(self) -> None:
        (self.root / "skills/productivity/beta/agents/openai.yaml").unlink()
        self.assertIn("openai-yaml", self._checks_failed(skip_tests=True))

        # Recreate with wrong policy (model-invoked skill setting allow_implicit_invocation: false)
        _write(
            self.root / "skills/productivity/beta/agents/openai.yaml",
            'interface:\n  display_name: "Beta"\n  short_description: "Beta"\n'
            "policy:\n  allow_implicit_invocation: false\n",
        )
        self.assertIn("openai-yaml", self._checks_failed(skip_tests=True))

        # User-invoked skill omitting policy
        _write(
            self.root / "skills/engineering/alpha/agents/openai.yaml",
            'interface:\n  display_name: "Alpha"\n  short_description: "Alpha"\n',
        )
        issues, _, _ = validator.validate_repo(self.root, skip_tests=True)
        self.assertGreaterEqual(sum(1 for i in issues if i.check == "openai-yaml"), 2)

    def test_promoted_parity_plugin_json_and_version(self) -> None:
        # Missing promoted skill + sneaking in non-promoted skill + version mismatch
        _write(
            self.root / ".claude-plugin/plugin.json",
            json.dumps(
                {
                    "name": "fixture",
                    "version": "2.0.0",
                    "skills": [
                        "./skills/engineering/alpha",
                        "./skills/misc/gamma",
                    ],
                }
            ),
        )
        issues, _, _ = validator.validate_repo(self.root, skip_tests=True)
        msgs = [i.message for i in issues if i.check == "promoted-parity"]
        self.assertTrue(any("non-promoted" in m for m in msgs), msgs)
        self.assertTrue(any("missing from plugin.json" in m for m in msgs), msgs)
        self.assertTrue(any("version mismatch" in m for m in msgs), msgs)

    def test_promoted_parity_readme_and_docs(self) -> None:
        # Link a non-promoted skill in README and omit beta
        _write(
            self.root / "README.md",
            "# Fixture\n\n### Engineering\n\n**User-invoked**\n\n"
            "- **[alpha](./skills/engineering/alpha/SKILL.md)**: Run alpha.\n"
            "- **[gamma](./skills/misc/gamma/SKILL.md)**: Non-promoted.\n",
        )
        # Add docs page for non-promoted bucket and break docs section order
        _write(self.root / "docs/misc/gamma.md", "## What it does\n\nNope.\n")
        _write(
            self.root / "docs/engineering/alpha.md",
            "## What it does\n\nRuns alpha.\n\n"
            "## When to reach for it\n\nSee [src](../../skills/engineering/alpha/SKILL.md).\n\n"
            "## It's working if\n\n- Works.\n\n"
            "## Common questions\n\n**Q?** A.\n\n"
            "## Where it fits\n\nStandalone.\n",
        )
        issues, _, _ = validator.validate_repo(self.root, skip_tests=True)
        msgs = [i.message for i in issues if i.check == "promoted-parity"]
        self.assertTrue(any("non-promoted skill 'skills/misc/gamma/SKILL.md'" in m for m in msgs), msgs)
        self.assertTrue(any("productivity/beta" in m and "missing" in m for m in msgs), msgs)
        self.assertTrue(any("non-promoted bucket 'misc'" in m for m in msgs), msgs)
        self.assertTrue(any("out of template order" in m for m in msgs), msgs)
        self.assertTrue(any("links directly to SKILL.md" in m for m in msgs), msgs)

    def test_bucket_readme_missing_skill_and_wrong_group(self) -> None:
        _write(
            self.root / "skills/engineering/README.md",
            "# Engineering\n\n## Model-invoked\n\n"
            "- **[alpha](./alpha/SKILL.md)**: Wrong group.\n",
        )
        _write(self.root / "skills/misc/README.md", "# Misc\n\nEmpty.\n")
        issues, _, _ = validator.validate_repo(self.root, skip_tests=True)
        msgs = [i.message for i in issues if i.check == "bucket-readmes"]
        self.assertTrue(any("alpha" in m and "user-invoked" in m for m in msgs), msgs)
        self.assertTrue(any("gamma" in m and "missing" in m for m in msgs), msgs)

    def test_conflict_markers_flagged(self) -> None:
        for target in (self.root / "README.md", self.root / "skills/productivity/beta/SKILL.md"):
            orig = target.read_text(encoding="utf-8")
            try:
                target.write_text(orig + "\n<<<<<<< HEAD\n- a\n=======\n- b\n>>>>>>> other\n", encoding="utf-8")
                self.assertIn("conflict-markers", self._checks_failed(skip_tests=True), str(target))
            finally:
                target.write_text(orig, encoding="utf-8")
        self.assertNotIn("conflict-markers", self._checks_failed(skip_tests=True))

    def test_em_dashes_flagged_across_all_four_trees(self) -> None:
        targets = (
            self.root / "skills/productivity/beta/SKILL.md",
            self.root / "templates/global/voice.md",
            self.root / "docs/productivity/beta.md",
            self.root / "scripts/helper.mjs",
        )
        for target in targets:
            orig = target.read_text(encoding="utf-8")
            try:
                target.write_text(orig + f"\n// bad {EM_DASH} dash\n", encoding="utf-8")
                self.assertIn("em-dashes", self._checks_failed(skip_tests=True), str(target))
            finally:
                target.write_text(orig, encoding="utf-8")

    def test_em_dash_suppressions_all_have_rationale(self) -> None:
        for path, substr, rationale in validator.EM_DASH_SUPPRESSIONS:
            self.assertTrue(path.strip())
            self.assertIn(EM_DASH, substr)
            self.assertTrue(rationale.strip())

    def test_markdown_links_broken_and_cross_skill_escape(self) -> None:
        _write(
            self.root / "skills/productivity/beta/SKILL.md",
            "---\nname: beta\ndescription: Beta.\n---\n\n"
            "See [missing](./does-not-exist.md) and [escape](../../misc/gamma/SKILL.md).\n",
        )
        issues, _, _ = validator.validate_repo(self.root, skip_tests=True)
        msgs = [i.message for i in issues if i.check == "markdown-links"]
        self.assertTrue(any("broken relative link" in m for m in msgs), msgs)
        self.assertTrue(any("escapes skill folder" in m for m in msgs), msgs)

    def test_script_syntax_catches_bash_python_node_errors(self) -> None:
        _write(self.root / "scripts/bad.sh", "#!/usr/bin/env bash\nif [ 1; then\n")
        _write(self.root / "scripts/bad.py", "def broken(:\n    pass\n")
        _write(self.root / "scripts/bad.mjs", "function broken( { return 1; }\n")
        issues, _, _ = validator.validate_repo(self.root, skip_tests=True)
        paths = {i.path for i in issues if i.check == "script-syntax"}
        self.assertIn("scripts/bad.sh", paths)
        self.assertIn("scripts/bad.py", paths)
        self.assertIn("scripts/bad.mjs", paths)

    def test_selftest_failure_detected(self) -> None:
        _write(
            self.root / "skills/misc/gamma/scripts/tool.py",
            "import sys\nif len(sys.argv) > 1 and sys.argv[1] == 'selftest':\n    raise SystemExit(1)\n",
        )
        self.assertIn("selftests", self._checks_failed(skip_tests=False))

    def test_test_suites_python_and_bash_failure_detected(self) -> None:
        _write(
            self.root / "scripts/tests/test_sample.py",
            "import unittest\n\nclass Bad(unittest.TestCase):\n    def test_fail(self):\n        self.fail('boom')\n",
        )
        _write(self.root / "scripts/tests/test_bad.sh", "#!/usr/bin/env bash\nexit 1\n")
        issues, _, _ = validator.validate_repo(self.root, skip_tests=False)
        suite_paths = {i.path for i in issues if i.check == "test-suites"}
        self.assertIn("scripts/tests", suite_paths)
        self.assertIn("scripts/tests/test_bad.sh", suite_paths)


if __name__ == "__main__":
    unittest.main()
