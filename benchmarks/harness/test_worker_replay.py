"""Offline negative controls for isolated worker replays."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import worker_replay as runner
import worker_replay_audit as audit
import worker_replay_report as report
from worker_replay import cases, h, previous, telemetry


class Replay(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(set(runner.TASKS)), 30)
        for group in runner.BATCHES:
            jobs = runner.schedule(group)
            self.assertEqual(jobs, runner.schedule(group))
            self.assertCountEqual(jobs, ((k, a) for k in group for a in runner.ARMS))
            for i in range(0, len(jobs) - 15, 16):
                for offset in range(4):
                    self.assertCountEqual(
                        [arm for k, arm in jobs[i + offset : i + 16 : 4]], runner.ARMS
                    )

    def test_meter(self):
        route = runner.route("fh-medium")
        stats = dict(
            input=100,
            cached=80,
            output=50,
            reasoning=45,
            tools=1,
            requests=2,
            metered=2,
            web_calls=0,
            seconds=4.5,
            system_sha256=previous.SYSTEM[previous.FH],
            reported_model=route["model"],
            run_id="abc",
        )
        stats["estimated_usd"] = telemetry.estimate(route, stats)
        record = dict(
            **route,
            **stats,
            benchmark=True,
            memory_mode="none",
            memory_bytes=0,
            parent="codex",
            status="completed",
            retry_of="first",
        )
        audit.verify(stats, record, "fh-medium", "first")
        for change in (
            dict(benchmark=False),
            dict(status="error"),
            dict(effort="high"),
            dict(retry_of=None),
            dict(memory_bytes=4),
            dict(input=101),
            dict(input=10000000),
            dict(metered=1),
            dict(web_calls=1),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.verify(stats, {**record, **change}, "fh-medium", "first")
        for change in (
            dict(estimated_usd=0),
            dict(reasoning=51),
            dict(metered=1),
            dict(cached=101),
            dict(seconds=float("nan")),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.verify(
                    {**stats, **change}, {**record, **change}, "fh-medium", "first"
                )

    def test_unittest_subtests(self):
        with (
            patch.object(
                h, "snapshot", return_value={"test_public.py": b"", "src/a.py": b""}
            ),
            patch.object(h, "tests", return_value=({}, [])),
            patch.object(
                h,
                "execute",
                return_value=[
                    ["test", "call", "failed", ""],
                    ["test", "call", "passed", ""],
                ],
            ),
        ):
            result = cases.dsdig("white").evaluate({})
            self.assertEqual(result, {"test": False})

    def test_scope_and_missing_tests(self):
        f = cases.Fixture(
            "example",
            "docs",
            "localized",
            "id",
            "origin",
            "brief",
            {"file": b"bad"},
            {"file": b"good"},
            "file".__eq__,
            lambda tree: {"test": tree["file"] == b"good"},
            "test-id",
        )
        meta = dict(
            starter=h.fingerprint(f.starter),
            brief=f.brief,
            tests=f.tests,
            good={"test": True},
            bad={"test": False},
        )
        runner.validate(f, meta)
        for change in (
            dict(good={}),
            dict(bad={"test": True}),
            dict(tests="drift"),
            dict(brief="other"),
        ):
            with self.assertRaises(ValueError):
                runner.validate(f, {**meta, **change})
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            h.write(root, f.starter)

            def passed():
                return runner.grade(f, root, meta)["passed"]

            self.assertFalse(passed())
            h.write(root, f.reference)
            self.assertTrue(passed())
            with patch.object(f, "evaluate", return_value={}):
                self.assertFalse(passed())
            with patch.object(f, "evaluate", side_effect=RuntimeError()):
                self.assertFalse(passed())
            (root / "extra").write_text("extra")
            self.assertFalse(passed())
            (root / "extra").unlink()
            (root / "extra").symlink_to(root / "file")
            self.assertFalse(passed())

    def test_denominator(self):
        def row(cost, passed):
            return dict.fromkeys(report.METRICS, cost) | {"passed": passed}

        groups = {
            ("a", "x"): [row(1, False), row(3, True)],
            ("b", "x"): [row(2, False), row(5, False)],
            ("a", "fh-high"): [row(3, True)],
            ("b", "fh-high"): [row(5, True)],
        }
        both = report.totals(groups, ["a", "b"], "x")
        self.assertEqual(
            (both["retries"], both["passed"], both["per_pass"]), (2, 1, 11)
        )
        first = report.totals(groups, ["a", "b"], "x", True)
        self.assertEqual((first["estimated_usd"], first["per_pass"]), (3, None))
        result = report.paired(groups, ["a", "b"], "x", reps=100)
        self.assertEqual(
            (result["wins"], result["losses"], result["exact_p"]), (0, 1, 1)
        )
        self.assertGreater(result["undefined"], 0)


class Report(unittest.TestCase):
    def test_manifest_and_pass_counts(self):
        import csv
        import json

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "report.csv"
            tasks = {k: dict(family="sample", kind="localized") for k in runner.TASKS}
            rows = [
                dict(
                    task=k,
                    arm=arm,
                    **tasks[k],
                    attempt=1,
                    passed=1,
                    run=f"{k}-{arm}",
                    **dict.fromkeys(report.METRICS, 1),
                )
                for k in tasks
                for arm in runner.ARMS
            ]

            def read():
                with path.open("w") as out:
                    writer = csv.DictWriter(out, fieldnames=rows[0])
                    writer.writeheader()
                    writer.writerows(rows)
                path.with_suffix(".json").write_text(
                    json.dumps(dict(csv=h.digest(path.read_bytes()), tasks=tasks))
                )
                return report.read(path)

            groups, _ = read()
            self.assertEqual(len(groups), 120)
            for change in (
                dict(task="invented"),
                dict(passed=2),
                dict(passed=-20),
                dict(arm="other"),
                dict(kind="multi"),
                dict(seconds="NaN"),
                dict(attempt=2),
                dict(passed=0),
            ):
                with (
                    self.subTest(change=change),
                    patch.dict(rows[0], change),
                    self.assertRaises(ValueError),
                ):
                    read()
            rows[0]["passed"] = 0
            rows.append(dict(rows[0], attempt=2, passed=1, run="retry"))
            read()
            rows[-1]["passed"] = 5
            with self.assertRaises(ValueError):
                read()
