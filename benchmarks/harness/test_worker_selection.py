"""Offline regression tests for worker routing and review replay."""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import review_escalation as escalation
import worker_selection as workers


class WorkerTests(unittest.TestCase):
    def test_paired_schedule_and_split(self):
        plan = list(workers.schedule())
        self.assertEqual(len(plan), 60)
        for task in workers.CASES:
            arms = [j["arm"] for j in plan if j["task"] == task]
            self.assertCountEqual(arms[:2], [workers.PI, workers.FH])
            self.assertEqual(arms[:2], arms[2:][::-1])
        rows = []
        for order, job in enumerate(plan, 1):
            wanted = (job["category"] == "standalone") == (job["arm"] == workers.PI)
            rows.append(
                dict(
                    job,
                    order=order,
                    grade="pass" if wanted else "fail",
                    public="pass",
                    hidden="pass" if wanted else "fail",
                    estimated_usd=1 if wanted else 2,
                    wall_s=1,
                    tools=1,
                    requests=1,
                    input=1,
                    cached=0,
                    output=1,
                    reasoning=1,
                )
            )
        output = io.StringIO()
        with redirect_stdout(output):
            workers.report(rows)
        self.assertIn("split 30/30 $30.000000", output.getvalue())
        with self.assertRaises(ValueError):
            workers.report(rows[:-1])

    def test_task_is_unit_of_analysis(self):
        rows = [
            dict(task=task, arm=arm, wall_s=1 if arm == workers.PI else 2)
            for task in ["a", "b"]
            for repeat in range(2)
            for arm in [workers.PI, workers.FH]
        ]
        self.assertEqual(workers.contrast(rows, "wall_s"), (2, 2, 0.5))

    def test_escalation(self):
        for name, count, hits, explicit, any_finding in (
            ("effort", 12, 3, 2, 10),
            ("fresh", 20, 4, 4, 18),
        ):
            index = escalation.load(name)
            for key, extra, score in (
                ("low-uncertain", explicit, hits),
                ("low-any", any_finding, hits + (name == "fresh")),
                ("both", count, hits + (name == "fresh")),
            ):
                row = escalation.replay(index, name, key)
                self.assertIn(f"| {count + extra} | {extra} | {score}/10 |", row)
        with patch("pathlib.Path.read_bytes", return_value=b"truncated"):
            with self.assertRaisesRegex(ValueError, "Changed review data"):
                escalation.load("fresh")


if __name__ == "__main__":
    unittest.main()
