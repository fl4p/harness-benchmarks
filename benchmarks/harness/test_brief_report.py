"""Offline synthetic tests for the brief benchmark reporter."""

import contextlib
import csv
import io
from pathlib import Path
import tempfile
import unittest

import brief_report as report


def row(
    repo="r1",
    task="t1",
    round=1,
    arm="stock",
    passed=0,
    public=0,
    hidden=0,
    seconds=1,
    tools=2,
    output=10,
    usd=1.0,
    extra="ignored",
):
    return dict(
        repo=repo,
        task=task,
        round=str(round),
        arm=arm,
        passed=str(passed),
        public=str(public),
        hidden=str(hidden),
        seconds=seconds,
        tools=tools,
        output=output,
        estimated_usd=usd,
        extra=extra,
    )


def write_csv(rows):
    folder = tempfile.TemporaryDirectory()
    path = Path(folder.name) / "brief.csv"
    fieldnames = [*report.COLUMNS, "extra"]
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for item in rows:
            writer.writerow(item)
    return folder, path


def task_rows(repo, task, stock, brief, metrics):
    result = []
    for arm, flags in (("stock", stock), ("brief", brief)):
        seconds, tools, output, usd = metrics[arm]
        for rnd, (passed, public, hidden) in enumerate(flags, 1):
            result.append(
                row(
                    repo=repo,
                    task=task,
                    round=rnd,
                    arm=arm,
                    passed=passed,
                    public=public,
                    hidden=hidden,
                    seconds=seconds,
                    tools=tools,
                    output=output,
                    usd=usd,
                )
            )
    return result


def sample_rows():
    rows = []
    rows += task_rows(
        "repoA",
        "t1",
        [(0, 0, 0)] * 3,
        [(1, 1, 1)] * 3,
        {"stock": (10, 2, 100, 1.0), "brief": (20, 4, 200, 2.0)},
    )
    rows += task_rows(
        "repoA",
        "t2",
        [(1, 1, 1)] * 3,
        [(1, 1, 1), (1, 1, 0), (0, 0, 0)],
        {"stock": (5, 1, 50, 0.5), "brief": (5, 1, 50, 0.5)},
    )
    rows += task_rows(
        "repoB",
        "t3",
        [(1, 1, 1), (0, 0, 0), (0, 0, 0)],
        [(1, 1, 1), (1, 1, 1), (0, 0, 0)],
        {"stock": (2, 3, 30, 0.25), "brief": (2, 3, 30, 0.25)},
    )
    return rows


