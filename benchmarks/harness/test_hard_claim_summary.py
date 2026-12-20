"""Offline tests for the hard claim summary CLI."""

import contextlib
import csv
from fractions import Fraction
from io import StringIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import hard_claim_summary as summary


def row(suite, task, arm, verdict, order=1, sha="digest", note="ignored"):
    return {
        "id": f"{suite}-{task}-{arm}-{order}",
        "suite": suite,
        "task": task,
        "order": str(order),
        "arm": arm,
        "item": "finding",
        "sha256": sha,
        "verdict": verdict,
        "note": note,
    }


def write_csv(directory, name, rows):
    path = Path(directory) / name
    with path.open("w", newline="") as dest:
        writer = csv.DictWriter(
            dest, fieldnames=[*summary.COLUMNS, "note"], extrasaction="ignore"
        )
        writer.writeheader()
        writer.writerows(rows)
    return path


def main_rows():
    return [
        # Task tA: repeated orders and both revisions stay in one task family.
        row("s1", "tA", "native-low", "S", order=1, sha="rev1"),
        row("s1", "tA", "native-low", "F", order=2, sha="rev2"),
        row("s1", "tA", "native-high", "F", order=1, sha="rev1"),
        # Task tB has a different low-arm denominator.
        row("s1", "tB", "native-low", "S", order=1, sha="rev1"),
        row("s1", "tB", "native-low", "F", order=2, sha="rev2"),
        row("s1", "tB", "native-low", "F", order=3, sha="rev1"),
        row("s1", "tB", "native-high", "R", order=1, sha="rev2"),
        row("s1", "tC", "native-low", "F"),
        row("s1", "tC", "native-high", "U"),
        row("s2", "td", "native-low", "S"),
        row("s2", "td", "native-high", "S"),
        row("s2", "td", "native-high", "F", order=2),
    ]


