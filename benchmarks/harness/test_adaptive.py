"""Negative controls for adaptive repair selection and routing."""

import json
import unittest

import adaptive_controls as controls
import adaptive_run as trial
import adaptive_worker as worker

B = dict(passed=["x"], failed=["z", "a"], skipped=[])
G = dict(passed=["a", "x", "z"], failed=[], skipped=[])
P = dict(passed=[], failed=["z"], skipped=[])
R = dict(passed=["z"], failed=[], skipped=[])


class Adaptive(unittest.TestCase):
    def test_schedule(self):
        names = list(map(str, range(100)))
        schedule = trial.design(names)
        self.assertEqual(len(set(schedule)), 200)
        for n in range(4, 101, 4):
            self.assertEqual(trial.design(names[:n]), schedule[: 2 * n])
        for start in range(0, 200, 8):
            group = schedule[start : start + 8]
            self.assertEqual(
                sorted(e for t, e in group[:4]), ["high"] * 2 + ["low"] * 2
            )
            for a, b in zip(group[:4], group[4:], strict=True):
                self.assertEqual(a[0], b[0])
                self.assertNotEqual(a[1], b[1])

    def test_first_observed_regression(self):
        self.assertEqual(controls.qualify(B, G), "z")
        self.assertTrue(controls.verified_public("z", B, P, R))
        self.assertFalse(controls.verified_public("z", P, P, R))
        self.assertFalse(controls.verified_public("z", B, P, G))
        self.assertFalse(controls.verified_public("z", B, P, None))
        self.assertIsNone(controls.qualify(B, G | dict(passed=["x", "a"])))
        self.assertIsNone(controls.qualify(B, None))
        self.assertIsNone(
            controls.qualify(
                B | dict(failed=["a b", "z"]), G | dict(passed=["x", "a b", "z"])
            )
        )

    def test_existing_suite_must_be_disjoint(self):
        only = B | dict(failed=["z"])
        self.assertEqual(controls.qualify(only, G), "existing")
        self.assertFalse(controls.verified_public("existing", only, R, R))
        clean = R | dict(passed=["x"])
        self.assertTrue(controls.verified_public("existing", only, clean, clean))
        self.assertFalse(
            controls.verified_public(
                "existing", only, clean, clean | dict(skipped=["a"])
            )
        )

    def test_empty_truncated_and_far_counts(self):
        raw = dict(
            started=["z", "a", "x"],
            count=3,
            failed=["a", "z", "z"],
            skipped=[],
            unexpected=[],
            ok=False,
        )

        def output(**args):
            return (
                controls.hs.MARKER + "\n__LAB_RESULT__" + json.dumps(raw | args) + "\n"
            )

        self.assertEqual(controls.decode(1, output()), B)
        for data in (
            "",
            output()[9:],
            output() + output(),
            output(count=2),
            output(count=10**9),
            output(failed=["unknown"]),
            output(skipped=["z"]),
            output(started=["x", "a", "a"]),
            output(unexpected=["a"]),
            output(ok=True),
        ):
            self.assertIsNone(controls.decode(1, data))
        for rc in (0, 124, 137):
            self.assertIsNone(controls.decode(rc, output()))
        with self.assertRaises(ValueError):
            controls.decode(0, controls.hs.MARKER + "\n__LAB_RESULT__{")

    def test_public_failure_only(self):
        i = {"check": "test.case"}
        bad = dict(state="fail", invalid=False, result={"tail": "HIDDEN DETAILS"})
        msg = trial.feedback(i, bad)
        self.assertIn("test.case", msg)
        self.assertNotIn("HIDDEN", msg)
        for st in ("pass", "unverified"):
            self.assertFalse(trial.feedback(i, bad | dict(state=st)))
        self.assertEqual(
            trial.verdict(dict(passed=False, observed=False)), "unverified"
        )
        self.assertEqual(trial.verdict(dict(passed=False, observed=True)), "fail")

    def test_wrong_effort_and_partial_meter(self):
        stats = dict(
            input=100,
            output=5,
            reasoning=1,
            cached=30,
            requests=3,
            metered=3,
            seconds=3,
            reported_model=trial.repair.REPORTED,
            system_sha256=trial.digest(trial.rt.routing.ASSETS / "compact-both.md"),
            web_calls=0,
            estimated_usd=0.1,
        )
        route = dict(
            prompt="compact-both",
            harness="freehand",
            provider="fireworks",
            web="offline",
            model=trial.repair.REPORTED,
            effort="low",
        )
        worker.checked_stats(stats, route, "low")
        for change in (
            dict(metered=2),
            dict(metered=0),
            dict(cached=101),
            dict(cached=10**9),
            dict(estimated_usd=None),
        ):
            with self.assertRaises(ValueError):
                worker.checked_stats(stats | change, route, "low")
        with self.assertRaises(ValueError):
            worker.checked_stats(stats, route, "high")


