"""Offline synthetic tests for the worker recovery reporter."""

import csv
from pathlib import Path
import tempfile
import unittest

import worker_recovery_report as report


def launch(task, stage, passed, usd=1.0, seconds=2.0, tools=3):
    return dict(
        task=task,
        stage=stage,
        passed="" if passed is None else str(int(passed)),
        usd=str(usd),
        seconds=str(seconds),
        tools=str(tools),
        requests="2",
        uncached="10",
        cached="90",
        output="20",
        reasoning="5",
        ignored="extra",
    )


def synthetic_rows():
    rows = []
    for stage, passed in (("low", 1), ("high", 1)):
        rows.append(launch("A", stage, passed, usd=1.0))
    rows.extend(
        (
            launch("B", "low", 0, usd=1.0),
            launch("B", "high", 0, usd=2.0),
            launch("B", "blind-low", 1, usd=0.5),
            launch("B", "blind-high", 0, usd=1.0),
            launch("B", "repeat", 0, usd=0.6),
            launch("B", "feedback", 1, usd=0.75),
            launch("B", "review", None, usd=0.25),
            launch("B", "revision", 1, usd=0.75),
        )
    )
    rows.extend(
        (
            launch("C", "low", 0, usd=1.0),
            launch("C", "high", 1, usd=2.0),
            launch("C", "blind-low", 0, usd=0.5),
            launch("C", "blind-high", 1, usd=1.0),
        )
    )
    rows.extend(
        (
            launch("D", "low", 1, usd=1.0),
            launch("D", "high", 0, usd=2.0),
            launch("D", "repeat", 0, usd=0.6),
            launch("D", "feedback", 1, usd=0.75),
            launch("D", "review", None, usd=0.25),
            launch("D", "revision", 0, usd=0.75),
        )
    )
    rows.extend(
        (
            launch("E", "low", 0, usd=1.0),
            launch("E", "high", 0, usd=2.0),
            launch("E", "blind-low", 0, usd=0.5),
            launch("E", "blind-high", 0, usd=1.0),
            launch("E", "repeat", 0, usd=0.6),
            launch("E", "feedback", 0, usd=0.75),
            launch("E", "review", None, usd=0.25),
            launch("E", "revision", 0, usd=0.75),
        )
    )
    return rows