class HardClaimSummaryTests(unittest.TestCase):
    def test_counts_fractions_and_pooled_task_swap(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, "main.csv", main_rows())
            rows = summary.load(path)
        self.assertEqual(len(rows), len(main_rows()))
        self.assertTrue(all("note" not in r for r in rows))
        entries = {entry["suite"]: entry for entry in summary.summarize(rows)}

        s1 = entries["s1"]
        low = s1["arms"]["native-low"]
        high = s1["arms"]["native-high"]
        self.assertEqual(low["counts"], {"S": 2, "F": 4, "R": 0, "U": 0})
        self.assertEqual(low["all"], 6)
        self.assertEqual(low["support"], Fraction(1, 3))
        self.assertEqual(low["adverse"], Fraction(2, 3))
        self.assertEqual(low["unresolved"], 0)
        self.assertEqual(high["counts"], {"S": 0, "F": 1, "R": 1, "U": 1})
        self.assertEqual(high["all"], 3)
        self.assertEqual(high["support"], 0)
        self.assertEqual(high["adverse"], Fraction(2, 3))
        self.assertEqual(high["unresolved"], Fraction(1, 3))
        # Pooled 2/6 - 0/3, not a mean of per-task ratios.
        self.assertEqual(s1["diff"], Fraction(1, 3))
        # Swapping tA or tB gives +/-1/20; keeping/swapping both gives +/-1/3.
        self.assertEqual(s1["p"], Fraction(1, 2))

        s2 = entries["s2"]
        self.assertEqual(s2["arms"]["native-low"]["support"], 1)
        self.assertEqual(s2["arms"]["native-high"]["support"], Fraction(1, 2))
        self.assertEqual(s2["diff"], Fraction(1, 2))
        self.assertEqual(s2["p"], 1)

        combined = entries["combined"]
        low = combined["arms"]["native-low"]
        high = combined["arms"]["native-high"]
        self.assertEqual(low["counts"], {"S": 3, "F": 4, "R": 0, "U": 0})
        self.assertEqual(high["counts"], {"S": 1, "F": 2, "R": 1, "U": 1})
        self.assertEqual(low["all"], 7)
        self.assertEqual(high["all"], 5)
        self.assertEqual(low["support"], Fraction(3, 7))
        self.assertEqual(low["adverse"], Fraction(4, 7))
        self.assertEqual(high["support"], Fraction(1, 5))
        self.assertEqual(high["adverse"], Fraction(3, 5))
        self.assertEqual(high["unresolved"], Fraction(1, 5))
        self.assertEqual(combined["diff"], Fraction(8, 35))
        self.assertEqual(combined["p"], Fraction(1, 4))

    def test_hand_computed_randomization_quarter(self):
        rows = [
            row("p25", "t1", "native-low", "S"),
            row("p25", "t1", "native-high", "F"),
            row("p25", "t2", "native-low", "S"),
            row("p25", "t2", "native-high", "F"),
            row("p25", "t3", "native-low", "S"),
            row("p25", "t3", "native-high", "F"),
        ]
        entries = summary.summarize(rows)
        entry = entries[0]
        self.assertEqual(entry["diff"], 1)
        # Only all three tasks kept, or all three swapped, reach 1.
        self.assertEqual(entry["p"], Fraction(2, 8))

    def test_empty_arm_ratios_are_explicit(self):
        rows = [
            row("solo", "t", "native-high", "F"),
            row("solo", "t", "native-high", "R", order=2),
            row("solo", "t", "native-high", "U", order=3),
        ]
        entries = summary.summarize(rows)
        entry = entries[0]
        low = entry["arms"]["native-low"]
        high = entry["arms"]["native-high"]
        self.assertEqual(low["counts"], {"S": 0, "F": 0, "R": 0, "U": 0})
        self.assertEqual(low["all"], 0)
        self.assertIsNone(low["support"])
        self.assertIsNone(low["adverse"])
        self.assertIsNone(low["unresolved"])
        self.assertEqual(high["support"], 0)
        self.assertEqual(high["adverse"], Fraction(2, 3))
        self.assertEqual(high["unresolved"], Fraction(1, 3))
        self.assertIsNone(entry["diff"])
        self.assertIsNone(entry["p"])
        output = summary.render(entries)
        self.assertIn(
            "| solo | native-low | 0 | 0 | 0 | 0 | 0 | n/a | n/a | n/a |",
            output,
        )
        self.assertIn("| solo | n/a | n/a |", output)

    def test_cli_output_and_validation(self):
        rows = [
            row("p25", "t1", "native-low", "S"),
            row("p25", "t1", "native-high", "F"),
            row("p25", "t2", "native-low", "S"),
            row("p25", "t2", "native-high", "F"),
            row("p25", "t3", "native-low", "S"),
            row("p25", "t3", "native-high", "F"),
        ]
        expected = "\n".join(
            [
                "| Suite | Arm | S | F | R | U | All | Support | Adverse | Unresolved |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
                "| p25 | native-low | 3 | 0 | 0 | 0 | 3 | 1.0000 | 0.0000 | 0.0000 |",
                "| p25 | native-high | 0 | 3 | 0 | 0 | 3 | 0.0000 | 1.0000 | 0.0000 |",
                "| combined | native-low | 3 | 0 | 0 | 0 | 3 | 1.0000 | 0.0000 | 0.0000 |",
                "| combined | native-high | 0 | 3 | 0 | 0 | 3 | 0.0000 | 1.0000 | 0.0000 |",
                "",
                "| Suite | Low-high support diff | P |",
                "|---|---:|---:|",
                "| p25 | 1.0000 | 0.25 |",
                "| combined | 1.0000 | 0.25 |",
            ]
        )
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, "p25.csv", rows)
            stdout = StringIO()
            with (
                mock.patch.object(sys, "argv", ["hard_claim_summary.py", str(path)]),
                contextlib.redirect_stdout(stdout),
            ):
                summary.main()
            self.assertEqual(stdout.getvalue().rstrip("\n"), expected)

            bad = write_csv(directory, "bad.csv", [row("s", "t", "native-low", "X")])
            with (
                mock.patch.object(sys, "argv", ["hard_claim_summary.py", str(bad)]),
                contextlib.redirect_stderr(StringIO()),
                self.assertRaises(SystemExit) as exc,
            ):
                summary.main()
            self.assertEqual(exc.exception.code, 2)

            header = Path(directory) / "short.csv"
            header.write_text("suite,task,arm,verdict\n")
            with self.assertRaises(ValueError):
                summary.load(header)


if __name__ == "__main__":
    unittest.main()