class BriefReportTests(unittest.TestCase):
    def test_summary_totals_and_exact_sign_flip(self):
        folder, path = write_csv(sample_rows())
        self.addCleanup(folder.cleanup)
        self.assertAlmostEqual(report.sign_flip([3, -2, 1]), 0.75)
        self.assertAlmostEqual(report.sign_flip([0, 0]), 1.0)
        self.assertAlmostEqual(report.sign_flip([3, 3, 3]), 0.25)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            report.main([str(path)])
        text = out.getvalue()
        self.assertIn("Repository repoA", text)
        self.assertIn("Repository repoB", text)
        self.assertIn("Combined", text)
        self.assertIn("USD/pass", text)
        self.assertIn("Median seconds", text)
        self.assertIn("Summed minutes", text)

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = report.summarize(path)
        stock = result["arms"]["stock"]
        brief = result["arms"]["brief"]
        self.assertEqual((stock["tasks"], stock["trials"]), (3, 9))
        self.assertEqual((stock["public"], stock["hidden"], stock["strict"]), (4, 4, 4))
        self.assertAlmostEqual(stock["usd"], 5.25)
        self.assertAlmostEqual(stock["usd_per_pass"], 1.3125)
        self.assertAlmostEqual(stock["median_seconds"], 5.0)
        self.assertAlmostEqual(stock["minutes"], 0.85)
        self.assertEqual((stock["tools"], stock["output"]), (18, 540))
        self.assertEqual((brief["public"], brief["hidden"], brief["strict"]), (7, 6, 6))
        self.assertAlmostEqual(brief["usd"], 8.25)
        self.assertAlmostEqual(brief["usd_per_pass"], 1.375)
        self.assertAlmostEqual(brief["median_seconds"], 5.0)
        self.assertAlmostEqual(brief["minutes"], 1.35)
        self.assertEqual((brief["tools"], brief["output"]), (24, 840))

        repo_a = result["repos"]["repoA"]
        self.assertEqual(repo_a["arms"]["stock"]["strict"], 3)
        self.assertEqual(repo_a["arms"]["brief"]["strict"], 4)
        self.assertAlmostEqual(
            repo_a["arms"]["brief"]["median_seconds"], 12.5
        )
        self.assertAlmostEqual(repo_a["arms"]["brief"]["minutes"], 1.25)
        self.assertAlmostEqual(repo_a["comparison"]["exact_p"], 1.0)
        repo_b = result["repos"]["repoB"]
        self.assertEqual(repo_b["arms"]["stock"]["strict"], 1)
        self.assertEqual(repo_b["arms"]["brief"]["strict"], 2)
        comparison = result["comparison"]
        self.assertEqual((comparison["tasks"], comparison["diff"]), (3, 2))
        self.assertEqual(
            (comparison["stock_strict"], comparison["brief_strict"]), (4, 6)
        )
        self.assertEqual(
            (comparison["brief_wins"], comparison["stock_wins"], comparison["ties"]),
            (2, 1, 0),
        )
        self.assertAlmostEqual(comparison["exact_p"], 0.75)

    def test_known_bad_inputs(self):
        def check_bad(rows, message="expected ValueError"):
            folder, path = write_csv(rows)
            self.addCleanup(folder.cleanup)
            with self.assertRaises(ValueError, msg=message):
                report.load(path)

        base = [
            row(repo="repo", task="task", round=rnd, arm=arm, passed=1, public=1, hidden=1)
            for arm in ("stock", "brief")
            for rnd in (1, 2, 3)
        ]

        def changed(index=0, **changes):
            rows = [dict(item) for item in base]
            rows[index] = dict(rows[index], **changes)
            return rows

        check_bad(base + base[:1], "duplicate trial")
        check_bad(base[:-1], "missing round")
        check_bad(changed(round="4"), "bad round")
        check_bad(changed(round="x"), "non-numeric round")
        check_bad(changed(arm="other"), "unknown arm")
        check_bad(changed(repo=""), "blank repo")
        check_bad(changed(task=""), "blank task")
        check_bad(changed(passed="2"), "bad passed flag")
        check_bad(changed(public=""), "blank public flag")
        check_bad(changed(hidden="yes"), "bad hidden flag")
        check_bad(changed(seconds=-1), "negative seconds")
        check_bad(changed(seconds="nan"), "nan seconds")
        check_bad(changed(estimated_usd="inf"), "infinite usd")
        check_bad(changed(estimated_usd=-0.5), "negative usd")
        check_bad(changed(tools=1.5), "fractional tools")
        check_bad(changed(output=-1), "negative output")
        check_bad(changed(output="10.5"), "fractional output")

        extra = [
            row(repo="repo", task="other", round=rnd, arm="brief")
            for rnd in (1, 2, 3)
        ]
        check_bad(base + extra, "mismatched task sets")

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "missing.csv"
        with path.open("w", newline="") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=[c for c in report.COLUMNS if c != "estimated_usd"],
                extrasaction="ignore",
            )
            writer.writeheader()
            for item in base:
                writer.writerow(
                    {k: v for k, v in item.items() if k != "estimated_usd"}
                )
        with self.assertRaises(ValueError):
            report.load(path)


if __name__ == "__main__":
    unittest.main()
