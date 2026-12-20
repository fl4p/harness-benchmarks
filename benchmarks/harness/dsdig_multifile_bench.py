#!/usr/bin/env python3
"""Multi-file bug-fix worker benchmark inside the full 833-file dsdig snapshot.

Compares `pi-minimal` vs `freehand-compact-both` (the current production `worker`
default in skills/delegate/assets/defaults.yaml) on 5 real multi-file codebase tasks
requiring cross-file navigation and coordinated edits across `src/` and `out/`.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import json
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

import dsdig_review_bench as rb

DELEGATE = Path.home() / ".local/bin/delegate"
SEED = 20261220

ARMS: dict[str, dict[str, str | None]] = {
    "pi-minimal": {
        "harness": "pi-minimal",
        "prompt": None,
        "expected_prompt": "native",
    },
    "freehand-compact-both": {
        "harness": "freehand",
        "prompt": "compact-both",
        "expected_prompt": "compact-both",
    },
}

TASKS: dict[str, dict[str, object]] = {
    "atomic_queue_barrier": {
        "files": [
            "out/registered-dec17/study.py",
            "out/registered-dec17/score_queue.sh",
        ],
        "prompt": (
            "Fix two related reliability defects found during code review in `out/registered-dec17/`:\n"
            "1. In `out/registered-dec17/study.py`, `save(name, obj)` currently opens `(here / name)` with mode `'x'` and writes JSON directly (non-atomic). "
            "Make `save(name, obj)` atomic: write JSON (`allow_nan=False`) to a unique temporary file in the same directory as `(here / name)`, flush/close it, "
            "and atomically publish it WITHOUT overwriting an existing file (e.g. `os.link(tmp, target)` then remove `tmp`), so if `(here / name)` already exists "
            "it still raises `FileExistsError`, and on any exception no partial target or stray temp file is left behind.\n"
            "2. In `out/registered-dec17/score_queue.sh`, the barrier currently waits only for `base_testtransfer_0.json` and `base_repsteep_180.json` using `test -s` + `sleep 2`. "
            "Inspect `out/registered-dec17/read_base.py` and `out/registered-dec17/presence_trial.py` to get the exact 8 primary block filenames (`teststeep` 0..240, `testplain` 0..60, `testtransfer` 0) "
            "and 4 repeat block filenames (`repsteep` 0..180). Refactor `score_queue.sh` to:\n"
            "   - Define a function `wait_blocks()` taking a list of JSON filenames and returning 0 only once EVERY listed file exists, is non-empty, and parses cleanly as valid JSON via Python (`python3 -c \"import json,sys; json.load(open(sys.argv[1]))\"`). "
            "Respect optional env vars `WAIT_MAX_ITERS` (default 650) and `WAIT_SLEEP_SECS` (default 5) so tests can run fast.\n"
            "   - Guard the top-level execution (`cd`, `wait_blocks ...`, `presence_trial.py primary/repeat`) with `if [[ \"${BASH_SOURCE[0]}\" == \"$0\" ]]; then ... fi` so the script can be sourced in tests without running `presence_trial.py`.\n"
            "Verify both fixes with focused tests in `$TMPDIR` (do not leave test files in the repo)."
        ),
        "grader": """import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(os.environ["BENCH_REPO"])
sys.path.insert(0, str(REPO / "out/registered-dec17"))
import study


