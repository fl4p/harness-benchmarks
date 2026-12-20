"""Offline synthetic tests for the disclosure summary reporter."""

import contextlib
import csv
import io
from pathlib import Path
import tempfile
import unittest

import disclosure_report as report


def write_csv(rows):
    folder = tempfile.TemporaryDirectory()
    path = Path(folder.name) / "disclosure.csv"
    fieldnames = [
        "task",
        "arm",
        "passed",
        "remaining",
        "seconds",
        "tools",
        "output",
        "estimated_usd",
        "extra",
    ]
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({"extra": "ignored", **row})
    return folder, path


def row(task, arm, passed, remaining, seconds=1, tools=2, output=10, usd=1):
    return dict(
        task=task,
        arm=arm,
        passed=str(passed),
        remaining=str(remaining),
        seconds=seconds,
        tools=tools,
        output=output,
        estimated_usd=usd,
    )


class DisclosureReportTests(unittest.TestCase):
    def test_paired_summary_and_sign_test(self):
        folder, path = write_csv(
            [
                row("A", "alpha", 1, 1, seconds=2, tools=3, output=10, usd=1.0),
                row("A", "beta", 1, 1, seconds=4, tools=5, output=20, usd=2.0),
                row("B", "alpha", 1, 1, seconds=2, tools=3, output=10, usd=1.0),
                row("B", "beta", 0, 0, seconds=4, tools=5, output=20, usd=2.0),
                row("C", "alpha", 0, 0, seconds=2, tools=3, output=10, usd=1.0),
                row("C", "beta", 1, 1, seconds=4, tools=5, output=20, usd=2.0),
            ]
        )
        self.addCleanup(folder.cleanup)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = report.summarize(path)
        alpha = result["arms"]["alpha"]
        self.assertEqual(alpha["tasks"], 3)
        self.assertEqual(alpha["full_pass"], 2)
        self.assertEqual(alpha["remaining_pass"], 2)
        self.assertAlmostEqual(alpha["usd"], 3.0)
        self.assertAlmostEqual(alpha["usd_per_pass"], 1.5)
        self.assertAlmostEqual(alpha["seconds"], 6.0)
        self.assertAlmostEqual(alpha["tools"], 9.0)
        self.assertAlmostEqual(alpha["output"], 30.0)
        beta = result["arms"]["beta"]
        self.assertEqual((beta["full_pass"], beta["remaining_pass"]), (2, 2))
        self.assertAlmostEqual(beta["usd_per_pass"], 3.0)
        pair = result["comparisons"][0]
        self.assertEqual((pair["first"], pair["second"]), ("alpha", "beta"))
        self.assertEqual((pair["first_only"], pair["second_only"]), (1, 1))
        self.assertEqual(pair["discordant"], 2)
        self.assertAlmostEqual(pair["exact_p"], 1.0)
        text = out.getvalue()
        self.assertIn("alpha vs beta", text)
        self.assertIn("Remaining passes", text)
        self.assertIn("Discordant", text)

    def test_single_arm_and_exact_p(self):
        folder, path = write_csv(
            [
                row("A", "only", 1, 1, usd=2),
                row("B", "only", 0, 1, usd=2),
            ]
        )
        self.addCleanup(folder.cleanup)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = report.summarize(path)
        self.assertEqual(result["arms"]["only"]["full_pass"], 1)
        self.assertEqual(result["arms"]["only"]["remaining_pass"], 2)
        self.assertEqual(result["comparisons"], [])
        self.assertAlmostEqual(result["arms"]["only"]["usd_per_pass"], 4.0)
        self.assertEqual(report.exact_sign_p(0, 0), 1.0)
        self.assertEqual(report.exact_sign_p(2, 0), 0.5)

    def test_validation(self):
        for rows in (
            [],
            [
                row("A", "alpha", 1, 1),
                row("A", "alpha", 0, 0),
            ],
            [
                row("A", "alpha", 1, 1),
                row("B", "alpha", 1, 1),
                row("A", "beta", 1, 1),
            ],
            [row("A", "alpha", 1, 0)],
            [row("A", "alpha", 1, 1, tools=0.25)],
            [row("A", "alpha", 1, 1, usd=float("nan"))],
            [row("A", "alpha", 1, 1, usd=float("inf"))],
            [row("A", "alpha", 2, 0)],
            [dict(row("A", "alpha", 1, 1), seconds=-1)],
        ):
            folder, path = write_csv(rows)
            try:
                with self.assertRaises(ValueError):
                    report.summarize(path)
            finally:
                folder.cleanup()


if __name__ == "__main__":
    unittest.main()
