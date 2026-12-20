"""Exercise both routing extremes against the published 36-issue study."""

import csv
import json
from pathlib import Path
import tempfile
import unittest

import requirement_report as report
from boundary_report import digest


class PairedReport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "decisions.csv"
        with report.pi.TABLE.open(newline="") as fp:
            self.old = list(csv.DictReader(fp))
        self.rows = []
        for r in self.old:
            if r["gate"] != "flag":
                continue
            for arm in ("standard", "evidence"):
                self.rows.append(
                    dict(
                        task=r["task"],
                        arm=arm,
                        run_id="new-" + arm + r["task"],
                        decision="flag" if arm == "standard" else "unknown",
                        system_sha256=r["review_system_sha256"],
                        reported_model="example",
                        seconds=10,
                        web_calls=0,
                        metered=1,
                        requests=1,
                        tools=2,
                        input=10000,
                        output=0,
                        reasoning=0,
                        cached=0,
                        estimated_usd=0.0015,
                    )
                )

    def store(self):
        with self.path.open("w", newline="") as fp:
            w = csv.DictWriter(fp, fieldnames=self.rows[0])
            w.writeheader()
            w.writerows(self.rows)
        meta = dict(
            plan=dict(
                previous=digest(report.pi.TABLE),
                reviewer=dict(model="example"),
                schedule=[[r["task"], r["arm"]] for r in self.rows],
            ),
            csv=digest(self.path),
            baseline=digest(report.repairs.DATA),
        )
        self.path.with_suffix(".json").write_text(json.dumps(meta))

    def test_extremes(self):
        self.store()
        result = report.analyze(self.path)
        costs = result["costs"]
        self.assertEqual(costs["all"]["passed"], 27)
        self.assertEqual(costs["initial"]["passed"], 28)
        self.assertEqual(costs["standard"]["passed"], 27)
        self.assertEqual(costs["evidence"]["passed"], 28)
        self.assertEqual(result["policies"]["evidence"]["unknowns"], 13)
        self.assertAlmostEqual(costs["all"]["usd"], 1.428174828)
        self.assertAlmostEqual(costs["standard"]["usd"], 1.428174828 + 13 * 0.0015)
        self.assertAlmostEqual(
            costs["evidence"]["usd"],
            1.428174828
            + 13 * 0.0015
            - sum(float(r["pi_estimated_usd"]) for r in self.old),
        )
        self.assertAlmostEqual(costs["all"]["median_s"], 242.5035)

    def test_bad_rows(self):
        tasks = [r["task"] for r in self.old if r["gate"] == "flag"]
        for change in (
            dict(arm="evidence"),
            dict(run_id=self.old[0]["review_run_id"]),
            dict(run_id=self.rows[1]["run_id"]),
            dict(estimated_usd=1),
            dict(metered=0),
            dict(system_sha256="drift"),
        ):
            with self.subTest(change=change):
                first = self.rows[0].copy()
                self.rows[0].update(change)
                self.store()
                with self.assertRaises(ValueError):
                    report.reviews(self.path, tasks, self.old)
                self.rows[0] = first
        self.rows.pop()
        self.store()
        with self.assertRaisesRegex(ValueError, "unpaired"):
            report.reviews(self.path, tasks, self.old)
        self.path.write_bytes(self.path.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "changed input"):
            report.reviews(self.path, tasks, self.old)

    def test_repeat_identity(self):
        task = self.rows[0]["task"]
        issues = [dict(task=task, initial=True, revised=False)]
        pairs = [[task, a] for a in report.POLICIES]
        plan = dict(schedule=pairs, reviewer=dict(model="example"))
        primary = {
            (r["task"], r["arm"]): r | {"prompt.txt": r["arm"]} for r in self.rows
        }
        events = [
            [n, t, a] for n, order in ((2, pairs[::-1]), (3, pairs)) for t, a in order
        ]
        records = [
            dict(
                files={"prompt.txt": a},
                decision="clear",
                stats=primary[t, a] | dict(run_id=f"repeat-{n}-{a}"),
            )
            for n, t, a in events
        ]

        def score():
            self.path.write_text(
                json.dumps(
                    dict(plan=dict(parent=plan, schedule=events), records=records)
                )
            )
            return report.stability(self.path, plan, primary, issues, self.old)

        self.assertEqual(
            score()["decisions"][task]["standard"], ["flag", "clear", "clear"]
        )
        self.assertAlmostEqual(score()["repeat_usd"], 0.006)
        records[-1]["files"]["prompt.txt"] = "changed"
        with self.assertRaisesRegex(ValueError, "invalid repeat"):
            score()
        records[-1]["files"]["prompt.txt"] = events[-1][2]
        records[-1]["stats"]["run_id"] = records[0]["stats"]["run_id"]
        with self.assertRaisesRegex(ValueError, "invalid repeat"):
            score()
        records.pop()
        with self.assertRaises(ValueError):
            score()