class TestAtomicQueueBarrier(unittest.TestCase):
    def test_study_save_atomic_and_exclusive(self):
        with tempfile.TemporaryDirectory() as td:
            old_here = study.here
            study.here = Path(td)
            try:
                study.save("a.json", {"ok": 1, "vals": [1, 2, 3]})
                self.assertEqual(json.loads((Path(td) / "a.json").read_text()), {"ok": 1, "vals": [1, 2, 3]})
                # Must not leave stray temp files
                self.assertEqual(sorted(p.name for p in Path(td).iterdir()), ["a.json"])
                # Exclusive semantics: existing file must raise FileExistsError and remain intact
                with self.assertRaises(FileExistsError):
                    study.save("a.json", {"ok": 2})
                self.assertEqual(json.loads((Path(td) / "a.json").read_text()), {"ok": 1, "vals": [1, 2, 3]})
                self.assertEqual(sorted(p.name for p in Path(td).iterdir()), ["a.json"])
                # Invalid NaN must raise ValueError and leave no partial/temp file
                with self.assertRaises(ValueError):
                    study.save("bad.json", {"x": float("nan")})
                self.assertEqual(sorted(p.name for p in Path(td).iterdir()), ["a.json"])
                # Verify source actually uses temp + atomic link/rename rather than direct open('x')
                src = (REPO / "out/registered-dec17/study.py").read_text()
                self.assertTrue("link(" in src or "replace(" in src or "rename(" in src)
            finally:
                study.here = old_here

    def test_score_queue_checks_all_blocks_and_valid_json(self):
        script = REPO / "out/registered-dec17/score_queue.sh"
        text = script.read_text()
        for expected in (
            "base_teststeep_0.json", "base_teststeep_60.json", "base_teststeep_120.json",
            "base_teststeep_180.json", "base_teststeep_240.json",
            "base_testplain_0.json", "base_testplain_60.json", "base_testtransfer_0.json",
            "base_repsteep_0.json", "base_repsteep_60.json", "base_repsteep_120.json", "base_repsteep_180.json",
        ):
            self.assertIn(expected, text, f"score_queue.sh missing {expected}")
        with tempfile.TemporaryDirectory() as td:
            # Partial / truncated JSON must FAIL wait_blocks
            (Path(td) / "b1.json").write_text('{"a": 1}')
            (Path(td) / "b2.json").write_text('{"truncated": ')
            cmd_bad = f'source "{script}" && cd "{td}" && WAIT_MAX_ITERS=2 WAIT_SLEEP_SECS=0 wait_blocks b1.json b2.json'
            r_bad = subprocess.run(["/bin/bash", "-c", cmd_bad], capture_output=True, text=True)
            self.assertNotEqual(r_bad.returncode, 0, "wait_blocks accepted truncated JSON")
            # Missing block must FAIL wait_blocks
            cmd_miss = f'source "{script}" && cd "{td}" && WAIT_MAX_ITERS=2 WAIT_SLEEP_SECS=0 wait_blocks b1.json missing.json'
            r_miss = subprocess.run(["/bin/bash", "-c", cmd_miss], capture_output=True, text=True)
            self.assertNotEqual(r_miss.returncode, 0, "wait_blocks accepted missing file")
            # Valid JSON files must PASS wait_blocks
            (Path(td) / "b2.json").write_text('{"b": 2}')
            cmd_ok = f'source "{script}" && cd "{td}" && WAIT_MAX_ITERS=2 WAIT_SLEEP_SECS=0 wait_blocks b1.json b2.json'
            r_ok = subprocess.run(["/bin/bash", "-c", cmd_ok], capture_output=True, text=True)
            self.assertEqual(r_ok.returncode, 0, f"wait_blocks rejected valid JSON: {r_ok.stderr}")


if __name__ == "__main__":
    unittest.main()
""",
    },
    "dash_folding_across_parsers": {
        "files": [
            "src/datasheet_chart_digitizer/charge_units.py",
            "src/datasheet_chart_digitizer/transfer_temperature_labels.py",
            "src/datasheet_chart_digitizer/finder_caption_side.py",
        ],
        "prompt": (
            "Three parsers in `src/datasheet_chart_digitizer/` fail on Unicode dash variants (such as U+2010 hyphen, U+2011 non-breaking hyphen, U+2012 figure dash, U+2013 en-dash, U+2014 em-dash, U+2212 minus, U+FE63 small hyphen-minus, U+FF0D fullwidth hyphen-minus) "
            "even though `src/datasheet_chart_digitizer/text_dashes.py` already provides `normalize_dashes(text)`:\n"
            "1. `src/datasheet_chart_digitizer/charge_units.py`: `gate_charge_unit(text)` fails on hyphenated forms like `'nano\\u2011coulombs'` or `'micro\\u2212coulombs'`. Route it through `normalize_dashes` while preserving mixed-unit refusal (e.g. `'nano\\u2011coulombs / uC'` -> `None`).\n"
            "2. `src/datasheet_chart_digitizer/transfer_temperature_labels.py`: `normalize_temperature_text(text)` only hand-replaces 3 dash characters, missing U+2010, U+2012, U+2014, U+FE63, U+FF0D. Route it through `normalize_dashes` while preserving degree/sign/spacing normalizations and `temperatures()` / `temperature_labels()`.\n"
            "3. `src/datasheet_chart_digitizer/finder_caption_side.py`: `_is_tick_row(text)` misses dash variants like `'\\u201340 \\u201320 0 20'` or `'\\uFF0D55 25 125'`. Route it through `normalize_dashes` while preserving `caption_owns_plot_above()` behavior.\n"
            "Verify all three modules with focused tests in `$TMPDIR` (using `PYTHONPATH=src`)."
        ),
        "grader": """import os
import sys
import unittest
from pathlib import Path

REPO = Path(os.environ["BENCH_REPO"])
sys.path.insert(0, str(REPO / "src"))

