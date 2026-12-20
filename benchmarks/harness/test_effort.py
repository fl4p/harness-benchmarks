"""Offline checks for interleaving, deadline scoring and matched reporting."""

import json
from itertools import product
import unittest

import effort_report as report
import effort_run as exp
from price import price


class EffortTests(unittest.TestCase):
    def test_schedule(self):
        plan = exp.schedule(9104)
        self.assertEqual(len(plan), 360)
        self.assertEqual(plan, exp.schedule(9104))
        self.assertNotEqual(plan, exp.schedule(9105))
        for start in range(0, len(plan), 6):
            block = plan[start : start + 6]
            self.assertEqual(len({(r["task"], r["repeat"]) for r in block}), 1)
            self.assertEqual(
                {(r["model"], r["effort"]) for r in block},
                set(product(exp.ROUTES, exp.EFFORTS)),
            )
        self.assertEqual(
            len({(r["model"], r["effort"], r["task"], r["repeat"]) for r in plan}), 360
        )

    def test_deadlines(self):
        for t in exp.DEADLINES:
            for delta in (-0.001, 0, 0.001, 10000):
                rows = [
                    dict(wall_s=t + delta, grade=g)
                    for g in ("pass", "invalid", "fail", "timeout")
                ]
                self.assertEqual(report.by_deadline(rows, t), int(delta <= 0))

    def test_matrix(self):
        m = json.loads((report.DATA / "history-standard-manifest.json").read_text())
        m.update(
            models=exp.ROUTES,
            settings=exp.settings(),
            plan=exp.schedule(9104),
            seed=9104,
            deadlines=list(exp.DEADLINES),
            timeout=900,
        )
        rows = []
        for j in m["plan"]:
            r = dict(
                j,
                start_s=10,
                end_s=20,
                wall_s=10,
                rc=0,
                grade="pass",
                public="pass",
                hidden="pass",
                inputs=50,
                cached=0,
                output=5,
                reasoning=1,
                requests=1,
                stream_errors=0,
                server_errors=0,
                rejected_429=0,
                incomplete_usage=False,
            )
            rows.append({k: str(v) for k, v in {**r, **price(r)}.items()})
        report.validate(m, rows)
        for alt in (rows[:-1], rows[1:] + [rows[-1]]):
            with self.assertRaises(ValueError):
                report.validate(m, alt)
        for alt in (
            dict(calibration=[]),
            dict(timeout=480),
            dict(settings={}),
            dict(models={}),
        ):
            with self.assertRaises(ValueError):
                report.validate(dict(m, **alt), rows)
        timeout = dict(
            grade="timeout",
            rc="124",
            wall_s="900",
            end_s="910",
            incomplete_usage="True",
            hidden="not_run",
            public="not_run",
        )
        report.validate(m, [dict(rows[0], **timeout)] + rows[1:])
        for alt in (
            dict(usd="0"),
            dict(hidden="fail"),
            dict(effort="medium"),
            dict(grade="unverified"),
            dict(stream_errors="1"),
            dict(grade="timeout"),
            dict(end_s="nan"),
            dict(reasoning="9999999"),
            dict(timeout, wall_s="899", end_s="909"),
            dict(timeout, incomplete_usage="False"),
        ):
            with self.assertRaises(ValueError):
                report.validate(m, [dict(rows[0], **alt)] + rows[1:])

    def test_paired_ratios(self):
        tasks = [
            dict(
                task=k,
                model="direct",
                effort=eff,
                passes=p,
                wall_s=90,
                median_s=30,
                usd=6,
            )
            for k in exp.history.ISSUES
            for eff, p in [("low", 2), ("max", 3)]
        ]
        (row,) = report.contrasts(tasks)
        self.assertEqual(row["time_ratio"], 1.5)
        self.assertEqual(row["cost_ratio"], 1.5)
        self.assertEqual(row["losses"], 20)
        self.assertEqual(row["wins"], 0)
        with self.assertRaises(ValueError):
            report.contrasts([dict(r, passes=0) for r in tasks])


if __name__ == "__main__":
    unittest.main()
