"""Offline calibration and verification tests for dsdig_worker_bench.py."""

from pathlib import Path
import tempfile
import unittest

import dsdig_worker_bench as wb
import dsdig_worker_tasks as wt


class DsdigWorkerBenchTests(unittest.TestCase):
    def test_calibrate_all_six_tasks_baseline_fail_and_reference_pass(self):
        for name in wt.TASKS:
            with tempfile.TemporaryDirectory(dir="/private/tmp", prefix=f"cal-{name}-") as td:
                base_dir = Path(td) / "base"
                wb.prepare_worktree(base_dir, name, use_reference=False)
                g_base = wb.grade_submission(base_dir, name)
                self.assertFalse(g_base["public_ok"], f"{name} baseline should fail public")
                self.assertFalse(g_base["hidden_ok"], f"{name} baseline should fail hidden")
                self.assertFalse(g_base["passed"], f"{name} baseline should not pass")

                ref_dir = Path(td) / "ref"
                wb.prepare_worktree(ref_dir, name, use_reference=True)
                g_ref = wb.grade_submission(ref_dir, name)
                self.assertTrue(g_ref["public_ok"], f"{name} ref failed public:\n{g_ref['public_log']}")
                self.assertTrue(g_ref["hidden_ok"], f"{name} ref failed hidden:\n{g_ref['hidden_log']}")
                self.assertTrue(g_ref["passed"], f"{name} ref should pass")

    def test_grader_rejects_empty_and_tampered_tests(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="cal-bad-") as td:
            d = Path(td) / "w"
            wb.prepare_worktree(d, "role_score", use_reference=True)
            # Tamper with test_public.py -> must fail even with valid reference code!
            (d / "test_public.py").write_text("# tampered\n")
            g = wb.grade_submission(d, "role_score")
            self.assertTrue(g["tests_modified"])
            self.assertFalse(g["passed"])

            # Empty module -> must fail!
            (d / "test_public.py").write_text(wt.TASKS["role_score"]["test_public"])
            (d / "role_score.py").write_text("")
            g2 = wb.grade_submission(d, "role_score")
            self.assertFalse(g2["passed"])

    def test_dry_run_resolves_all_three_worker_arms(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="w-dry-") as td:
            out = Path(td) / "run"
            rc = wb.main(
                [
                    "--out",
                    str(out),
                    "--tasks",
                    "role_score",
                    "--arms",
                    "pi-minimal",
                    "pi-4tool",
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
            self.assertIn('"harness": "pi-tools"', text)
            self.assertIn('"prompt_mode": "compact-both"', text)


if __name__ == "__main__":
    unittest.main()
