"""Offline regression tests for the verification-depth experiment."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import verify2_grade as g
import verify2_recheck as recheck
import verify2_report as report
import verify2_stages as stages

EXPECTED = dict(passed=["test_a"], failed=[], skipped=[])


class Verify(unittest.TestCase):
    def test_sympy_terminal_row(self):
        for line, value in [
            ("test_a F     [FAIL]", "fail"),
            ("test_a ok  [OK]", "pass"),
            ("test_a E [FAIL]", "error"),
        ]:
            body = stages.normalize("file[1]\n" + line + "\n")
            self.assertEqual(
                g.cases.ac.hs.historical_results.parse(g.cases.SY, body),
                {"test_a": value},
            )
        self.assertEqual(
            stages.normalize("test_a ok [different]"), "test_a ok [different]"
        )

    def test_unavailable_is_recorded_once(self):
        with tempfile.TemporaryDirectory() as d:
            fn = Path(d) / "public.json"
            with patch.object(
                g.cases, "measure", side_effect=OSError("interrupted")
            ) as measure:
                for _ in range(2):
                    self.assertEqual(
                        g.check(fn, {}, b"patch", "test_a", EXPECTED, {}, True)[
                            "state"
                        ],
                        "unavailable",
                    )
                self.assertEqual(measure.call_count, 1)
            r = g.read(fn)
            r["state"] = "pass"
            fn.write_text(json.dumps(r))
            with self.assertRaises(ValueError):
                g.check(fn, {}, b"patch", "test_a", EXPECTED, {}, False)

    def test_missing_and_failed(self):
        for outcome, rc, state in [
            (EXPECTED, 0, "pass"),
            (dict(EXPECTED, passed=["test_b"]), 0, "unverified"),
            (dict(EXPECTED, passed=[], failed=["test_a"]), 1, "fail"),
            (None, 1, "unverified"),
            (None, 137, "unavailable"),
        ]:
            self.assertEqual(
                g.inspect_grade(dict(rc=rc, outcome=outcome, seconds=1), EXPECTED),
                state,
            )
        self.assertEqual(g.cases.distinct(["t[a]", "t[b]", "z"]), ["t[a]", "z"])

    def test_feedback_and_sharing(self):
        checks = ["first", "second"]
        fail, ok = dict(state="fail"), dict(state="pass")
        self.assertEqual(g.feedback(checks, [fail, ok]), g.feedback(checks[:1], [fail]))
        self.assertNotEqual(
            g.feedback(checks, [fail, fail]), g.feedback(checks[:1], [fail])
        )
        self.assertFalse(g.feedback(checks, [ok, dict(state="unavailable")]))

    def test_unknown_does_not_count_as_false_accept(self):
        rows = [
            dict(
                task="a",
                policy=p,
                verified=False,
                observed=False,
                accepted=True,
                usd=0.1,
                seconds=1,
                tools=1,
            )
            for p in ["a", "b"]
        ]
        arm = report.stats.summarize(rows, "a", "b", draws=10)["arms"]["a"]
        self.assertEqual((arm["false_accepts"], arm["unresolved_accepts"]), (0, 1))
        self.assertIsNone(arm["false_accept_fraction_among_accepted"])
        rows[0]["verified"] = True
        with self.assertRaises(ValueError):
            report.stats.summarize(rows, "a", "b")

    def test_sparse_quality_bound(self):
        self.assertEqual(report.lower(0, 100), 0)
        self.assertAlmostEqual(report.lower(100, 100), 0.025**0.01)
        self.assertLess(report.lower(100, 100) - 1, -0.03)

    def test_fixed_patch_recheck(self):
        trial = dict(
            task="a", run_id="u", patch="x", p2="", full="fail", final_for="low1 route"
        )
        probe = dict(task="a", run_id="u", patch="x", state="fail")
        self.assertEqual(recheck.tally([trial], [probe]), {("low1", "fail", "fail"): 1})
        for bad in ([], [probe, probe], [dict(probe, patch="y")]):
            with self.assertRaises(ValueError):
                recheck.tally([trial], bad)

    def test_shared_attempt_cost(self):
        def row(stage, final, gate1="pass", gate2="pass", run=1):
            x = {k: 1 for k in report.COUNT + report.TIMES}
            x.update(
                task="test",
                group="extra",
                repo="repo",
                first="first",
                second="second",
                stage=stage,
                final_for=final,
                effort="low" if stage == "low" else "high",
                run_id=f"{run:024x}",
                estimated_usd=0.000000603,
                p1=gate1,
                p2=gate2,
                full="pass",
            )
            for k in (
                "grade",
                "worker",
                "patch",
                "memory",
                "prompt",
                "schema",
                "submitted",
                "trace",
            ):
                x[k] = "a" * 64
            return x

        rows = [
            row("high", "high high1 high2"),
            row("low", "low", "fail", run=2),
            row("low-rev-abcdef", "low1 low2 route", run=3),
        ]
        by = {x["policy"]: x for x in report.policies(rows)}
        self.assertEqual(
            [by[k]["seconds"] for k in ("low", "low1", "low2", "route")], [3, 5, 7, 5]
        )
        self.assertEqual(
            [by[k]["tools"] for k in ("low", "low1", "low2", "route")], [1, 2, 2, 2]
        )
        for bad in (
            rows[:2],
            rows + rows[:1],
            [*rows[:-1], dict(rows[-1], estimated_usd=1)],
        ):
            with self.assertRaises(ValueError):
                report.policies(bad)
