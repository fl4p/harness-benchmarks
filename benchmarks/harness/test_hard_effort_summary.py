"""Offline checks for the hard review summary's optional effort-pair mode."""

import contextlib
import csv
from io import StringIO
import sys
import tempfile
from decimal import Decimal
from pathlib import Path
import unittest
from unittest import mock

import hard_review_summary as summary


DEFAULT_OUTPUT = """| Suite | Arm | Hits | Possible | Micro recall | Mean family recall | Alarms | USD | USD/hit | Total s | Median s | Tools | Requests | Input | Cached | Output | Reasoning |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| demo | native | 3 | 4 | 0.7500 | 0.7500 | 0 | 2.000000 | 0.666667 | 40.00 | 20.00 | 4 | 2 | 20 | 0 | 10 | 2 |
| demo | native-investigate | 1 | 4 | 0.2500 | 0.2500 | 0 | 4.000000 | 4.000000 | 60.00 | 30.00 | 4 | 2 | 20 | 0 | 10 | 2 |

| Suite | Tasks | P(hits) | P(USD) | P(seconds) |
|---|---:|---:|---:|---:|
| demo | 2 | 0.5 | 0.5 | 0.5 |

| Suite | Family | Native hits | Native USD | Native-investigate hits | Native-investigate USD |
|---|---|---:|---:|---:|---:|
| demo | a | 2 | 1.000000 | 1 | 2.000000 |
| demo | b | 1 | 1.000000 | 0 | 2.000000 |"""

EFFORT_OUTPUT = """| Suite | Arm | Hits | Possible | Micro recall | Mean family recall | Alarms | USD | USD/hit | Total s | Median s | Tools | Requests | Input | Cached | Output | Reasoning |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| demo | native-high | 3 | 4 | 0.7500 | 0.7500 | 0 | 2.000000 | 0.666667 | 30.00 | 15.00 | 4 | 2 | 20 | 0 | 10 | 2 |
| demo | native-low | 1 | 4 | 0.2500 | 0.2500 | 0 | 4.000000 | 4.000000 | 30.00 | 15.00 | 4 | 2 | 20 | 0 | 10 | 2 |

| Suite | Tasks | P(hits) | P(USD) | P(seconds) |
|---|---:|---:|---:|---:|
| demo | 2 | 0.5 | 0.5 | 1 |

| Suite | Family | Native-high hits | Native-high USD | Native-low hits | Native-low USD |
|---|---|---:|---:|---:|---:|
| demo | a | 2 | 1.000000 | 1 | 2.000000 |
| demo | b | 1 | 1.000000 | 0 | 2.000000 |"""


def row(task, arm, hits, seconds, usd, possible=2):
    return {
        "suite": "demo",
        "task": task,
        "repeat": "0",
        "arm": arm,
        "possible": str(possible),
        "hits": str(hits),
        "alarms": "0",
        "seconds": str(seconds),
        "tools": "2",
        "requests": "1",
        "input": "10",
        "cached": "0",
        "output": "5",
        "reasoning": "1",
        "estimated_usd": str(usd),
    }


def write_csv(directory, name, rows):
    path = Path(directory) / name
    with path.open("w", newline="") as dest:
        writer = csv.DictWriter(dest, fieldnames=summary.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def default_rows():
    return [
        row("a", "native", 2, 10, 1),
        row("a", "native-investigate", 1, 20, 2),
        row("b", "native", 1, 30, 1),
        row("b", "native-investigate", 0, 40, 2),
    ]


def effort_rows():
    return [
        row("a", "native-high", 2, 10, 1),
        row("a", "native-low", 1, 20, 2),
        row("b", "native-high", 1, 20, 1),
        row("b", "native-low", 0, 10, 2),
    ]


class HardEffortSummaryTests(unittest.TestCase):
    def test_default_mode_is_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, "default.csv", default_rows())
            rows = summary.load(path)
            result = summary.summarize(rows)
        self.assertEqual(set(result[0]["families"]["a"]), set(summary.ARMS))
        self.assertEqual(
            result[0]["families"]["a"],
            {
                "native": (2, Decimal("1")),
                "native-investigate": (1, Decimal("2")),
            },
        )
        self.assertEqual(
            (result[0]["p_hits"], result[0]["p_usd"], result[0]["p_seconds"]),
            (0.5, 0.5, 0.5),
        )
        self.assertEqual(summary.render(result), DEFAULT_OUTPUT)

    def test_effort_pair_arms_and_cli_flag(self):
        self.assertEqual(summary.EFFORT_ARMS, ("native-high", "native-low"))
        with tempfile.TemporaryDirectory() as directory:
            effort_path = write_csv(directory, "effort.csv", effort_rows())
            default_path = write_csv(directory, "default.csv", default_rows())
            with self.assertRaises(ValueError):
                summary.load(effort_path)
            with self.assertRaises(ValueError):
                summary.load(default_path, summary.EFFORT_ARMS)
            rows = summary.load(effort_path, summary.EFFORT_ARMS)
            result = summary.summarize(rows, summary.EFFORT_ARMS)
            self.assertEqual(set(result[0]["families"]["a"]), set(summary.EFFORT_ARMS))
            self.assertEqual(
                result[0]["families"]["b"],
                {
                    "native-high": (1, Decimal("1")),
                    "native-low": (0, Decimal("2")),
                },
            )
            self.assertEqual(
                (result[0]["p_hits"], result[0]["p_usd"], result[0]["p_seconds"]),
                (0.5, 0.5, 1.0),
            )
            self.assertEqual(summary.render(result, summary.EFFORT_ARMS), EFFORT_OUTPUT)
            stdout = StringIO()
            with (
                mock.patch.object(
                    sys,
                    "argv",
                    ["hard_review_summary.py", "--effort-pair", str(effort_path)],
                ),
                contextlib.redirect_stdout(stdout),
            ):
                summary.main()
            self.assertEqual(stdout.getvalue().rstrip("\n"), EFFORT_OUTPUT)
            with (
                mock.patch.object(
                    sys, "argv", ["hard_review_summary.py", str(effort_path)]
                ),
                contextlib.redirect_stderr(StringIO()),
                self.assertRaises(SystemExit) as exc,
            ):
                summary.main()
            self.assertEqual(exc.exception.code, 2)

    def test_effort_pair_keeps_pair_checks(self):
        duplicate = effort_rows()
        duplicate[1]["arm"] = "native-high"
        missing = effort_rows()[:-1]
        mismatched = effort_rows()
        mismatched[1]["possible"] = "3"
        with tempfile.TemporaryDirectory() as directory:
            for name, rows in (
                ("duplicate.csv", duplicate),
                ("missing.csv", missing),
                ("mismatched.csv", mismatched),
            ):
                path = write_csv(directory, name, rows)
                with self.assertRaises(ValueError):
                    summary.load(path, summary.EFFORT_ARMS)


if __name__ == "__main__":
    unittest.main()
