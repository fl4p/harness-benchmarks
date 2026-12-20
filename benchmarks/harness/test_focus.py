"""Offline regression tests for the repair brief comparison."""

import csv
from pathlib import Path
import subprocess
import tempfile
import unittest

import focus_grade as grade
import focus_report as report
import focus_run as run
from focus_stats import factor
import focus_trace as trace


class Design(unittest.TestCase):
    def test_schedule(self):
        issues = [str(i) for i in range(52)]
        for panel, (_, arms) in run.PANELS.items():
            schedule = run.schedule(issues, panel)
            self.assertEqual(schedule, run.schedule(reversed(issues), panel))
            self.assertCountEqual(schedule, [[t, a] for t in issues for a in arms])
            for i in range(0, len(schedule), 52):
                sweep = schedule[i : i + 52]
                self.assertCountEqual([t for t, _ in sweep], issues)
                for j in range(0, 52, len(arms)):
                    self.assertCountEqual(
                        [a for _, a in sweep[j : j + len(arms)]], arms
                    )
        for bad in ([], ["1"] * 4, issues[:-1]):
            with self.assertRaises(ValueError):
                run.schedule(bad, "high")

    def test_factor_pairs_both_backgrounds_by_issue(self):
        rows = [
            dict(
                task=t,
                arm=a,
                passed=a == "both",
                seconds=1,
                usd=1,
                tools=2 if a in ("read", "both") else 4,
                output=1,
                reasoning=1,
                uncached=1,
            )
            for t in ("a", "b")
            for a in run.EXTRA
        ]
        f = factor(rows, "read", draws=100)
        self.assertEqual(f["n"], 2)
        self.assertEqual(list(f["delta_pp_ci"]), [50, 50])
        self.assertEqual(f["ratios"]["tools"]["ratio"], 0.5)
        self.assertEqual(factor(rows, "decide", draws=1)["ratios"]["tools"]["ratio"], 1)
        for row in rows:
            if row["task"] == "b" and row["arm"] in ("decide", "both"):
                row["task"] = "other"
        with self.assertRaisesRegex(ValueError, "different issues"):
            factor(rows, "read", draws=1)