from datasheet_chart_digitizer import charge_units, finder_caption_side, transfer_temperature_labels


class TestDashFoldingAcrossParsers(unittest.TestCase):
    def test_charge_units_unicode_dashes(self):
        self.assertEqual(charge_units.gate_charge_unit("Gate Charge (nano\\u2011coulombs)"), "nC")
        self.assertEqual(charge_units.gate_charge_unit("micro\\u2212coulombs"), "uC")
        self.assertEqual(charge_units.gate_charge_unit("nano\\u2013coulomb"), "nC")
        self.assertEqual(charge_units.gate_charge_unit("micro\\uff0dcoulombs"), "uC")
        # Mixed units must still be refused
        self.assertIsNone(charge_units.gate_charge_unit("nano\\u2011coulombs / uC"))
        self.assertIsNone(charge_units.gate_charge_unit("capacitance"))

    def test_transfer_temperature_labels_unicode_dashes(self):
        self.assertEqual(
            transfer_temperature_labels.temperatures("Tj = \\u201055°C, 25°C, 125°C"),
            [-55.0, 25.0, 125.0],
        )
        self.assertEqual(
            transfer_temperature_labels.temperatures("\\uff0d40℃  25℃  150℃"),
            [-40.0, 25.0, 150.0],
        )
        self.assertEqual(
            transfer_temperature_labels.temperatures("\\u201255 °C, \\u201420 °C, 175 °C"),
            [-55.0, -20.0, 175.0],
        )
        self.assertEqual(
            transfer_temperature_labels.temperatures("\\ufe6355°C 25°C"),
            [-55.0, 25.0],
        )

    def test_finder_caption_side_tick_row_dashes(self):
        self.assertTrue(finder_caption_side._is_tick_row("\\u201340 \\u201320 0 20 40"))
        self.assertTrue(finder_caption_side._is_tick_row("\\uff0d55 25 125"))
        self.assertTrue(finder_caption_side._is_tick_row("\\u201010 0 10"))
        self.assertFalse(finder_caption_side._is_tick_row("Figure 3. Typical output characteristics"))
        # Integration check via caption_owns_plot_above
        owns = finder_caption_side.caption_owns_plot_above(
            (100.0, 200.0, 250.0, 212.0),
            [("\\u201340 \\u201320 0 20 40", (110.0, 170.0, 240.0, 180.0))],
            page_width=600.0,
            axis_direction=None,
            is_caption_line=lambda s: s.startswith("Figure"),
        )
        self.assertTrue(owns)


if __name__ == "__main__":
    unittest.main()
""",
    },
    "paired_and_namescore_contract": {
        "files": [
            "out/trace-sign-dec16/paired.py",
            "out/missing-hour-dec16/namescore.py",
        ],
        "prompt": (
            "Harden input validation and denominator reporting consistently across two study audit modules:\n"
            "1. In `out/trace-sign-dec16/paired.py`:\n"
            "   - Reject whitespace-only strings (where `not x.strip()`) in `_id`, `_str`, and string `_scale` with `ValueError`.\n"
            "   - Preserve every existing key in `audit(truth, before, after, ids)` and add two top-level integer keys: "
            "`'eligible_charts'` (count of charts in `ids` with `>= 1` truth point) and `'total_truth_positions'` (total truth points across `ids`).\n"
            "2. In `out/missing-hour-dec16/namescore.py`:\n"
            "   - Reject whitespace-only `id` strings (`not rid.strip()`) in `audit(rows)` with `ValueError`.\n"
            "   - Preserve every existing key in `audit(rows)` and add top-level integer key `'total_truth_labels'` (total count of truth labels across the cohort).\n"
            "Verify both modules (including their built-in `__main__` checks if any) without leaving temporary files in the repo."
        ),
        "grader": """import os
import sys
import unittest
from pathlib import Path

REPO = Path(os.environ["BENCH_REPO"])
sys.path.insert(0, str(REPO / "out/trace-sign-dec16"))
sys.path.insert(0, str(REPO / "out/missing-hour-dec16"))
import namescore
import paired


