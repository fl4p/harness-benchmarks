"""Offline regression tests for historical trial selection and grading."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import history_audit as audit
from history_cases import CASES, ISSUES
import history_fixtures as h
import history_report as report
import history_run as runner
from tune_audit import malformed_calls, response_times
from paired_stats import write_csv
from price import price
import json


class HistoricalCases(unittest.TestCase):
    def test_standard_profile_and_order(self):
        baseline = runner.schedule(9101)
        expected = [j for j in baseline if j["model"] == "ultra"]
        standard = runner.schedule(9101, standard=True)
        self.assertEqual(len(standard), 60)
        self.assertEqual(
            standard,
            [dict(j, model="direct", order=i) for i, j in enumerate(expected, 1)],
        )
        self.assertEqual(runner.profile("direct"), runner.profile("ultra"))
        self.assertEqual(runner.profile("direct")["effort"], "max")

    def test_route_ratios_count_failures(self):
        rows = [
            dict(
                task=task,
                model=model,
                grade="pass" if n < solves else "fail",
                wall_s=seconds,
                usd=cost,
            )
            for task in ISSUES
            for model, solves, seconds, cost in [
                ("direct", 2, 4, 1),
                ("ultra", 3, 2, 3),
            ]
            for n in range(3)
        ]
        savings, slowdown = report.route_ratios(rows)
        self.assertEqual(savings["estimate"], 50)
        self.assertEqual(slowdown["estimate"], 3)
        with self.assertRaises(ValueError):
            report.route_ratios(rows[:-1])
        with self.assertRaises(ValueError):
            report.route_ratios([dict(r, grade="timeout") for r in rows])

    def test_retry_timings(self):
        timings = [
            dict(event=kind, t=t)
            for kind, t in [
                ("send", 0),
                ("first", 1),
                ("done", 2),
                ("send", 5),
                ("done", 6),
                ("send", 8),
                ("first", 9),
                ("done", 13),
                ("send", 14),
                ("first", 20),
            ]
        ]
        responses = [dict(ok=ok) for ok in (False, False, True)]
        self.assertEqual(
            response_times(timings, responses),
            dict(
                successful_model_s=5,
                successful_first_s=1,
                failed_model_s=3,
                retry_gap_s=5,
            ),
        )
        for bad in (timings[:6] + timings[7:], timings + [dict(event="first", t=10)]):
            with self.assertRaises(ValueError):
                response_times(bad, responses)

    def test_matched_comparison(self):
        baseline, _ = report.load(report.DATA)
        m = dict(
            baseline,
            models=runner.STANDARD,
            plan=runner.schedule(9101, True),
            settings={"direct": baseline["settings"]["ultra"]},
        )
        rows = []
        for job in m["plan"]:
            r = dict(
                job,
                rc=0,
                grade="pass",
                public="pass",
                hidden="pass",
                inputs=50,
                cached=0,
                output=5,
                start_s=10,
                end_s=20,
                wall_s=10,
                incomplete_usage=False,
                rejected_429=0,
                server_errors=0,
                stream_errors=0,
            )
            rows.append(dict(r, **price(r)))
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d)
            manifest = dest / "history-standard-manifest.json"
            csv_path = dest / "history-standard.csv"
            write_csv(csv_path, rows)
            manifest.write_text(json.dumps(m))
            self.assertEqual(len(report.standard_rows(dest, baseline)), 60)
            for keys in [
                ("settings", "direct", "effort"),
                ("hashes", "meter.py"),
                ("hashes", "history_run.py"),
                ("calibration", 0, "tests"),
                ("runtime", "python"),
                ("models", "direct"),
                ("timeout",),
            ]:
                bad = deepcopy(m)
                leaf = bad
                for key in keys[:-1]:
                    leaf = leaf[key]
                leaf[keys[-1]] = "mismatch"
                manifest.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    report.standard_rows(dest, baseline)
            manifest.write_text(json.dumps(m))
            for changes in (
                dict(rc=124),
                dict(server_errors=1),
                dict(stream_errors=10000),
            ):
                write_csv(csv_path, [dict(rows[0], **changes)] + rows[1:])
                with self.assertRaises(ValueError):
                    report.standard_rows(dest, baseline)

    def test_prelaunch_rejection_requires_matching_error(self):
        broken = '{"command":"unterminated'
        with self.assertRaises(json.JSONDecodeError) as error:
            json.loads(broken)
        history = [
            {
                "role": "assistant",
                "tool_calls": [
                    {"id": "test", "function": {"name": "bash", "arguments": broken}}
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "test",
                "content": f"bash: arguments are not valid JSON ({error.exception})",
            },
        ]
        self.assertEqual(malformed_calls(history), 1)
        history[1]["content"] = "completed"
        with self.assertRaises(ValueError):
            malformed_calls(history)

    def test_schedule(self):
        jobs = runner.schedule(9101)
        self.assertEqual(len(jobs), 240)
        self.assertEqual(jobs, runner.schedule(9101))
        self.assertNotEqual(jobs, runner.schedule(9102))
        expected = Counter((k, t) for k in runner.tune.MODELS for t in ISSUES)
        for rep in range(1, 4):
            self.assertEqual(
                Counter((j["model"], j["task"]) for j in jobs if j["repeat"] == rep),
                expected,
            )
        self.assertEqual(20, len(set(c[1] for c in CASES)))

    def test_interruption(self):
        for gap in (0, 0.0005, 0.8, 1.001, 55, 3000):
            r = dict(start_s=0, end_s=gap + 20, wall_s=20)
            self.assertEqual(audit.clock_gap(r) > 1, gap > 1)
        for value in (float("nan"), float("inf"), 0, -5):
            with self.assertRaises(ValueError):
                audit.clock_gap(dict(start_s=5, end_s=value, wall_s=20))

    def test_original_tests_and_symlink(self):
        original = {"src/a.py": b"pass", "tests/test_a.py": b"pass"}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            h.write(root, original)
            self.assertEqual(audit.collect(root, original), original)
            (root / "tests/test_a.py").write_text("# changed")
            self.assertIsNone(audit.collect(root, original))
            h.write(root, original)
            (root / "src/b.py").symlink_to(root / "tests/test_a.py")
            self.assertIsNone(audit.collect(root, original))

    def test_grade_requires_real_coverage(self):
        calls = [
            ["test.py::test_a", "call", "failed", ""],
            ["test.py::test_a", "call", "passed", ""],
        ]
        self.assertEqual(h.outcomes(calls), {"test.py::test_a": "failed"})

    def test_bad_exports(self):
        jobs = runner.schedule(9101)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "history-manifest.json").write_text(
                json.dumps(dict(plan=jobs, issues=ISSUES))
            )
            rows = []
            for j in jobs:
                r = dict(
                    j,
                    grade="pass",
                    public="pass",
                    hidden="pass",
                    inputs=50,
                    cached=0,
                    output=5,
                    start_s=10,
                    end_s=20,
                    wall_s=10,
                )
                rows.append(dict(r, **price(r)))
            write_csv(out / "history.csv", rows)
            self.assertEqual(len(report.load(out)[1]), 240)
            for bad in (
                rows[:-1],
                rows[1:] + [rows[-1]],
                [dict(rows[0], hidden="fail")] + rows[1:],
                [dict(rows[0], end_s=500)] + rows[1:],
                [dict(rows[0], usd="0")] + rows[1:],
            ):
                write_csv(out / "history.csv", bad)
                with self.assertRaises(ValueError):
                    report.load(out)


if __name__ == "__main__":
    unittest.main()
