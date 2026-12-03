#!/usr/bin/env python3
"""Unit tests for repro_manifest.py (stdlib only, no network, no GPU, no real HOME)."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "repro_manifest.py"

spec = importlib.util.spec_from_file_location("repro_manifest", SCRIPT_PATH)
assert spec is not None and spec.loader is not None
repro_manifest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repro_manifest)


def _write_exe(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _init_git_repo(repo_dir: Path) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test User",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test User",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo_dir, env=env, check=True)
    (repo_dir / "app.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_dir, env=env, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=repo_dir, env=env, check=True)
    rev = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo_dir, capture_output=True, text=True, check=True
    ).stdout.strip()
    return rev


class TestReproManifestCLI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.fake_home = self.root / "fake_home"
        self.fake_home.mkdir()
        self.stub_bin = self.root / "stub_bin"
        self.stub_bin.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _base_env(self, extra: dict[str, str] | None = None, *, stub_bin: bool = True) -> dict[str, str]:
        path_parts = [str(self.stub_bin)] if stub_bin else []
        path_parts.append(os.environ.get("PATH", "/usr/bin:/bin"))
        env = {
            "PATH": os.pathsep.join(path_parts),
            "HOME": str(self.fake_home),
            "LANG": "C.UTF-8",
            "TZ": "UTC",
            "PYTHONHASHSEED": "42",
        }
        if extra:
            env.update(extra)
        return env

    def _run(
        self,
        args: list[str],
        env: dict[str, str] | None = None,
        cwd: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *args],
            env=env or self._base_env(),
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_help_flags_exit_zero(self) -> None:
        for cmd in (["--help"], ["capture", "--help"], ["diff", "--help"], ["verify", "--help"]):
            res = self._run(cmd)
            self.assertEqual(res.returncode, 0, f"{cmd} failed: {res.stderr}")
            self.assertIn("usage:", res.stdout.lower())

    def test_capture_verify_lockfiles_and_stubbed_binaries(self) -> None:
        _write_exe(self.stub_bin / "node", "#!/bin/sh\necho v22.11.0\n")
        _write_exe(
            self.stub_bin / "nvidia-smi",
            "#!/bin/sh\necho 'NVIDIA RTX 4090, 560.35.03, 24564 MiB'\n",
        )

        # Create git repo, lockfiles, input data, config, and output artifact.
        commit = _init_git_repo(self.project)
        (self.project / "uv.lock").write_text("version = 1\n", encoding="utf-8")
        (self.project / "requirements-dev.txt").write_text("ruff==0.6.0\n", encoding="utf-8")
        (self.project / "package-lock.json").write_text('{"lockfileVersion": 3}\n', encoding="utf-8")
        (self.project / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n", encoding="utf-8")

        data_file = self.project / "data.csv"
        data_file.write_text("id,val\n1,10\n", encoding="utf-8")
        out_dir = self.project / "out"
        out_dir.mkdir()
        artifact = out_dir / "result.bin"
        artifact.write_bytes(b"\x00\x01\x02repro-payload")
        expected_sha = hashlib.sha256(b"\x00\x01\x02repro-payload").hexdigest()

        cfg = self.project / "config.toml"
        cfg.write_text(
            "\n".join(
                [
                    'model = "tiny-v1"',
                    "seed = 123",
                    'api_token = "SUPER_SECRET_TOKEN"',
                    f'cache_dir = "{self.fake_home}/cache"',
                    'ephemeral_note = "drop-me"',
                    "",
                    "[nested]",
                    'db_password = "hunter2"',
                    'keep_me = "yes"',
                    'drop_nested = "gone"',
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        # Commit project files so git is clean.
        git_env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        subprocess.run(["git", "add", "."], cwd=self.project, env=git_env, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add fixtures"], cwd=self.project, env=git_env, check=True)
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=self.project, capture_output=True, text=True, check=True
        ).stdout.strip()

        manifest_path = out_dir / "manifest.json"
        sums_path = out_dir / "SHA256SUMS.txt"

        secret_env = self._base_env(
            {
                "MY_SECRET_TOKEN": "top-secret-val",
                "AWS_SECRET_ACCESS_KEY": "aws-secret-val",
                "DB_PASSWORD": "db-pass-val",
                "SESSION_COOKIE": "cookie-val",
                "OPENAI_API_KEY": "sk-secret",
            }
        )

        res = self._run(
            [
                "capture",
                "--out",
                str(manifest_path),
                "--root",
                str(self.project),
                "--input",
                "local_csv=data.csv",
                "--input",
                "remote_repo=git@github.com:org/dataset.git@abcdef1234",
                "--output",
                str(artifact),
                "--config",
                str(cfg),
                "--exclude-key",
                "ephemeral_note",
                "--exclude-key",
                "nested.drop_nested",
                "--sha256sums",
                str(sums_path),
            ],
            env=secret_env,
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        raw_text = manifest_path.read_text(encoding="utf-8")
        # No secrets or raw home paths allowed anywhere in manifest.
        for forbidden in (
            "SUPER_SECRET_TOKEN",
            "hunter2",
            "top-secret-val",
            "aws-secret-val",
            "db-pass-val",
            "cookie-val",
            "sk-secret",
            "drop-me",
            "gone",
            str(self.fake_home),
        ):
            self.assertNotIn(forbidden, raw_text, f"Forbidden value leaked: {forbidden}")

        manifest = json.loads(raw_text)
        self.assertEqual(manifest["schema_version"], 1)
        self.assertTrue(manifest["reproducible"])
        self.assertEqual(manifest["tool"]["git"]["commit"], commit)
        self.assertFalse(manifest["tool"]["git"]["dirty"])
        self.assertEqual(manifest["environment"]["node"]["version"], "22.11.0")
        self.assertEqual(manifest["environment"]["gpu"][0]["name"], "NVIDIA RTX 4090")
        self.assertEqual(manifest["environment"]["gpu"][0]["driver_version"], "560.35.03")

        locks = manifest["environment"]["lockfiles"]
        for expected_lock in ("uv.lock", "requirements-dev.txt", "package-lock.json", "pnpm-lock.yaml"):
            self.assertIn(expected_lock, locks)

        # Auto-pinned local file + SSH URL rev.
        inputs_by_name = {i["name"]: i for i in manifest["inputs"]}
        self.assertTrue(inputs_by_name["local_csv"]["pinned"])
        self.assertTrue(inputs_by_name["local_csv"]["auto_pinned"])
        self.assertTrue(inputs_by_name["local_csv"]["rev"].startswith("sha256:"))
        self.assertEqual(inputs_by_name["remote_repo"]["rev"], "abcdef1234")
        self.assertEqual(inputs_by_name["remote_repo"]["source"], "git@github.com:org/dataset.git")

        # Home path in config redacted to <HOME>.
        self.assertEqual(manifest["config"]["cache_dir"], "<HOME>/cache")
        self.assertEqual(manifest["config"]["nested"]["keep_me"], "yes")

        # GNU sha256sum -b format: output sits under manifest dir (out/), so path is relative to out/.
        expected_line = f"{expected_sha} *result.bin"
        self.assertEqual(manifest["sha256sums"], [expected_line])
        self.assertEqual(sums_path.read_text(encoding="utf-8").strip(), expected_line)
        self.assertNotIn("root", manifest)

        # Verify passes with NO --root flag (outputs are relative to manifest dir).
        vf = self._run(["verify", str(manifest_path)])
        self.assertEqual(vf.returncode, 0, vf.stdout + vf.stderr)
        self.assertIn("OK", vf.stdout)
        self.assertIn("Verified 1 of 1 files: OK", vf.stdout)

        # Tamper with artifact -> verify fails (MISMATCH).
        artifact.write_bytes(b"corrupted")
        vf_bad = self._run(["verify", str(manifest_path)])
        self.assertEqual(vf_bad.returncode, 1)
        self.assertIn("MISMATCH", vf_bad.stdout)
        self.assertIn("Verified 0 of 1 files: FAIL", vf_bad.stdout)

        # Delete artifact -> verify fails (MISSING).
        artifact.unlink()
        vf_miss = self._run(["verify", str(manifest_path)])
        self.assertEqual(vf_miss.returncode, 1)
        self.assertIn("MISSING", vf_miss.stdout)
        self.assertIn("Verified 0 of 1 files: FAIL", vf_miss.stdout)

    def test_include_home_opt_in_and_unpinned_input_warning(self) -> None:
        cfg = self.project / "cfg.json"
        cfg.write_text(json.dumps({"work_dir": f"{self.fake_home}/work"}), encoding="utf-8")
        out_manifest = self.project / "m.json"

        res = self._run(
            [
                "capture",
                "--out",
                str(out_manifest),
                "--root",
                str(self.project),
                "--config",
                str(cfg),
                "--input",
                "dataset=https://example.com/dataset",
                "--include-home",
            ]
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("warning: input 'dataset' is not pinned", res.stderr)
        manifest = json.loads(out_manifest.read_text(encoding="utf-8"))
        self.assertFalse(manifest["reproducible"])
        self.assertEqual(manifest["config"]["work_dir"], f"{self.fake_home}/work")

    def test_diff_severities_and_fail_at_thresholds(self) -> None:
        _write_exe(self.stub_bin / "node", "#!/bin/sh\necho v22.10.0\n")
        _write_exe(
            self.stub_bin / "nvidia-smi",
            "#!/bin/sh\necho 'NVIDIA A100, 550.54.14, 81920 MiB'\n",
        )
        _init_git_repo(self.project)
        (self.project / "uv.lock").write_text("v1\n", encoding="utf-8")
        git_env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        subprocess.run(["git", "add", "uv.lock"], cwd=self.project, env=git_env, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "lock"], cwd=self.project, env=git_env, check=True)

        manifest_path = self.root / "manifest.json"
        cap = self._run(["capture", "--out", str(manifest_path), "--root", str(self.project)])
        self.assertEqual(cap.returncode, 0, cap.stderr)

        # Exact match -> exit 0
        d0 = self._run(["diff", str(manifest_path), "--root", str(self.project)])
        self.assertEqual(d0.returncode, 0, d0.stdout)

        # Low diff: LANG changed -> exit 1 default, exit 0 with --fail-at high
        low_env = self._base_env({"LANG": "en_US.UTF-8"})
        d_low = self._run(["diff", str(manifest_path), "--root", str(self.project)], env=low_env)
        self.assertEqual(d_low.returncode, 1, d_low.stdout)
        d_low_ok = self._run(
            ["diff", str(manifest_path), "--root", str(self.project), "--fail-at", "high"],
            env=low_env,
        )
        self.assertEqual(d_low_ok.returncode, 0, d_low_ok.stdout)

        # Medium diff: extra lockfile added -> exit 2 default, exit 0 with --fail-at high
        (self.project / "requirements.txt").write_text("pytest==8.0.0\n", encoding="utf-8")
        # Wait: creating an untracked file also marks git dirty (HIGH)! So test medium via diff_manifest directly,
        # and verify dirty working tree triggers HIGH (exit 3) via CLI.
        d_dirty = self._run(
            ["diff", str(manifest_path), "--root", str(self.project), "--fail-at", "high"]
        )
        self.assertEqual(d_dirty.returncode, 3, d_dirty.stdout)
        (self.project / "requirements.txt").unlink()

        # High diff: GPU driver updated via stub -> exit 3
        _write_exe(
            self.stub_bin / "nvidia-smi",
            "#!/bin/sh\necho 'NVIDIA A100, 565.00.00, 81920 MiB'\n",
        )
        d_drv = self._run(
            ["diff", str(manifest_path), "--root", str(self.project), "--fail-at", "high"]
        )
        self.assertEqual(d_drv.returncode, 3, d_drv.stdout)
        self.assertIn("driver_version", d_drv.stdout)

        # Critical diff: Node major version bump -> exit 4, --fail-at none -> exit 0
        _write_exe(self.stub_bin / "node", "#!/bin/sh\necho v24.0.0\n")
        d_crit = self._run(
            ["diff", str(manifest_path), "--root", str(self.project), "--fail-at", "high"]
        )
        self.assertEqual(d_crit.returncode, 4, d_crit.stdout)
        d_none = self._run(
            ["diff", str(manifest_path), "--root", str(self.project), "--fail-at", "none"]
        )
        self.assertEqual(d_none.returncode, 0, d_none.stdout)

    def test_diff_does_not_mutate_manifest_and_flags_local_pkg(self) -> None:
        manifest = {
            "tool": {
                "git": {"commit": "aaa", "branch": "main", "dirty": False},
                "package": {"name": "demo", "version": "1.0.0", "origin": "local", "editable": True},
            },
            "environment": {
                "os": {"system": "Linux", "release": "6.8", "machine": "x86_64"},
                "cpu": {"model": "CPU-A", "count": 8},
                "python": {"version": "3.12.1", "major_minor": "3.12"},
                "node": None,
                "gpu": [],
                "lockfiles": {"uv.lock": {"sha256": "1111111111111111", "size": 10}},
                "env": {"TZ": "UTC"},
            },
        }
        snapshot_before = copy.deepcopy(manifest)
        current_env = copy.deepcopy(manifest["environment"])
        current_env["os"]["release"] = "6.11"  # medium
        report = repro_manifest.diff_manifest(
            manifest,
            current_env,
            {"commit": "aaa", "branch": "main", "dirty": False},
            {"name": "demo", "version": "1.0.0", "origin": "local", "editable": True},
        )
        self.assertEqual(manifest, snapshot_before)
        self.assertEqual(report["worst_severity"], "critical")
        fields = {d["field"]: d["severity"] for d in report["diffs"]}
        self.assertEqual(fields["tool.package.origin"], "critical")
        self.assertEqual(fields["environment.os.release"], "medium")

    def test_pep610_direct_url_parsing(self) -> None:
        class FakeDist:
            def __init__(self, version: str, direct_url: str | None) -> None:
                self.version = version
                self.metadata = {"Name": "sample-pkg"}
                self._direct_url = direct_url

            def read_text(self, filename: str) -> str | None:
                return self._direct_url if filename == "direct_url.json" else None

        vcs_json = json.dumps(
            {
                "url": "https://user:secret@github.com/org/repo.git",
                "vcs_info": {"vcs": "git", "commit_id": "deadbeef1234", "requested_revision": "main"},
            }
        )
        with mock.patch("importlib.metadata.distribution", return_value=FakeDist("0.2.0", vcs_json)):
            info = repro_manifest.capture_package_provenance("sample-pkg")
        self.assertEqual(info["origin"], "vcs")
        self.assertEqual(info["commit_id"], "deadbeef1234")
        self.assertNotIn("secret", info["url"])
        self.assertIn("<REDACTED>", info["url"])

        local_json = json.dumps({"url": f"file://{self.fake_home}/src/pkg", "dir_info": {"editable": True}})
        with mock.patch("importlib.metadata.distribution", return_value=FakeDist("0.2.0", local_json)):
            info_local = repro_manifest.capture_package_provenance(
                "sample-pkg", include_home=False, home=str(self.fake_home)
            )
        self.assertEqual(info_local["origin"], "local")
        self.assertTrue(info_local["editable"])
        self.assertNotIn(str(self.fake_home), info_local["url"])

    def test_nvidia_smi_timeout_returns_empty(self) -> None:
        _write_exe(self.stub_bin / "nvidia-smi", "#!/bin/sh\nsleep 2\n")
        with mock.patch.dict(os.environ, {"PATH": str(self.stub_bin) + os.pathsep + os.environ.get("PATH", "")}):
            with mock.patch.object(repro_manifest, "SUBPROCESS_TIMEOUT_S", 0.05):
                gpus = repro_manifest.capture_gpu_info()
        self.assertEqual(gpus, [])

    def test_auto_pin_local_git_input_and_directory_output(self) -> None:
        sub_repo = self.root / "upstream_dataset"
        sub_repo.mkdir()
        sub_commit = _init_git_repo(sub_repo)

        out_dir = self.project / "bundle"
        (out_dir / "nested").mkdir(parents=True)
        (out_dir / "a.txt").write_text("alpha\n", encoding="utf-8")
        (out_dir / "nested" / "b.txt").write_text("beta\n", encoding="utf-8")

        manifest_path = self.project / "manifest.json"
        res = self._run(
            [
                "capture",
                "--out",
                str(manifest_path),
                "--root",
                str(self.project),
                "--input",
                f"ds={sub_repo}",
                "--output",
                str(out_dir),
            ]
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["inputs"][0]["rev"], sub_commit)
        self.assertTrue(manifest["inputs"][0]["pinned"])
        self.assertEqual([o["path"] for o in manifest["outputs"]], ["bundle/a.txt", "bundle/nested/b.txt"])

        # Dirtying the input git repo marks it unpinned on capture.
        (sub_repo / "untracked.txt").write_text("dirty\n", encoding="utf-8")
        res_dirty = self._run(
            [
                "capture",
                "--out",
                str(manifest_path),
                "--root",
                str(self.project),
                "--input",
                f"ds={sub_repo}",
            ]
        )
        self.assertEqual(res_dirty.returncode, 0)
        manifest_dirty = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertFalse(manifest_dirty["inputs"][0]["pinned"])
        self.assertTrue(manifest_dirty["inputs"][0]["dirty"])
        self.assertFalse(manifest_dirty["reproducible"])

    def test_minimal_toml_fallback_parser(self) -> None:
        parsed = repro_manifest._parse_minimal_toml(
            'name = "demo"\ncount = 4\nenabled = true\n[sec]\nratio = 0.5\n'
        )
        self.assertEqual(parsed, {"name": "demo", "count": 4, "enabled": True, "sec": {"ratio": 0.5}})

    def test_manifest_outside_outputs_dir_verify_from_third_dir_and_root_override(self) -> None:
        (self.project / "README.md").write_text("hello repro\n", encoding="utf-8")
        (self.project / "sub").mkdir()
        (self.project / "sub" / "data.txt").write_text("payload\n", encoding="utf-8")

        manifest_dir = self.root / "other_dir" / "nested"
        manifest_path = manifest_dir / "m.json"
        third_dir = self.root / "third_cwd"
        third_dir.mkdir()

        # Capture from project cwd with manifest written to a different directory.
        cap = self._run(
            ["capture", "--out", str(manifest_path), "--output", "README.md", "--output", "sub/data.txt"],
            cwd=self.project,
        )
        self.assertEqual(cap.returncode, 0, cap.stderr)

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest.get("root"), "../../project")
        self.assertEqual([o["path"] for o in manifest["outputs"]], ["README.md", "sub/data.txt"])

        # Verify from same cwd with no flags.
        vf_same = self._run(["verify", str(manifest_path)], cwd=self.project)
        self.assertEqual(vf_same.returncode, 0, vf_same.stdout + vf_same.stderr)
        self.assertIn("Verified 2 of 2 files: OK", vf_same.stdout)

        # Verify from a third directory with no flags.
        vf_third = self._run(["verify", str(manifest_path)], cwd=third_dir)
        self.assertEqual(vf_third.returncode, 0, vf_third.stdout + vf_third.stderr)
        self.assertIn("Verified 2 of 2 files: OK", vf_third.stdout)

        # Copy intact files to a relocated directory before tampering with original.
        relocated = self.root / "relocated"
        (relocated / "sub").mkdir(parents=True)
        (relocated / "README.md").write_text("hello repro\n", encoding="utf-8")
        (relocated / "sub" / "data.txt").write_text("payload\n", encoding="utf-8")

        # Tamper with one original file -> summary reports 1 of 2 FAIL.
        (self.project / "README.md").write_text("changed\n", encoding="utf-8")
        vf_fail = self._run(["verify", str(manifest_path)], cwd=third_dir)
        self.assertEqual(vf_fail.returncode, 1)
        self.assertIn("MISMATCH", vf_fail.stdout)
        self.assertIn("Verified 1 of 2 files: FAIL", vf_fail.stdout)

        # --root overrides manifest's root hint and verifies relocated copy cleanly.
        vf_override = self._run(["verify", str(manifest_path), "--root", str(relocated)], cwd=third_dir)
        self.assertEqual(vf_override.returncode, 0, vf_override.stdout + vf_override.stderr)
        self.assertIn("Verified 2 of 2 files: OK", vf_override.stdout)

    def test_project_under_home_manifest_outside_home_redacts_home_and_verifies(self) -> None:
        repo_in_home = self.fake_home / "development" / "demo_repo"
        repo_in_home.mkdir(parents=True)
        (repo_in_home / "README.md").write_text("inside home\n", encoding="utf-8")

        manifest_path = self.root / "outside_home" / "m.json"
        third_dir = self.root / "third_dir"
        third_dir.mkdir()

        # Exact repro: cd ~/development/demo_repo; capture --out /other/dir/m.json --output README.md
        cap = self._run(
            ["capture", "--out", str(manifest_path), "--output", "README.md"],
            cwd=repo_in_home,
        )
        self.assertEqual(cap.returncode, 0, cap.stderr)

        raw_text = manifest_path.read_text(encoding="utf-8")
        self.assertNotIn(str(self.fake_home), raw_text)
        manifest = json.loads(raw_text)
        self.assertEqual(manifest.get("root"), "~/development/demo_repo")

        # Verify from a third directory with no flags finds ~/development/demo_repo/README.md.
        vf = self._run(["verify", str(manifest_path)], cwd=third_dir)
        self.assertEqual(vf.returncode, 0, vf.stdout + vf.stderr)
        self.assertIn("Verified 1 of 1 files: OK", vf.stdout)

        # --allow-home-paths alias allows recording direct relative/home path.
        manifest_allow = self.root / "outside_home" / "m_allow.json"
        cap_allow = self._run(
            ["capture", "--out", str(manifest_allow), "--output", "README.md", "--allow-home-paths"],
            cwd=repo_in_home,
        )
        self.assertEqual(cap_allow.returncode, 0, cap_allow.stderr)
        vf_allow = self._run(["verify", str(manifest_allow)], cwd=third_dir)
        self.assertEqual(vf_allow.returncode, 0, vf_allow.stdout + vf_allow.stderr)
        self.assertIn("Verified 1 of 1 files: OK", vf_allow.stdout)


if __name__ == "__main__":
    unittest.main()