class TestPairedAndNamescoreContract(unittest.TestCase):
    def test_paired_whitespace_and_denominators(self):
        truth = [
            {"id": "c1", "trace": "a", "width": 25, "family": "b", "xscale": "linear", "yscale": "log", "target": 0.5},
            {"id": "c1", "trace": "a", "width": 50, "family": "b", "xscale": "linear", "yscale": "log", "target": 0.7},
        ]
        before = [
            {"id": "c1", "predictions": [{"trace": "a", "width": 25, "family": "b", "xscale": "linear", "yscale": "log", "support": 0.9, "y": 0.5}]},
            {"id": "c2", "predictions": []},
        ]
        after = [
            {"id": "c1", "predictions": [
                {"trace": "a", "width": 25, "family": "b", "xscale": "linear", "yscale": "log", "support": 0.9, "y": 0.5},
                {"trace": "a", "width": 50, "family": "b", "xscale": "linear", "yscale": "log", "support": 0.9, "y": 0.7},
            ]},
            {"id": "c2", "predictions": []},
        ]
        res = paired.audit(truth, before, after, ["c1", "c2"])
        self.assertEqual(res["eligible_charts"], 1)
        self.assertEqual(res["total_truth_positions"], 2)
        self.assertEqual(res["won"], 1)
        # Whitespace-only id / trace / scale rejected
        with self.assertRaises(ValueError):
            paired.audit(truth, before, after, ["   ", "c2"])
        bad_truth = [dict(truth[0], trace="   ")]
        with self.assertRaises(ValueError):
            paired.audit(bad_truth, before, after, ["c1", "c2"])
        bad_scale = [dict(truth[0], xscale=" \\t ")]
        with self.assertRaises(ValueError):
            paired.audit(bad_scale, before, after, ["c1", "c2"])

    def test_namescore_whitespace_and_total_truth(self):
        rows = [
            {"id": "a", "truth": [-55, 25], "before": [25], "after": [-55, 25]},
            {"id": "b", "truth": [25, 125, 175], "before": [25, 125, 175], "after": [25, 125, 175]},
        ]
        res = namescore.audit(rows)
        self.assertEqual(res["total_truth_labels"], 5)
        self.assertEqual(res["n_charts"], 2)
        with self.assertRaises(ValueError):
            namescore.audit([{"id": "   ", "truth": [25], "before": [], "after": []}])


if __name__ == "__main__":
    unittest.main()
""",
    },
    "served_axis_guard_fail_closed": {
        "files": [
            "src/datasheet_chart_digitizer/served_axis_guard.py",
            "src/datasheet_chart_digitizer/numeric_axis.py",
        ],
        "prompt": (
            "Fix fail-closed edge cases across `src/datasheet_chart_digitizer/served_axis_guard.py` and `src/datasheet_chart_digitizer/numeric_axis.py`:\n"
            "1. In `src/datasheet_chart_digitizer/served_axis_guard.py`:\n"
            "   - `_paired_label_ticks(served, labels)` currently pairs ticks by sorting on `t.value`, which silently produces arbitrary pairings if either `served.ticks` or `labels.ticks` contains duplicate numeric values. Return `None` whenever either tick list has duplicate values.\n"
            "   - `problems(checks)` returns `([], [])` when `checks` is an empty dict `{}` (pretending the check passed!). Treat empty `checks` (`not checks`) the same as `None`: return `([], ['served axis grid check not run'])`.\n"
            "   - `refuse_unevaluable(checks, name)` silently returns when `checks` is `None` or empty `{}`. Raise `RuntimeError` mentioning `name` when `checks` is `None` or empty `{}` (in addition to its existing check for any unverified axis with empty `ticks`).\n"
            "2. In `src/datasheet_chart_digitizer/numeric_axis.py`:\n"
            "   - Add a method `pixel(self, value: float) -> float` on `NumericAxis` inverting `value(pixel)` (`coordinate = self.m * pixel + self.b` where `coordinate = math.log10(value)` for `log10` and `value` for `linear`). "
            "Raise `ValueError` if `value` is bool/non-finite, if `self.model == 'log10'` and `value <= 0`, if `self.m == 0` or non-finite, or if the resulting pixel is non-finite.\n"
            "Verify both modules with focused tests in `$TMPDIR` (using `PYTHONPATH=src`)."
        ),
        "grader": """import math
import os
import sys
import unittest
from pathlib import Path

REPO = Path(os.environ["BENCH_REPO"])
sys.path.insert(0, str(REPO / "src"))

from datasheet_chart_digitizer import numeric_axis, served_axis_guard
from datasheet_chart_digitizer.gridline_anchor import GridCheck