class RecoveryReportTests(unittest.TestCase):
    def test_synthetic_policies_and_comparisons(self):
        launches = report.parse_rows(synthetic_rows())
        results = report.evaluate(launches)
        summaries = {row["policy"]: row for row in report.summarize(results)}
        self.assertEqual(summaries["low only"]["tasks"], 5)
        self.assertEqual(summaries["low only"]["passes"], 2)
        self.assertEqual(summaries["low only"]["usd"], 5.0)
        self.assertAlmostEqual(summaries["low only"]["usd_per_pass"], 2.5)
        self.assertEqual(summaries["high only"]["passes"], 2)
        self.assertEqual(summaries["low->blind-low"]["passes"], 3)
        self.assertEqual(summaries["low->blind-low"]["recoveries"], 1)
        self.assertAlmostEqual(summaries["low->blind-low"]["incremental_usd"], 1.5)
        self.assertAlmostEqual(
            summaries["low->blind-low"]["incremental_usd_per_recovery"], 1.5
        )
        self.assertEqual(summaries["low->blind-high"]["passes"], 3)
        self.assertAlmostEqual(
            summaries["low->blind-high"]["incremental_usd_per_recovery"], 3.0
        )
        self.assertEqual(summaries["high->repeat"]["passes"], 2)
        self.assertEqual(summaries["high->repeat"]["recoveries"], 0)
        self.assertIsNone(summaries["high->repeat"]["incremental_usd_per_recovery"])
        self.assertEqual(summaries["high->feedback"]["passes"], 4)
        self.assertEqual(summaries["high->feedback"]["recoveries"], 2)
        self.assertAlmostEqual(
            summaries["high->feedback"]["incremental_usd_per_recovery"], 1.125
        )
        self.assertEqual(summaries["high->review+revision"]["passes"], 3)
        self.assertEqual(summaries["high->review+revision"]["recoveries"], 1)
        self.assertAlmostEqual(
            summaries["high->review+revision"]["incremental_usd"], 3.0
        )
        self.assertAlmostEqual(
            summaries["high->review+revision"]["incremental_usd_per_recovery"], 3.0
        )
        pairs = {row["comparison"]: row for row in report.comparisons(results)}
        one = pairs["high->review+revision vs high->feedback"]
        self.assertEqual((one["tasks"], one["left_only"], one["right_only"]), (5, 0, 1))
        self.assertEqual(one["discordant"], 1)
        self.assertAlmostEqual(one["exact_p"], 1.0)
        text = report.report(launches)
        self.assertIn("| low->blind-low | 5 | 3 |", text)
        self.assertIn("| high->review+revision vs high->feedback |", text)
        self.assertIn("Discordant", text)

    def test_zero_denominators_and_missing_branches(self):
        rows = [
            launch("T", "low", 0, usd=1.0),
            launch("T", "high", 0, usd=2.0),
        ]
        launches = report.parse_rows(rows)
        failures = report.evaluate(
            report.parse_rows([row for row in synthetic_rows() if row["task"] == "E"])
        )
        for row in report.summarize(failures):
            self.assertEqual(row["passes"], 0)
            self.assertIsNone(row["usd_per_pass"])
            self.assertIsNone(row["incremental_usd_per_recovery"])
        with self.assertRaisesRegex(ValueError, "continuation"):
            report.report(launches)

    def test_unexpected_and_missing_launches(self):
        for rows in (
            [],
            [launch("T", "high", 1)],
            synthetic_rows() + [launch("A", "feedback", 1)],
        ):
            with self.assertRaises(ValueError):
                report.report(report.parse_rows(rows))

    def test_empty_task_directory(self):
        launches = report.parse_rows(
            [row for row in synthetic_rows() if row["task"] != "A"]
        )
        with self.assertRaisesRegex(ValueError, "unexpected task"):
            report.complete(launches, expected_tasks=set("ABCDE"))

    def test_bad_usage(self):
        for changes in (
            dict(requests="0"),
            dict(reasoning="21"),
            dict(reasoning="9999999"),
            dict(usd="nan"),
        ):
            with self.assertRaises(ValueError):
                report.parse_row({**launch("A", "low", 1), **changes})

    def test_duplicates_and_bad_blank_passed_rejected(self):
        duplicate = [launch("A", "low", 1), launch("A", "low", 0)]
        with self.assertRaisesRegex(ValueError, "Duplicate branch"):
            report.parse_rows(duplicate)
        with self.assertRaisesRegex(ValueError, "blank passed"):
            report.parse_rows([launch("A", "review", 1)])
        with self.assertRaisesRegex(ValueError, "Bad passed"):
            report.parse_rows([launch("A", "low", None)])
        with self.assertRaisesRegex(ValueError, "Unknown stage"):
            report.parse_rows([launch("A", "bogus", 1)])

    def test_exact_two_sided_p(self):
        self.assertEqual(report.exact_sign_p(0, 0), 1.0)
        self.assertEqual(report.exact_sign_p(1, 0), 1.0)
        self.assertEqual(report.exact_sign_p(2, 0), 0.5)
        self.assertEqual(report.exact_sign_p(3, 0), 0.25)
        self.assertEqual(report.exact_sign_p(1, 1), 1.0)

    def test_csv_load_ignores_extra_columns(self):
        rows = synthetic_rows()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recovery.csv"
            with path.open("w", newline="") as out:
                writer = csv.DictWriter(out, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            launches = report.load(path)
        self.assertEqual(len(launches), len(rows))
        self.assertIn(("B", "review"), launches)

    def test_small_synthetic_report(self):
        rows = []
        for index in range(30):
            task = f"task-{index}"
            low, high = index % 2, index % 3 == 0
            rows.append(launch(task, "low", low))
            rows.append(launch(task, "high", high))
            if not low:
                rows.append(launch(task, "blind-low", index % 4 == 0))
                rows.append(launch(task, "blind-high", index % 4 == 1))
            if not high:
                rows.append(launch(task, "repeat", index % 5 == 0))
                rows.append(launch(task, "feedback", index % 5 == 1))
                rows.append(launch(task, "review", None, usd=0.25))
                rows.append(launch(task, "revision", index % 5 == 1, usd=0.75))
        text = report.report(report.parse_rows(rows))
        self.assertIn("ignored", rows[0])
        self.assertIn("| low only |", text)


if __name__ == "__main__":
    unittest.main()