class Policies(unittest.TestCase):
    def row(self, cost, seconds, passed, check):
        import adaptive_report as report

        return dict.fromkeys(report.FIELDS, 0) | dict(
            estimated_usd=cost,
            seconds=seconds,
            elapsed=seconds + 1,
            check_s=4,
            selection_s=2,
            client_s=seconds + 6,
            total_s=seconds + 7,
            tools=1,
            passed=passed,
            full="pass" if passed else "fail",
            invalid=False,
            public=check,
        )

    def test_revision_charged_once_and_final_result_wins(self):
        import adaptive_report as report

        b = dict(
            low=self.row(0.01, 7, False, "fail"),
            high=self.row(0.02, 15, False, "pass"),
            revision=self.row(0.02, 12, True, "pass"),
        )
        a = report.policy(b, "adaptive")
        self.assertAlmostEqual(a["estimated_usd"], 0.03)
        self.assertEqual(
            (a["total_s"], a["client_s"], a["seconds"], a["check_s"]), (31, 29, 19, 8)
        )
        self.assertEqual(
            (a["rescued"], a["harmed"], a["passed"], a["revised"]), (1, 0, 1, 1)
        )
        self.assertEqual(report.policy(b, "high")["missed"], 1)
        b["low"]["passed"] = True
        b["revision"]["passed"] = False
        b["revision"]["full"] = "fail"
        bad = report.policy(b, "adaptive")
        self.assertEqual((bad["passed"], bad["harmed"], bad["missed"]), (0, 1, 1))
        self.assertIsNone(report.total([bad])["estimated_usd_per_pass"])

    def test_paired_contrast_and_zero_denominator(self):
        import adaptive_report as report

        low = [self.row(1, 1, True, "pass")] * 3
        high = [self.row(2, 2, True, "pass")] * 3
        x = report.contrast(low, high, 50)
        self.assertEqual(x["estimated_usd"]["ci"], [-50, -50])
        x = report.contrast(low, [self.row(1, 1, False, "fail")] * 3, 50)
        self.assertEqual(x["estimated_usd"], dict(value=None, ci=None, undefined=50))
        self.assertEqual(x["pass_pp"]["value"], 100)

    def test_false_pass_rejected(self):
        from adaptive_export import result_ok

        for counts in (
            B,
            None,
            dict(passed=["x", "a"], skipped=["z"], failed=[]),
            dict(passed=["x", "a", "z"] * 10000, failed=[], skipped=[]),
        ):
            with self.assertRaises(ValueError):
                result_ok(
                    dict(outcome=counts, passed=True, observed=True, rc=0, seconds=1), G
                )
        for rc in (124, 137):
            with self.assertRaises(ValueError):
                result_ok(
                    dict(outcome=G, passed=True, observed=True, rc=rc, seconds=2), G
                )

    def test_feature_replay_without_bootstrap(self):
        import adaptive_report as report

        blocks = report.load(report.DATA / "adaptive-features.csv")
        stats = report.report(blocks, 0)
        self.assertEqual(len(blocks), 6)
        self.assertEqual(set(stats["strata"]), {"ts", "go"})
        overall = stats["overall"]
        self.assertIsNone(overall["contrasts"]["low_vs_high"]["estimated_usd"]["ci"])
        self.assertEqual(overall["policies"]["adaptive"], overall["policies"]["low"])
        for arm in ("low", "high"):
            self.assertEqual(overall["policies"][arm]["passed"], 6)

    def test_invalid_is_not_a_test_failure(self):
        import adaptive_report as report

        low = self.row(0.01, 7, False, "invalid") | dict(full="invalid", invalid=True)
        b = dict(low=low, revision=self.row(0.02, 12, True, "pass"))
        self.assertEqual(report.policy(b, "low")["failed_check"], 0)
        x = report.policy(b, "adaptive")
        self.assertEqual(
            (x["invalid_retries"], x["invalid_rescued"], x["check_rescued"]), (1, 1, 0)
        )
        b["low"] = low | dict(full="unverified", public="pass", invalid=False)
        self.assertEqual(report.policy(b, "low")["missed"], 0)
        self.assertEqual(report.policy(b, "low")["full_unverified"], 1)

    def test_failed_identity_with_zero_exit(self):
        from adaptive_export import result_ok

        with self.assertRaises(ValueError):
            result_ok(dict(outcome=B, passed=False, observed=True, rc=0, seconds=1), G)