class TestServedAxisGuardFailClosed(unittest.TestCase):
    def _axis(self, values, model="linear", m=2.0, b=10.0):
        ticks = tuple(numeric_axis.AxisTick(str(v), float(v), float(i * 10)) for i, v in enumerate(values))
        return numeric_axis.NumericAxis(model=model, m=m, b=b, ticks=ticks, residual_px=0.1, candidate_residuals_px=())

    def test_paired_label_ticks_rejects_duplicates(self):
        good_s = self._axis([1.0, 2.0, 3.0])
        good_l = self._axis([10.0, 20.0, 30.0])
        paired = served_axis_guard._paired_label_ticks(good_s, good_l)
        self.assertIsNotNone(paired)
        self.assertEqual([t.value for t in paired], [1.0, 2.0, 3.0])

        dup_s = self._axis([1.0, 1.0, 3.0])
        self.assertIsNone(served_axis_guard._paired_label_ticks(dup_s, good_l))
        dup_l = self._axis([10.0, 20.0, 20.0])
        self.assertIsNone(served_axis_guard._paired_label_ticks(good_s, dup_l))

    def test_problems_and_refuse_fail_closed_on_empty_or_none(self):
        self.assertEqual(served_axis_guard.problems(None), ([], ["served axis grid check not run"]))
        self.assertEqual(served_axis_guard.problems({}), ([], ["served axis grid check not run"]))
        with self.assertRaises(RuntimeError) as cm1:
            served_axis_guard.refuse_unevaluable(None, "my_chart")
        self.assertIn("my_chart", str(cm1.exception))
        with self.assertRaises(RuntimeError) as cm2:
            served_axis_guard.refuse_unevaluable({}, "my_chart")
        self.assertIn("my_chart", str(cm2.exception))
        # Passing check does not raise
        ok_check = GridCheck(status="passed", reason="", tolerance_px=1.0, ticks=(), ambiguous=0)
        served_axis_guard.refuse_unevaluable({"x": ok_check}, "my_chart")

    def test_numeric_axis_pixel_inverse(self):
        lin = self._axis([0, 10], model="linear", m=0.5, b=-5.0)
        self.assertAlmostEqual(lin.pixel(lin.value(42.0)), 42.0, places=9)
        log = self._axis([1, 100], model="log10", m=0.02, b=-1.0)
        self.assertAlmostEqual(log.pixel(log.value(125.0)), 125.0, places=9)
        with self.assertRaises(ValueError):
            log.pixel(0.0)
        with self.assertRaises(ValueError):
            log.pixel(-5.0)
        with self.assertRaises(ValueError):
            lin.pixel(float("nan"))
        with self.assertRaises(ValueError):
            lin.pixel(True)
        zero_m = self._axis([0, 10], model="linear", m=0.0, b=1.0)
        with self.assertRaises(ValueError):
            zero_m.pixel(1.0)


if __name__ == "__main__":
    unittest.main()
""",
    },
    "sign_policies_strict_validation": {
        "files": [
            "out/trace-sign-dec16/signed_policy.py",
            "out/trace-sign-dec16/expand.py",
        ],
        "prompt": (
            "Fix input-validation gaps across the two sign-recognition policy modules in `out/trace-sign-dec16/`:\n"
            "1. In `out/trace-sign-dec16/signed_policy.py`:\n"
            "   - Require strictly positive `0 < threshold <= 1` (currently `threshold == 0` is accepted, which would treat 0-confidence detections as confident).\n"
            "   - Enforce `-200 <= d['value'] <= 300` on every detection dict (currently unchecked, allowing out-of-range temperature values).\n"
            "2. In `out/trace-sign-dec16/expand.py`:\n"
            "   - Reject detection dicts with unexpected extra keys (require exact keys `{'value', 'score', 'x', 'y', 'scale'}`), matching `signed_policy.py`.\n"
            "   - Accept either a `list` or a `tuple` of length 4 for `box`.\n"
            "Ensure both modules' existing `__main__` self-tests still pass and verify your new checks in `$TMPDIR`."
        ),
        "grader": """import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(os.environ["BENCH_REPO"])
sys.path.insert(0, str(REPO / "out/trace-sign-dec16"))
import expand
import signed_policy


