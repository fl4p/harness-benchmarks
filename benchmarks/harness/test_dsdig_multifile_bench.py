"""Offline baseline-fail calibration and dry-run tests for dsdig_multifile_bench.py."""

from pathlib import Path
import tempfile
import unittest

import dsdig_multifile_bench as mf
import dsdig_review_bench as rb


class DsdigMultifileBenchTests(unittest.TestCase):
    def test_all_five_baselines_fail_on_unmodified_snapshot(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="mf-cal-") as td:
            snap = Path(td) / "snapshot"
            rb.build_snapshot(rb.DEFAULT_SOURCE, snap)
            for name in mf.TASKS:
                g = mf.grade_worktree(snap, name)
                self.assertFalse(
                    g["passed"], f"Baseline unexpectedly passed for {name}:\n{g['log']}"
                )

    def test_dry_run_resolves_both_worker_arms(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="mf-dry-") as td:
            out = Path(td) / "run"
            rc = mf.main(
                [
                    "--out",
                    str(out),
                    "--tasks",
                    "dash_folding_across_parsers",
                    "--arms",
                    "pi-minimal",
                    "freehand-compact-both",
                    "--repeat",
                    "1",
                    "--jobs",
                    "2",
                ]
            )
            self.assertEqual(rc, 0)
            text = (out / "results.json").read_text()
            self.assertIn('"harness": "pi-minimal"', text)
            self.assertIn('"prompt_mode": "compact-both"', text)


if __name__ == "__main__":
    unittest.main()
