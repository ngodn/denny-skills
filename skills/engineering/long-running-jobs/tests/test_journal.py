#!/usr/bin/env python3
"""Unit tests for journal.py (stdlib only, simulated mid-run crash + concurrent writers)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "journal.py"

spec = importlib.util.spec_from_file_location("journal", SCRIPT_PATH)
assert spec is not None and spec.loader is not None
journal_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(journal_mod)

JobJournal = journal_mod.JobJournal
JournalStateError = journal_mod.JournalStateError


class TestJobJournal(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.journal_path = self.root / "job.jsonl"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_cli(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_help_flags_exit_zero(self) -> None:
        for args in (
            ["--help"],
            ["start", "--help"],
            ["record", "--help"],
            ["finish", "--help"],
            ["status", "--help"],
            ["resume-point", "--help"],
        ):
            res = self._run_cli(args)
            self.assertEqual(res.returncode, 0, f"{args} failed: {res.stderr}")
            self.assertIn("usage:", res.stdout.lower())

    def test_cli_lifecycle_and_state_guards(self) -> None:
        # Before creation: status reports not_started.
        st0 = self._run_cli(["status", str(self.journal_path), "--json"])
        self.assertEqual(st0.returncode, 0, st0.stderr)
        data0 = json.loads(st0.stdout)
        self.assertEqual(data0["state"], "not_started")
        self.assertEqual(data0["recommended_action"], "start")

        # Recording before start fails cleanly.
        bad_rec = self._run_cli(["record", str(self.journal_path), "--step", "s1"])
        self.assertNotEqual(bad_rec.returncode, 0)
        self.assertIn("in_progress", bad_rec.stderr)

        # Start run.
        r_start = self._run_cli(
            [
                "start",
                str(self.journal_path),
                "--job-id",
                "run-001",
                "--total",
                "3",
                "--meta",
                '{"kind":"batch"}',
            ]
        )
        self.assertEqual(r_start.returncode, 0, r_start.stderr)

        # Starting again while in_progress fails without --force.
        r_dup = self._run_cli(["start", str(self.journal_path)])
        self.assertNotEqual(r_dup.returncode, 0)

        # Record steps: ok, failed, then retried ok, plus skipped.
        self.assertEqual(
            self._run_cli(["record", str(self.journal_path), "--step", "s1", "--data", '{"n":1}']).returncode,
            0,
        )
        self.assertEqual(
            self._run_cli(["record", str(self.journal_path), "--step", "s2", "--status", "failed"]).returncode,
            0,
        )
        rp_mid = json.loads(
            self._run_cli(["resume-point", str(self.journal_path), "--json"]).stdout
        )
        self.assertEqual(rp_mid["completed_steps"], ["s1"])
        self.assertEqual(rp_mid["failed_steps"], ["s2"])

        # Retrying s2 as ok moves it to completed_steps.
        self.assertEqual(
            self._run_cli(["record", str(self.journal_path), "--step", "s2", "--status", "ok"]).returncode,
            0,
        )
        self.assertEqual(
            self._run_cli(["record", str(self.journal_path), "--step", "s3", "--status", "skipped"]).returncode,
            0,
        )

        # Finish run.
        r_fin = self._run_cli(
            ["finish", str(self.journal_path), "--status", "finished", "--summary", '{"ok":3}']
        )
        self.assertEqual(r_fin.returncode, 0, r_fin.stderr)

        st_done = json.loads(self._run_cli(["status", str(self.journal_path), "--json"]).stdout)
        self.assertEqual(st_done["state"], "finished")
        self.assertEqual(st_done["completed_count"], 3)
        self.assertEqual(st_done["failed_count"], 0)
        self.assertEqual(st_done["recommended_action"], "inspect")
        self.assertEqual(st_done["summary"], {"ok": 3})

        # Starting a new epoch preserves previous epoch in append-only file.
        r_epoch2 = self._run_cli(["start", str(self.journal_path), "--job-id", "run-002", "--total", "2"])
        self.assertEqual(r_epoch2.returncode, 0, r_epoch2.stderr)
        j = JobJournal(self.journal_path)
        self.assertEqual(j.status()["run_id"], "run-002")
        self.assertEqual(j.status()["epochs"], 2)
        self.assertEqual(j.status()["completed_count"], 0)
        self.assertGreater(len(j.events(all_epochs=True)), len(j.events(all_epochs=False)))

    def test_simulated_mid_run_crash_and_truncated_line_recovery(self) -> None:
        worker_script = self.root / "crash_worker.py"
        worker_script.write_text(
            textwrap.dedent(
                f"""\
                import importlib.util, os, sys
                from pathlib import Path

                spec = importlib.util.spec_from_file_location("journal", {str(SCRIPT_PATH)!r})
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)

                j = mod.JobJournal(sys.argv[1])
                mode = sys.argv[2]
                items = [f"item-{{i}}" for i in range(10)]

                if mode == "crash":
                    j.start(job_id="crash-run", total=len(items))
                    for item in items[:5]:
                        j.record(item, status="ok", data={{"item": item}})
                    # Simulate sudden crash / power loss mid-write of next line (no newline).
                    with open(sys.argv[1], "ab") as fh:
                        fh.write(b'{{"type":"step","run_id":"crash-run","step":"item-5","sta')
                    os._exit(137)
                elif mode == "resume":
                    rp = j.resume_point()
                    done = set(rp["completed_steps"])
                    executed = []
                    for item in items:
                        if item in done:
                            continue
                        j.record(item, status="ok", data={{"item": item}})
                        executed.append(item)
                    j.finish(status="finished", summary={{"resumed_executed": executed}})
                """
            ),
            encoding="utf-8",
        )

        # Phase 1: run until simulated crash.
        crash_proc = subprocess.run(
            [sys.executable, str(worker_script), str(self.journal_path), "crash"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(crash_proc.returncode, 137)

        # Inspect crashed journal: must not raise, must detect in_progress + 1 corrupt line.
        j = JobJournal(self.journal_path)
        st = j.status()
        self.assertEqual(st["state"], "in_progress")
        self.assertEqual(st["run_id"], "crash-run")
        self.assertEqual(st["completed_count"], 5)
        self.assertEqual(st["corrupt_lines"], 1)
        self.assertEqual(st["recommended_action"], "continue")

        rp = j.resume_point()
        self.assertEqual(rp["completed_steps"], [f"item-{i}" for i in range(5)])
        self.assertEqual(rp["next_index"], 5)

        # Phase 2: resume from journal; must recover past truncated line without duplicating work.
        resume_proc = subprocess.run(
            [sys.executable, str(worker_script), str(self.journal_path), "resume"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(resume_proc.returncode, 0, resume_proc.stderr)

        st_final = j.status()
        self.assertEqual(st_final["state"], "finished")
        self.assertEqual(st_final["completed_count"], 10)
        self.assertEqual(st_final["step_events"], 10)
        self.assertEqual(st_final["corrupt_lines"], 1)  # original truncated line preserved safely
        self.assertEqual(st_final["summary"]["resumed_executed"], [f"item-{i}" for i in range(5, 10)])

    def test_two_concurrent_writers_no_corruption_or_lost_steps(self) -> None:
        j = JobJournal(self.journal_path)
        j.start(job_id="concurrent-run", total=100)

        writer_script = self.root / "concurrent_writer.py"
        writer_script.write_text(
            textwrap.dedent(
                f"""\
                import importlib.util, sys

                spec = importlib.util.spec_from_file_location("journal", {str(SCRIPT_PATH)!r})
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)

                j = mod.JobJournal(sys.argv[1])
                prefix = sys.argv[2]
                count = int(sys.argv[3])
                for i in range(count):
                    j.record(f"{{prefix}}-{{i:03d}}", status="ok", data={{"worker": prefix, "i": i}})
                """
            ),
            encoding="utf-8",
        )

        p1 = subprocess.Popen(
            [sys.executable, str(writer_script), str(self.journal_path), "w1", "50"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        p2 = subprocess.Popen(
            [sys.executable, str(writer_script), str(self.journal_path), "w2", "50"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        out1, err1 = p1.communicate(timeout=30)
        out2, err2 = p2.communicate(timeout=30)
        self.assertEqual(p1.returncode, 0, f"w1 failed: {out1}{err1}")
        self.assertEqual(p2.returncode, 0, f"w2 failed: {out2}{err2}")

        # Every single line in the file must parse cleanly as JSON.
        raw_lines = [ln for ln in self.journal_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(raw_lines), 101)  # 1 start + 100 steps
        for idx, line in enumerate(raw_lines):
            parsed = json.loads(line)
            self.assertIsInstance(parsed, dict, f"Line {idx} not a dict")

        st = j.status()
        self.assertEqual(st["corrupt_lines"], 0)
        self.assertEqual(st["completed_count"], 100)
        rp = j.resume_point()
        expected_steps = {f"w1-{i:03d}" for i in range(50)} | {f"w2-{i:03d}" for i in range(50)}
        self.assertEqual(set(rp["completed_steps"]), expected_steps)

    def test_force_restart_over_in_progress_api(self) -> None:
        j = JobJournal(self.journal_path)
        j.start(job_id="first", total=5)
        j.record("a")
        with self.assertRaises(JournalStateError):
            j.start(job_id="second", force=False)
        j.start(job_id="second", total=2, force=True)
        self.assertEqual(j.status()["run_id"], "second")
        self.assertEqual(j.status()["completed_count"], 0)
        self.assertEqual(j.status()["epochs"], 2)


if __name__ == "__main__":
    unittest.main()