class Trace(unittest.TestCase):
    def test_sequence_and_latency(self):
        record = dict(requests=2, seconds=4, input=10, cached=4, output=8, reasoning=6)
        usage = dict(
            input_tokens=5,
            input_tokens_details=dict(cached_tokens=2),
            output_tokens=4,
            output_tokens_details=dict(reasoning_tokens=3),
        )
        events = []
        for n in (1, 2):
            events += [
                dict(kind="request", n=n, ts=2 * n),
                dict(
                    kind="response",
                    n=n,
                    ts=2 * n + 1,
                    latency_s=1,
                    usage=usage,
                    ok=True,
                    status="completed",
                ),
            ]
        self.assertEqual(
            trace.timing(events, record), dict(model_s=2, gap_s=1, first_input=5)
        )
        for change in (
            dict(n=2),
            dict(ts=1),
            dict(latency_s=2.1),
            dict(latency_s=1000),
            dict(latency_s=float("nan")),
            dict(ok=False),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                trace.timing([events[0], events[1] | change, *events[2:]], record)
        for change in (dict(reasoning=5), dict(input=1), dict(seconds=1)):
            with self.assertRaises(ValueError):
                trace.timing(events, record | change)

    def test_prefix_and_zero_credit_are_separate(self):
        def pair(n, keep, hit):
            return [
                dict(
                    kind="request",
                    n=n,
                    frame="f",
                    key="k",
                    keep=keep,
                    items=keep + 1,
                    add=["item"],
                ),
                dict(
                    kind="response",
                    usage=dict(
                        input_tokens=n * 500,
                        input_tokens_details=dict(cached_tokens=hit),
                    ),
                ),
            ]

        seq = pair(1, 0, 0) + pair(2, 1, 0) + pair(3, 2, 900)
        self.assertEqual(
            trace.cache(seq),
            dict(prefix_changes=0, zero_reads="[[2,1000]]", peak_input=1500),
        )
        self.assertEqual(trace.cache(seq + pair(4, 1, 300))["prefix_changes"], 1)
        for bad in (pair(4, 4, 0), pair(4, 3, 2001)):
            with self.assertRaises(ValueError):
                trace.cache(seq + bad)

    def test_result_bytes_and_missing_calls(self):
        events = [dict(type="model_call")]
        for result in ("é", "é", "", "x" * 5000):
            events += [
                dict(type="tool_start", name="bash"),
                dict(type="tool_end", name="bash", result=result),
            ]
        rec = dict(tools=4, requests=1)
        self.assertEqual(
            trace.observations(events, rec),
            dict(
                first_three_bytes=4, tool_bytes=5004, repeated_bytes=2, large_results=1
            ),
        )
        for broken in (events[:-1], events[1:], events[2:]):
            with self.assertRaises(ValueError):
                trace.observations(broken, rec)


class Grading(unittest.TestCase):
    def test_collapsed_directory(self):
        info = dict(files=["pkg/"], tests_modified=False)
        self.assertFalse(grade.check_paths(info, {"pkg/src.py"}))
        self.assertTrue(grade.check_paths(info, {"pkg/src.py", "pkg/tests/case.py"}))
        with self.assertRaises(ValueError):
            grade.check_paths(info, {"pkg-other/src.py"})

    def test_excluded_tests_still_count(self):
        with tempfile.TemporaryDirectory() as path:
            subprocess.run(["git", "init", "-q", path], check=True)
            d = Path(path) / "attempt"
            d.mkdir()
            (d / "model.patch").write_text(
                "--- a/src.py\n+++ b/src.py\n@@ -1 +1 @@\n-x\n+y\n"
            )
            changed = grade.paths(d)
        self.assertEqual(changed, {"src.py"})
        info = dict(files=["src.py", "tests/test_src.py"], tests_modified=True)
        self.assertTrue(grade.check_paths(info, changed))
        for corrupt in (
            dict(tests_modified=False),
            dict(files=[]),
            dict(files=info["files"] + ["missing.py"]),
        ):
            with self.assertRaises(ValueError):
                grade.check_paths(info | corrupt, changed)

    def test_incomplete_or_inconsistent_grades(self):
        inst = dict(fail_to_pass=["x"], pass_to_pass=["y"])
        record = dict(patch="abc")
        raw = dict(
            passed=True,
            apply_ok=True,
            empty_patch=False,
            returncode=0,
            infrastructure_error=False,
            f2p_total=1,
            p2p_total=1,
            f2p_passed=1,
            p2p_passed=1,
        )
        g = dict(raw=raw, passed=True, **record)
        grade.validate(g, record, inst, False)
        grade.validate(g | dict(passed=False), record, inst, True)
        with self.assertRaises(ValueError):
            grade.validate(g, record, inst, True)
        for change in (
            dict(infrastructure_error=True),
            dict(apply_ok=False),
            dict(f2p_passed=0),
            dict(p2p_passed=5000),
            dict(empty_patch=True),
        ):
            with self.assertRaises(ValueError):
                grade.validate(g | dict(raw=raw | change), record, inst, False)


class Exports(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cohort = {
            f"repo{i % 4}__{i}": "original" if i < 36 else "fresh" for i in range(52)
        }

    def panel(self, panel, change=None):
        path = Path(self.temp.name) / (panel + ".csv")
        effort = run.PANELS[panel][0]
        plan = dict(
            panel=panel,
            effort=effort,
            cohorts=self.cohort,
            schedule=run.schedule(self.cohort, panel),
            model=run.run.repair.REPORTED,
            prompt=run.run.repair.PROMPT,
            extra=run.EXTRA,
        )
        rows = [
            dict(
                task=t,
                arm=a,
                effort=effort,
                cohort=self.cohort[t],
                run_id=panel + str(i),
                prompt=t + a,
                system_sha256="system",
                prefix="prefix",
                grade="grade",
                patch="patch",
                tools=1,
                requests=2,
                metered=2,
                web_calls=0,
                input=100,
                cached=0,
                output=100,
                reasoning=50,
                seconds=1,
                model_s=0.8,
                gap_s=0.1,
                estimated_usd=0.000075,
                files=1,
                passed=True,
                test_edits=False,
                first_input=10,
                prefix_changes=0,
                peak_input=90,
                zero_reads="[[2,90]]",
                first_three_bytes=1,
                tool_bytes=1,
                large_results=0,
                repeated_bytes=0,
            )
            for i, (t, a) in enumerate(plan["schedule"])
        ]
        if change:
            change(rows)
        with path.open("w", newline="") as fp:
            w = csv.DictWriter(fp, fieldnames=rows[0])
            w.writeheader()
            w.writerows(rows)
        run.write_json(
            path.with_suffix(".json"),
            dict(plan=plan, csv=report.digest(path), grader="g", trace="t"),
        )
        return path

    def test_matched_panels(self):
        paths = [self.panel(p) for p in run.PANELS]
        result = report.report(paths, draws=1)
        self.assertEqual(set(result), {"high", "low"})
        for d in result.values():
            self.assertEqual(d["totals"]["stock"]["passed"], 52)
            self.assertEqual(d["vs_stock"]["both"]["wins"], 0)
            self.assertEqual(d["vs_stock"]["both"]["faster"], 0)
            self.assertEqual(len(d["vs_stock"]["both"]["pairs"]), 52)
            pair = next(iter(d["vs_stock"]["both"]["pairs"].values()))
            self.assertEqual(
                pair, dict(cost_ratio=1, time_ratio=1, stock_pass=True, both_pass=True)
            )
            self.assertEqual(d["vs_stock"]["both"]["median_paired_ratio"]["usd"], 1)
            stock = d["totals"]["stock"]
            self.assertEqual(stock["zero_input"], 52 * 90)
            self.assertAlmostEqual(sum(stock["spend"].values()), stock["usd"])
        low = self.panel("low", lambda rows: rows[0].update(prompt="changed"))
        with self.assertRaisesRegex(ValueError, "different issue prompts"):
            report.report([paths[0], low], draws=1)

    def test_rejects_bad_rows_even_with_updated_digest(self):
        for change in [
            lambda rows: rows.pop(),
            lambda rows: rows.append(rows[0]),
            lambda rows: rows[1].update(run_id=rows[0]["run_id"]),
        ]:
            with self.assertRaises(ValueError):
                report.load(self.panel("low", change))
        for invalid in (
            dict(seconds="nan"),
            dict(estimated_usd=0.000076),
            dict(metered=1),
            dict(zero_reads="[[2,90],[2,90]]"),
            dict(zero_reads="[[1,10]]"),
            dict(web_calls=1),
            dict(test_edits=True),
            dict(passed=""),
            dict(prefix="other"),
            dict(cached=101),
        ):
            path = self.panel("low", lambda rows: rows[0].update(invalid))
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                report.load(path)
        path = self.panel("low")
        path.write_text(path.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "changed table"):
            report.load(path)

    def test_rejects_missing_treatment(self):
        path = self.panel("low", lambda rows: rows[1].update(prompt=rows[0]["prompt"]))
        with self.assertRaisesRegex(ValueError, "inconsistent prompt"):
            report.load(path)
        path = self.panel("high")
        meta = report.read(path.with_suffix(".json"))
        meta["plan"]["extra"]["both"] = ""
        run.write_json(path.with_suffix(".json"), meta)
        with self.assertRaisesRegex(ValueError, "unexpected worker"):
            report.load(path)