class Scheduler(unittest.TestCase):
    def test_slow_first_job_does_not_block_third(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from adaptive_stream import dispatch

        third = Event()

        def execute(n):
            if n == 0:
                self.assertTrue(third.wait(3))
            if n == 2:
                third.set()
            return True

        pending = set()
        with ThreadPoolExecutor(2) as pool:
            dispatch(pool, 2, execute, pending, [0, 1])
            dispatch(pool, 2, execute, pending, [2])
            self.assertLessEqual(len(pending), 2)
            self.assertTrue(all(f.result() for f in pending))
        self.assertTrue(third.is_set())


class CompletedPanels(unittest.TestCase):
    def test_control_prefix_matches_repair_pairs(self):
        import adaptive_report as report
        import adaptive_screen as screen

        plan = report.read(report.DATA / "adaptive-repairs.json")["plan"]
        stats = screen.summary(report.DATA / "adaptive-screen.csv", plan)
        blocks = report.load(report.DATA / "adaptive-repairs.csv")
        self.assertEqual(stats["screened"], 143)
        self.assertEqual(stats["gates"], {"existing": 69, "targeted": 31})
        self.assertEqual(stats["held_out"], 122)
        result = report.describe(blocks, 0)
        self.assertEqual(result["first_low"], 50)
        self.assertEqual(
            [result["policies"][k]["passed"] for k in report.POLICIES], [90, 83, 86]
        )
        self.assertEqual(result["policies"]["adaptive"]["check_rescued"], 3)
        self.assertEqual(result["policies"]["adaptive"]["missed"], 14)
        self.assertEqual(result["policies"]["adaptive"]["full_unverified"], 0)

    def test_reject_inconsistent_control_record(self):
        import adaptive_report as report
        import adaptive_screen as screen
        import csv
        import tempfile
        from pathlib import Path

        plan = report.read(report.DATA / "adaptive-repairs.json")["plan"]
        with (report.DATA / "adaptive-screen.csv").open() as fp:
            rows = list(csv.DictReader(fp))
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "screen.csv"
            for held in ("0", "1000000000"):
                with f.open("w") as fp:
                    w = csv.DictWriter(fp, fieldnames=rows[0])
                    w.writeheader()
                    w.writerows(
                        [
                            r | dict(held_out=held) if r["gate"] == "targeted" else r
                            for r in rows
                        ]
                    )
                with self.assertRaises(ValueError):
                    screen.summary(f, plan)