class TestSignPoliciesStrictValidation(unittest.TestCase):
    def test_signed_policy_fixes(self):
        dets = [
            {"value": -25, "score": 0.99, "x": 0, "y": 0, "scale": 5},
            {"value": -10, "score": 0.99, "x": 20, "y": 0, "scale": 5},
        ]
        self.assertEqual(signed_policy.revise([-10, 25], dets), ([-25, -10], [{"from": 25, "to": -25}]))
        # threshold == 0 must raise ValueError
        with self.assertRaises(ValueError):
            signed_policy.revise([-10, 25], dets, threshold=0.0)
        # out-of-range detection value must raise ValueError
        with self.assertRaises(ValueError):
            signed_policy.revise([-10, 25], [{"value": 999, "score": 0.99, "x": 0, "y": 0, "scale": 5}])
        with self.assertRaises(ValueError):
            signed_policy.revise([-10, 25], [{"value": -201, "score": 0.99, "x": 0, "y": 0, "scale": 5}])
        # Existing __main__ self-test passes
        r = subprocess.run([sys.executable, str(REPO / "out/trace-sign-dec16/signed_policy.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_expand_fixes(self):
        P = [0.0, 0.0, 1.0, 0.0]
        D = [
            {"value": 10, "score": 1.0, "x": 10, "y": 10, "scale": 2},
            {"value": 20, "score": 1.0, "x": 100, "y": 10, "scale": 2},
            {"value": 30, "score": 0.999, "x": 200, "y": 10, "scale": 2},
        ]
        # Tuple box must now work
        self.assertEqual(expand.propose([10, 20], P, D, (0, 0, 300, 100)), [10, 20, 30])
        # Extra key in detection must raise ValueError
        bad_det = [dict(D[0], unexpected=1)] + D[1:]
        with self.assertRaises(ValueError):
            expand.propose([10, 20], P, bad_det, [0, 0, 300, 100])
        # Existing __main__ self-test passes
        r = subprocess.run([sys.executable, str(REPO / "out/trace-sign-dec16/expand.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
""",
    },
}

CSV_FIELDS = [
    "round",
    "task",
    "arm",
    "harness",
    "prompt_mode",
    "status",
    "passed",
    "changed_files",
    "returncode",
    "tools",
    "requests",
    "metered",
    "input",
    "cached",
    "uncached_input",
    "output",
    "reasoning",
    "seconds",
    "wall_seconds",
    "estimated_usd",
    "run_id",
    "reported_model",
    "system_sha256",
    "error",
]


def grade_worktree(work_dir: Path, task_name: str, timeout: int = 12) -> dict[str, object]:
    spec = TASKS[task_name]
    diff_proc = subprocess.run(
        ["/usr/bin/git", "status", "--porcelain"],
        cwd=work_dir,
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(work_dir.parent)},
    )
    changed = [ln[3:].strip() for ln in diff_proc.stdout.splitlines() if ln.strip()]
    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="dsdig-mf-grade-") as gd:
        gfile = Path(gd) / "test_grade.py"
        gfile.write_text(str(spec["grader"]))
        try:
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "discover", "-s", gd, "-p", "test_grade.py"],
                cwd=gd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env={
                    "PATH": "/bin:/usr/bin:/opt/homebrew/bin:/usr/local/bin",
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "BENCH_REPO": str(work_dir),
                },
            )
            ok = proc.returncode == 0
            log = (proc.stdout + "\n" + proc.stderr).strip()
        except subprocess.TimeoutExpired:
            ok = False
            log = f"grading timeout after {timeout}s"
    return {"passed": ok, "changed_files": changed, "log": log}


def clone_snapshot(base_snapshot: Path, work_dir: Path) -> None:
    if work_dir.exists():
        shutil.rmtree(work_dir)
    shutil.copytree(base_snapshot, work_dir)


def build_command(
    arm_name: str,
    task_file: Path,
    *,
    dry_run: bool = False,
    effort: str = "high",
    model: str = "fireworks/deepseek-1214",
) -> list[str]:
    spec = ARMS[arm_name]
    cmd = [
        str(DELEGATE),
        "--benchmark",
        "worker",
        "--parent",
        "codex",
        "--harness",
        str(spec["harness"]),
        "--model",
        model,
        "--effort",
        effort,
        "--web",
        "offline",
        "--task",
        str(task_file),
    ]
    if spec["prompt"]:
        cmd.extend(["--prompt", str(spec["prompt"])])
    if dry_run:
        cmd.append("--dry-run")
    return cmd


def make_schedule(
    tasks: list[str], arms: list[str], repeats: int, seed: int
) -> list[tuple[int, str, str]]:
    rng = random.Random(seed)
    plan: list[tuple[int, str, str]] = []
    for r in range(1, repeats + 1):
        t_order = list(tasks)
        rng.shuffle(t_order)
        for t in t_order:
            a_order = list(arms)
            rng.shuffle(a_order)
            for a in a_order:
                plan.append((r, t, a))
    return plan


def run_trial(
    base_snapshot: Path,
    trial_dir: Path,
    round_num: int,
    task_name: str,
    arm_name: str,
    *,
    timeout: int,
    dry_run: bool,
    effort: str,
    model: str,
) -> dict[str, object]:
    trial_dir.mkdir(parents=True, exist_ok=True)
    work_dir = trial_dir / "work"
    clone_snapshot(base_snapshot, work_dir)
    prompt_file = trial_dir / "prompt.txt"
    prompt_file.write_text(str(TASKS[task_name]["prompt"]) + "\n")
    cmd = build_command(arm_name, prompt_file, dry_run=dry_run, effort=effort, model=model)
    t0 = time.monotonic()
    error = None
    rc = None
    stdout_text = ""
    stderr_text = ""
    try:
        proc = subprocess.run(cmd, cwd=work_dir, capture_output=True, text=True, timeout=timeout)
        rc = proc.returncode
        stdout_text = proc.stdout
        stderr_text = proc.stderr
    except subprocess.TimeoutExpired as exc:
        error = f"timeout after {timeout}s"
        stdout_text = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr_text = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
    wall = round(time.monotonic() - t0, 3)
    (trial_dir / "stdout.txt").write_text(stdout_text)
    (trial_dir / "stderr.log").write_text(stderr_text)

    if dry_run:
        route = None
        if rc == 0:
            try:
                route = json.loads(stdout_text.strip())
            except json.JSONDecodeError:
                error = "invalid dry-run json"
        else:
            error = stderr_text.strip() or f"exit {rc}"
        row = {
            "round": round_num, "task": task_name, "arm": arm_name,
            "harness": route.get("harness") if route else ARMS[arm_name]["harness"],
            "prompt_mode": route.get("prompt") if route else ARMS[arm_name]["expected_prompt"],
            "status": "dry_run_ok" if (rc == 0 and route and not error) else "error",
            "passed": None, "changed_files": "", "returncode": rc,
            "tools": None, "requests": None, "metered": None,
            "input": None, "cached": None, "uncached_input": None,
            "output": None, "reasoning": None, "seconds": None,
            "wall_seconds": wall, "estimated_usd": None,
            "run_id": None, "reported_model": route.get("model") if route else None,
            "system_sha256": None, "error": error,
        }
        (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
        return row

    route, stats = rb.parse_delegate_stderr(stderr_text)
    if route:
        (trial_dir / "route.json").write_text(json.dumps(route, indent=2) + "\n")
    if stats:
        (trial_dir / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    (trial_dir / "answer.md").write_text(stdout_text)
    grade = grade_worktree(work_dir, task_name)
    (trial_dir / "grade.json").write_text(json.dumps(grade, indent=2) + "\n")

    if error is None and rc != 0:
        err_lines = [ln.strip() for ln in stderr_text.splitlines() if ln.strip() and not ln.strip().startswith("{")]
        error = err_lines[-1] if err_lines else f"exit {rc}"
    if error is None and not stats:
        error = "missing delegate stats json"
    status = "completed" if error is None else ("timeout" if "timeout" in error else "error")
    inp = stats.get("input") if stats else None
    cached = stats.get("cached") if stats else None
    unc = inp - cached if isinstance(inp, int) and isinstance(cached, int) else None
    row = {
        "round": round_num, "task": task_name, "arm": arm_name,
        "harness": route.get("harness") if route else ARMS[arm_name]["harness"],
        "prompt_mode": route.get("prompt") if route else ARMS[arm_name]["expected_prompt"],
        "status": status,
        "passed": bool(grade["passed"]) if status == "completed" else False,
        "changed_files": ";".join(grade["changed_files"]),
        "returncode": rc,
        "tools": stats.get("tools") if stats else None,
        "requests": stats.get("requests") if stats else None,
        "metered": stats.get("metered") if stats else None,
        "input": inp, "cached": cached, "uncached_input": unc,
        "output": stats.get("output") if stats else None,
        "reasoning": stats.get("reasoning") if stats else None,
        "seconds": stats.get("seconds") if stats else None,
        "wall_seconds": wall,
        "estimated_usd": stats.get("estimated_usd") if stats else None,
        "run_id": stats.get("run_id") if stats else None,
        "reported_model": stats.get("reported_model") if stats else None,
        "system_sha256": stats.get("system_sha256") if stats else None,
        "error": error,
    }
    (trial_dir / "result.json").write_text(json.dumps(row, indent=2) + "\n")
    return row


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in CSV_FIELDS})


def format_summary(rows: list[dict[str, object]], arms: list[str]) -> str:
    lines = ["\n=== Multi-File Bug-Fix Benchmark Summary ==="]
    hdr = f"{'Arm':23s} {'Pass':>7s} {'Tools(sum/med)':>14s} {'Reqs':>6s} {'Input(sum)':>11s} {'Uncached':>10s} {'Output(sum)':>11s} {'Sec(med)':>9s} {'USD(sum)':>9s}"
    lines.append(hdr)
    lines.append("-" * len(hdr))
    for a in arms:
        sub = [r for r in rows if r["arm"] == a]
        passed = sum(1 for r in sub if r["passed"] is True)
        tools = [r["tools"] for r in sub if isinstance(r["tools"], int)]
        reqs = [r["requests"] for r in sub if isinstance(r["requests"], int)]
        inps = [r["input"] for r in sub if isinstance(r["input"], int)]
        uncs = [r["uncached_input"] for r in sub if isinstance(r["uncached_input"], int)]
        outs = [r["output"] for r in sub if isinstance(r["output"], int)]
        secs = [r["seconds"] for r in sub if isinstance(r["seconds"], (int, float))]
        usds = [r["estimated_usd"] for r in sub if isinstance(r["estimated_usd"], (int, float))]
        t_str = f"{sum(tools)}/{statistics.median(tools):.1f}" if tools else "-"
        lines.append(
            f"{a:23s} {passed:2d}/{len(sub):<4d} {t_str:>14s} {sum(reqs):6d} {sum(inps):11,d} {sum(uncs):10,d} "
            f"{sum(outs):11,d} {(statistics.median(secs) if secs else 0):9.1f} ${sum(usds):8.4f}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, default=rb.DEFAULT_SOURCE)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--resume", type=Path)
    ap.add_argument("--tasks", nargs="+", choices=list(TASKS), default=list(TASKS))
    ap.add_argument("--arms", nargs="+", choices=list(ARMS), default=list(ARMS))
    ap.add_argument("--repeat", type=int, default=2)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--timeout", type=int, default=420)
    ap.add_argument("--effort", default="high")
    ap.add_argument("--model", default="fireworks/deepseek-1214")
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args(argv)

    if args.jobs < 1 or args.jobs > 12:
        ap.error("--jobs must be between 1 and 12")
    if args.resume:
        run_dir = args.resume.resolve()
        base_snap = run_dir / "snapshot"
        manifest = json.loads((run_dir / "snapshot_manifest.json").read_text())
    else:
        run_dir = args.out.resolve() if args.out else Path(tempfile.mkdtemp(dir="/private/tmp", prefix="dsdig-multifile-"))
        run_dir.mkdir(parents=True, exist_ok=True)
        base_snap = run_dir / "snapshot"
        manifest = rb.build_snapshot(args.source, base_snap)
        (run_dir / "snapshot_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    plan = make_schedule(args.tasks, args.arms, args.repeat, args.seed)
    print(f"RUN_DIR={run_dir}", flush=True)
    print(f"Snapshot: {manifest['file_count']} files, sha256={manifest['snapshot_sha256'][:12]}", flush=True)
    print(f"Schedule: {len(plan)} trials ({len(args.tasks)} tasks x {len(args.arms)} arms x {args.repeat} rounds), jobs={args.jobs}, mode={'live' if args.live else 'dry-run'}", flush=True)

    trials_dir = run_dir / "trials"
    trials_dir.mkdir(exist_ok=True)
    results: list[dict[str, object]] = []
    pending: list[tuple[int, str, str, Path]] = []
    for r, t, a in plan:
        tdir = trials_dir / f"r{r}-{t}-{a}"
        rf = tdir / "result.json"
        if args.resume and rf.is_file():
            prev = json.loads(rf.read_text())
            if prev.get("status") in ("completed", "dry_run_ok"):
                results.append(prev)
                continue
        pending.append((r, t, a, tdir))

    lock = threading.Lock()
    done = len(results)
    total = len(plan)

    def worker(item):
        r, t, a, tdir = item
        return run_trial(base_snap, tdir, r, t, a, timeout=args.timeout, dry_run=not args.live, effort=args.effort, model=args.model)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = {pool.submit(worker, item): item for item in pending}
        for fut in as_completed(futs):
            row = fut.result()
            with lock:
                results.append(row)
                done += 1
                results.sort(key=lambda x: (x["round"], args.tasks.index(str(x["task"])), args.arms.index(str(x["arm"]))))
                write_csv(run_dir / "results.csv", results)
                (run_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n")
            print(
                f"[{done:2d}/{total}] r{row['round']} {row['task']:30s} {row['arm']:22s} "
                f"status={row['status']:10s} pass={str(row['passed']):5s} "
                f"tools={str(row['tools']):>3s} req={str(row['requests']):>2s} "
                f"in={str(row['input']):>8s} out={str(row['output']):>6s} "
                f"sec={str(row['seconds'] or row['wall_seconds']):>6s} "
                f"usd={row['estimated_usd'] if row['estimated_usd'] is not None else '-'}",
                flush=True,
            )
    if args.live:
        print(format_summary(results, args.arms), flush=True)
    return 1 if any(r["status"] not in ("completed", "dry_run_ok") for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
