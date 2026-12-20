"""Offline checks for trial order, public decisions and paired policy accounting."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import historical_suite as hs
import repair_effort as launch
import repair_effort_report as report
import repair_public as public


class PublicRoute(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.task = "sympy__sympy-12489"
        self.inst = dict(
            instance_id=self.task,
            problem_statement="visible symptom",
            repo="sympy/sympy",
            image="a" * 64,
            base_commit="c" * 40,
            patch="SECRET FIX",
            test_patch="SECRET TEST",
        )
        self.low = self.root / self.task / "low"
        self.low.mkdir(parents=True)
        self.cal = dict(
            base={"passed": False},
            gold={"passed": True},
            ok=True,
            runner=hs.digest(Path(public.__file__)),
            probe=hs.digest(public.probe_path(self.task)),
        )
        self.patch()

    def patch(self, body="changes", tests=False, status="completed"):
        p = self.low / "model.patch"
        p.write_text(body)
        launch.write_json(
            self.low / "result.json",
            dict(status=status, tests_modified=tests, patch_sha256=hs.digest(p)),
        )

    def decide(self):
        return public.decide(self.inst, self.root, self.cal)

    def test_schedule(self):
        rows = json.loads(hs.CATALOG.read_text())["tasks"]
        tasks = [x["id"] for x in rows]
        plan = launch.schedule(tasks)
        self.assertEqual(len(plan), 72)
        self.assertEqual(plan, launch.schedule(reversed(tasks)))
        self.assertEqual(len(set(t for t, _ in plan[:36])), 36)
        for i in range(0, 72, 4):
            self.assertCountEqual(
                [e for t, e in plan[i : i + 4]], ["low", "low", "high", "high"]
            )
        for a, b in zip(plan, plan[36:]):
            self.assertEqual(a[0], b[0])
            self.assertNotEqual(a[1], b[1])
        for t in tasks:
            p = public.probe_path(t)
            compile(p.read_text(), str(p), "exec")

    def test_hidden_scores_irrelevant(self):
        for passed in (False, True):
            launch.write_json(self.low / "grade.json", dict(passed=not passed))
            with patch.object(
                public,
                "run",
                return_value=dict(passed=passed, seconds=1.5, tail="visible traceback"),
            ) as run:
                d = self.decide()
            self.assertEqual(d["escalate"], not passed)
            self.assertEqual(d["apply"], True)
            self.assertEqual(d["seconds"], 1.5)
            self.assertEqual(run.call_args.args[1], "changes")
            if passed:
                self.assertEqual(d["feedback"], "")
            else:
                self.assertIn("visible traceback", d["feedback"])
                self.assertIn(public.probe_path(self.task).read_text(), d["feedback"])
                self.assertNotIn("SECRET", d["feedback"])

    def test_unusable_source_requires_fresh_attempt(self):
        for text, tests, status, reason in [
            ("", False, "completed", "empty"),
            ("x", True, "completed", "test edit"),
            ("x", False, "timeout", "timeout"),
        ]:
            self.patch(text, tests, status)
            with patch.object(public, "run", side_effect=AssertionError):
                d = self.decide()
            self.assertEqual(
                (d["escalate"], d["apply"], d["reason"]), (True, False, reason)
            )

    def test_unknowns_never_route(self):
        with patch.object(public, "run", side_effect=RuntimeError("setup failed")):
            with self.assertRaises(RuntimeError):
                self.decide()
        with patch.object(public, "run", side_effect=AssertionError):
            for bad in (
                dict(runner="stale"),
                dict(probe="stale"),
                dict(ok=False),
                dict(base=dict(passed=True)),
                dict(gold=dict(passed=False)),
            ):
                with self.assertRaises(ValueError):
                    public.decide(self.inst, self.root, self.cal | bad)
            self.patch(status="error")
            with self.assertRaises(ValueError):
                self.decide()
            self.patch()
            (self.low / "model.patch").write_text("different")
            with self.assertRaises(ValueError):
                self.decide()

    def test_runner_requires_real_execution(self):
        for rc, output in [
            (0, ""),
            (125, "container missing"),
            (0, public.START + "\n"),
            (1, public.START + "\n" + public.END + "\n"),
        ]:
            with patch.object(
                public.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], rc, output),
            ) as run:
                with self.assertRaises(RuntimeError):
                    public.run(self.inst, "changes", "assert False")
                script = run.call_args.kwargs["input"]
                self.assertIn("unset PYTHONOPTIMIZE", script)
                self.assertIn("sys.exit(not __debug__)", script)
                self.assertNotIn("SECRET", script)

    def test_high_revises_the_same_patch(self):
        with patch.object(
            public,
            "run",
            return_value=dict(passed=False, seconds=2, tail="visible traceback"),
        ):
            decision = self.decide()
        route = dict(
            harness="freehand",
            provider="fireworks",
            effort="high",
            web="offline",
            model=launch.REPORTED,
            prompt=launch.PROMPT,
        )
        rt = launch.rt
        with (
            patch.object(rt, "start_trial_container"),
            patch.object(rt, "stop_trial_container"),
            patch.object(launch.subprocess, "run") as apply,
            patch.object(
                rt,
                "run_container_worker",
                return_value=("answer", route, dict(tools=1), 0, None),
            ) as worker,
            patch.object(
                rt, "extract_container_patch", return_value=("final", ["x.py"], False)
            ),
            patch("builtins.print"),
        ):
            status = launch.submit(
                self.task, "revision", self.inst, self.root, decision
            )
        self.assertEqual(status, "completed")
        self.assertEqual(apply.call_args.kwargs["input"], b"changes")
        self.assertEqual(worker.call_args.kwargs["effort"], "high")
        self.assertIn("visible traceback", worker.call_args.kwargs["brief"])
        self.assertNotIn("SECRET", worker.call_args.kwargs["brief"])
        self.assertEqual(
            (self.low.parent / "revision/model.patch").read_text(), "final"
        )


class Accounting(unittest.TestCase):
    def row(self, stage, passed, check=""):
        return dict(
            task="T",
            stage=stage,
            passed=passed,
            check=check,
            check_s=2,
            **dict.fromkeys(report.ADDITIVE, 10),
        )

    def test_revision_counts_both_launches_including_regression(self):
        records = [
            self.row("low", True, "issue"),
            self.row("high", True),
            self.row("revision", False),
        ]
        arms = report.policies(records)
        self.assertTrue(arms["low"][0]["passed"])
        self.assertTrue(arms["high"][0]["passed"])
        route = arms["adaptive"][0]
        self.assertFalse(route["passed"])
        self.assertEqual(route["estimated_usd"], 20)
        self.assertEqual(route["client_s"], 20)
        self.assertEqual(route["seconds"], 22)
        self.assertEqual(route["tools"], 20)
        self.assertEqual(arms["low"][0]["seconds"], 10)

    def test_passing_probe_stops_even_after_hidden_failure(self):
        rows = [self.row("low", False, "pass"), self.row("high", True)]
        a = report.policies(rows)["adaptive"][0]
        self.assertFalse(a["passed"])
        self.assertEqual((a["seconds"], a["estimated_usd"]), (12, 10))
        for bad in (
            rows + rows,
            rows + [self.row("revision", True)],
            [self.row("low", False, "issue"), rows[1]],
        ):
            with self.assertRaises(ValueError):
                report.policies(bad)

    def test_require_complete_metering(self):
        s = dict(
            tools=1,
            requests=3,
            metered=3,
            input=1500,
            cached=500,
            output=100,
            reasoning=45,
            web_calls=0,
            seconds=10,
            estimated_usd=0.0002115,
        )
        report.validate_usage(s)
        for bad in (
            dict(metered=1),
            dict(cached=1501),
            dict(reasoning=101),
            dict(estimated_usd=1),
            dict(web_calls=1),
            dict(seconds=0),
        ):
            with self.assertRaises(ValueError):
                report.validate_usage(s | bad)

    def test_incomplete_timeout_still_counts_as_a_failure(self):
        rows = [
            self.row("low", False, "timeout"),
            self.row("high", True),
            self.row("revision", True),
        ]
        rows[0].update(
            estimated_usd=None, input=None, cached=None, output=None, reasoning=None
        )
        result = report.summarize(rows)
        self.assertEqual(result["low"]["passed"], 0)
        self.assertEqual(result["adaptive"]["passed"], 1)
        self.assertIsNone(result["adaptive"]["usd_per_pass"])
        self.assertEqual(result["adaptive_vs_low"]["wins"], 1)

    def test_unstable_public_decision_stops_before_revision(self):
        with patch.object(
            public, "decide", side_effect=[dict(escalate=True), dict(escalate=False)]
        ):
            with self.assertRaises(RuntimeError):
                public.verified_route(dict(instance_id="sample"), None, None)

    def test_checkout_error_and_rejected_patch_are_distinct(self):
        inst = dict(instance_id="T", base_commit="f" * 40, image="test")
        with patch.object(
            public.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 70, public.REJECTED + "\n"),
        ):
            self.assertTrue(public.run(inst, "bad patch", "pass")["rejected"])
        with patch.object(
            public.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 70, "error"),
        ):
            with self.assertRaises(RuntimeError):
                public.run(inst, "bad patch", "pass")
