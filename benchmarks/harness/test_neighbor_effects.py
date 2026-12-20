"""Offline tests for the both versus neighbor statistical analysis."""

import contextlib
import csv
import io
import json
import math
from pathlib import Path
import tempfile
import time
import unittest

import neighbor_effects as analysis


TRIAL_COLUMNS = (
    "rep",
    "task",
    "arm",
    "passed",
    "status",
    "worker_s",
    "tests_modified",
    "patch_sha256",
    "first_sha256",
    "seconds",
    "tools",
    "requests",
    "metered",
    "input",
    "cached",
    "output",
    "reasoning",
    "estimated_usd",
    "observed_usd",
    "first_input",
    "labels",
    "label_words",
    "tool_turns",
    "multi",
    "opening_calls",
    "observed_input",
    "observed_cached",
    "observed_output",
)

ROSTER_COLUMNS = (
    "instance_id",
    "f2p",
    "p2p",
    "base_rc",
    "base_failed",
    "base_preserved",
    "gold_rc",
    "gold_passed",
    "gold_preserved",
    "base_s",
    "gold_s",
    "verified",
    "runtime",
    "base_commit",
    "version",
    "donor_version",
    "screen",
)

# Four issues: paired pass-count differences are +1, +1, +1 and -1.
# Overall exact two-sided sign-flip p is 10/16 = 0.625.
TASKS = (
    ("sympy__t1", (1, 1, 0), (1, 1, 1)),
    ("sympy__t2", (1, 0, 0), (1, 1, 0)),
    ("sphinx__t3", (0, 0, 0), (0, 0, 1)),
    ("sphinx__t4", (1, 1, 0), (1, 0, 0)),
)
VERIFIED = [task for task, _, _ in TASKS]


def trial_row(
    task="sympy__t1",
    rep=1,
    arm="both",
    passed=0,
    status="completed",
    usd="1.0",
    worker_s="10.0",
    requests="2",
    metered=None,
    tools="1",
):
    return {
        "rep": str(rep),
        "task": task,
        "arm": arm,
        "passed": str(passed),
        "status": status,
        "worker_s": str(worker_s),
        "tests_modified": "False",
        "patch_sha256": "0" * 64,
        "first_sha256": "0" * 64,
        "seconds": "1.0",
        "tools": str(tools),
        "requests": str(requests),
        "metered": str(requests if metered is None else metered),
        "input": "1",
        "cached": "0",
        "output": "1",
        "reasoning": "0",
        "estimated_usd": str(usd),
        "observed_usd": str(usd),
        "first_input": "1",
        "labels": "1",
        "label_words": "1",
        "tool_turns": "1",
        "multi": "0",
        "opening_calls": "1",
        "observed_input": "1",
        "observed_cached": "0",
        "observed_output": "1",
    }


def roster_row(task, verified="True"):
    return {
        "instance_id": task,
        "f2p": "1",
        "p2p": "1",
        "base_rc": "1",
        "base_failed": "1",
        "base_preserved": "1",
        "gold_rc": "0",
        "gold_passed": "1",
        "gold_preserved": "1",
        "base_s": "1.0",
        "gold_s": "1.0",
        "verified": verified,
        "runtime": "r",
        "base_commit": "0" * 64,
        "version": "1",
        "donor_version": "1",
        "screen": "ok",
    }


def sample_rows():
    rows = []
    for task, both_passes, neighbor_passes in TASKS:
        for rep in (1, 2, 3):
            rows.append(
                trial_row(
                    task=task,
                    rep=rep,
                    arm="both",
                    passed=both_passes[rep - 1],
                    usd="1.0",
                    worker_s="10.0",
                    requests="2",
                    tools="1",
                )
            )
            rows.append(
                trial_row(
                    task=task,
                    rep=rep,
                    arm="neighbor",
                    passed=neighbor_passes[rep - 1],
                    usd="2.0",
                    worker_s="5.0",
                    requests="3",
                    tools="4",
                )
            )
    return rows


def write_table(path, columns, rows):
    with Path(path).open("w", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=columns, extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


class Fixture:
    def __init__(self, rows=None, roster=None, split=False):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.roster = self.root / "roster.csv"
        roster_rows = roster
        if roster_rows is None:
            roster_rows = [roster_row(task) for task in VERIFIED]
            roster_rows.append(roster_row("django__ignored", "False"))
        write_table(self.roster, ROSTER_COLUMNS, roster_rows)
        self.trials = []
        rows = sample_rows() if rows is None else rows
        if split:
            first = [row for row in rows if row["task"].startswith("sympy__")]
            second = [row for row in rows if not row["task"].startswith("sympy__")]
            for name, part in (("a.csv", first), ("b.csv", second)):
                path = self.root / name
                write_table(path, TRIAL_COLUMNS, part)
                self.trials.append(path)
        else:
            path = self.root / "trials.csv"
            write_table(path, TRIAL_COLUMNS, rows)
            self.trials.append(path)

    def cleanup(self):
        self.folder.cleanup()


class NeighborEffectsTest(unittest.TestCase):
    def fixture(self, **kwargs):
        fixture = Fixture(**kwargs)
        self.addCleanup(fixture.cleanup)
        return fixture

    def test_summary_primary_secondary_counts_and_repositories(self):
        fixture = self.fixture(split=True)
        result = analysis.analyze(fixture.trials, fixture.roster, draws=200, seed=7)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["design"]["tasks"], 4)
        self.assertEqual(result["design"]["trials"], 24)
        self.assertEqual(result["design"]["arms"], ["both", "neighbor"])
        self.assertEqual(result["design"]["repositories"], ["sphinx", "sympy"])
        self.assertEqual(result["design"]["draws"], 200)

        # both 5/12 and neighbor 7/12 pass.
        expected_pp = 100 * (7 / 12 - 5 / 12)
        self.assertAlmostEqual(result["primary"]["difference_pp"], expected_pp)
        self.assertEqual(result["primary"]["unit"], "percentage_points")
        self.assertEqual(result["primary"]["p_sign_flip"], 0.625)
        ci = result["primary"]["ci95"]
        self.assertEqual(len(ci), 2)
        self.assertLessEqual(ci[0], ci[1])

        secondary = result["secondary"]
        self.assertAlmostEqual(
            secondary["model_spend_per_pass"]["pct_change"],
            100 * ((24 / 7) / (12 / 5) - 1),
        )
        self.assertAlmostEqual(secondary["requests"]["pct_change"], 50.0)
        self.assertAlmostEqual(
            secondary["worker_time_per_pass"]["pct_change"],
            100 * ((60 / 7) / (120 / 5) - 1),
        )
        self.assertAlmostEqual(secondary["tool_counts"]["pct_change"], 300.0)

        paired = result["paired_pass_counts"]
        self.assertEqual((paired["wins"], paired["losses"], paired["ties"]), (3, 1, 0))
        self.assertEqual(paired["sum_difference"], 2)

        repos = result["repositories"]
        self.assertEqual(set(repos), {"sympy", "sphinx"})
        self.assertEqual(repos["sympy"]["paired_pass_counts"]["p_sign_flip"], 0.5)
        self.assertEqual(repos["sphinx"]["paired_pass_counts"]["wins"], 1)
        self.assertEqual(repos["sphinx"]["paired_pass_counts"]["losses"], 1)
        self.assertEqual(repos["sphinx"]["paired_pass_counts"]["p_sign_flip"], 1.0)
        self.assertEqual(repos["sympy"]["tasks"], 2)
        self.assertEqual(repos["sympy"]["trials"], 12)
        self.assertAlmostEqual(
            result["raw_totals"]["neighbor"]["observed_usd_per_pass"], 24 / 7
        )
        self.assertEqual(result["provenance"]["offline"], True)
        self.assertEqual(result["provenance"]["measured_model_cost_usd"], 0.0)
        self.assertEqual(len(result["provenance"]["roster"]["sha256"]), 64)
        self.assertEqual(len(result["provenance"]["trials"]), 2)
        self.assertEqual(
            [item["rows"] for item in result["provenance"]["trials"]], [12, 12]
        )

    def test_cli_stdout_json_and_failures(self):
        fixture = self.fixture()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = analysis.main(
                [str(fixture.trials[0]), "--roster", str(fixture.roster)]
            )
        self.assertEqual(status, 0)
        result = json.loads(out.getvalue())
        self.assertEqual(result["design"]["draws"], 10000)
        self.assertEqual(result["design"]["seed"], 20261218)
        self.assertEqual(result["design"]["trials"], 24)
        self.assertEqual(result["primary"]["p_sign_flip"], 0.625)
        before = sorted(path.name for path in fixture.root.iterdir())
        with contextlib.redirect_stdout(io.StringIO()):
            analysis.main([str(fixture.trials[0]), "--roster", str(fixture.roster)])
        after = sorted(path.name for path in fixture.root.iterdir())
        self.assertEqual(before, after)

        missing = fixture.root / "missing.csv"
        for argv in (
            [str(missing), "--roster", str(fixture.roster)],
            [str(fixture.trials[0]), "--roster", str(missing)],
            [str(fixture.trials[0])],
        ):
            stdout = io.StringIO()
            stderr = io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as caught:
                    analysis.main(argv)
            self.assertEqual(caught.exception.code, 2)
            self.assertEqual(stdout.getvalue(), "")
            self.assertTrue(stderr.getvalue())

    def test_roster_must_match_exactly(self):
        fixture = self.fixture()
        rows = sample_rows()
        missing_rows = [row for row in rows if row["task"] != "sphinx__t4"]
        path = fixture.root / "missing.csv"
        write_table(path, TRIAL_COLUMNS, missing_rows)
        with self.assertRaisesRegex(ValueError, "missing trial tasks"):
            analysis.analyze([path], fixture.roster, draws=5)

        extra_rows = rows + [
            trial_row(
                task="django__ignored",
                rep=rep,
                arm=arm,
                passed=0,
            )
            for rep in (1, 2, 3)
            for arm in analysis.ARMS
        ]
        extra = fixture.root / "extra.csv"
        write_table(extra, TRIAL_COLUMNS, extra_rows)
        with self.assertRaisesRegex(ValueError, "unexpected trial tasks"):
            analysis.analyze([extra], fixture.roster, draws=5)

        bad_roster = fixture.root / "bad-roster.csv"
        write_table(
            bad_roster,
            ROSTER_COLUMNS,
            [roster_row(task) for task in VERIFIED]
            + [roster_row("django__ignored", "maybe")],
        )
        with self.assertRaisesRegex(ValueError, "verified must be"):
            analysis.analyze(fixture.trials, bad_roster, draws=5)

        duplicate_roster = fixture.root / "dup-roster.csv"
        write_table(
            duplicate_roster,
            ROSTER_COLUMNS,
            [roster_row(task) for task in VERIFIED]
            + [roster_row("sympy__t1", "False")],
        )
        with self.assertRaisesRegex(ValueError, "duplicate instance_id"):
            analysis.analyze(fixture.trials, duplicate_roster, draws=5)

        none_roster = fixture.root / "none-roster.csv"
        write_table(
            none_roster,
            ROSTER_COLUMNS,
            [roster_row(task, "False") for task in VERIFIED],
        )
        with self.assertRaisesRegex(ValueError, "no verified=True tasks"):
            analysis.analyze(fixture.trials, none_roster, draws=5)

        missing_column = fixture.root / "short-roster.csv"
        with missing_column.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["instance_id"])
            writer.writeheader()
            writer.writerow({"instance_id": "sympy__t1"})
        with self.assertRaisesRegex(ValueError, "missing required columns"):
            analysis.load_roster(missing_column)

    def test_timeout_remains_in_primary(self):
        rows = sample_rows()
        rows[0].update(status="timeout", passed="0", requests="5", metered="4")
        d = analysis.summarize(rows, VERIFIED, draws=5)
        self.assertEqual(d["accounting"][rows[0]["arm"]], dict(timeouts=1, unmetered=1))
        self.assertEqual(d["design"]["trials"], len(rows))
        self.assertIsNone(d["secondary"]["model_spend_per_pass"]["pct_change"])
        for bad in (dict(passed="1"), dict(status="completed"), dict(metered="1000")):
            with self.assertRaises(ValueError):
                analysis.summarize([dict(rows[0], **bad)] + rows[1:], VERIFIED, draws=5)

    def test_bad_rows_and_near_failures(self):
        rows = sample_rows()
        with self.assertRaisesRegex(ValueError, "duplicate trial"):
            analysis.summarize(rows + [rows[0]], VERIFIED, draws=5)
        with self.assertRaisesRegex(ValueError, "incomplete trial design"):
            analysis.summarize(rows[:-1], VERIFIED, draws=5)

        def all_rows(**changes):
            return [dict(row, **changes) for row in rows]

        bad_mutations = {
            "bad meter": dict(metered="3", requests="2"),
            "requests must be positive": dict(requests="0", metered="0"),
            "nonnegative integer": dict(tools="1.5"),
            "must be 0 or 1": dict(passed="2"),
            "incomplete trial": dict(status="running"),
            "must be one of": dict(arm="edit"),
            "must be a round": dict(rep="4"),
            "nonempty string": dict(task=""),
            "finite nonnegative": dict(observed_usd="nan"),
        }
        for pattern, changes in bad_mutations.items():
            with self.subTest(pattern=pattern, changes=changes):
                with self.assertRaisesRegex(ValueError, pattern):
                    analysis.summarize(all_rows(**changes), VERIFIED, draws=5)

        for bad_usd in ("-0.01", "inf", "", "abc"):
            with self.subTest(bad_usd=bad_usd):
                with self.assertRaisesRegex(ValueError, "finite nonnegative"):
                    analysis.summarize(
                        all_rows(observed_usd=bad_usd), VERIFIED, draws=5
                    )
        for bad_time in ("-1", "inf"):
            with self.subTest(bad_time=bad_time):
                with self.assertRaisesRegex(ValueError, "finite nonnegative"):
                    analysis.summarize(all_rows(worker_s=bad_time), VERIFIED, draws=5)
        missing_meter = [dict(row) for row in rows]
        del missing_meter[0]["metered"]
        with self.assertRaisesRegex(ValueError, "missing columns"):
            analysis.summarize(missing_meter, VERIFIED, draws=5)

        fixture = self.fixture()
        with self.assertRaisesRegex(ValueError, "duplicate trial"):
            analysis.analyze(
                [fixture.trials[0], fixture.trials[0]],
                fixture.roster,
                draws=5,
            )

        far_rows = []
        for copy in range(100):
            far_rows.extend(dict(row) for row in rows)
        with self.assertRaisesRegex(ValueError, "duplicate trial"):
            analysis.summarize(far_rows, VERIFIED, draws=5)

        empty = fixture.root / "empty.csv"
        empty.write_text(",".join(TRIAL_COLUMNS) + "\n")
        with self.assertRaisesRegex(ValueError, "contains no rows"):
            analysis.analyze([empty], fixture.roster, draws=5)

    def test_exact_sign_flip_known_values(self):
        known = {
            (0, 0): 1.0,
            (3, -2, 1): 0.75,
            (3, 3, 3): 0.25,
            (1, -1, 0): 1.0,
            (1, 1, 1, -1): 0.625,
        }
        for values, expected in known.items():
            with self.subTest(values=values):
                self.assertAlmostEqual(analysis.sign_flip_p(list(values)), expected)
        self.assertEqual(analysis.sign_flip_p([1, 1, 1, -1]), 10 / 16)
        self.assertAlmostEqual(analysis.sign_flip_p([2, -2]), 1.0)
        for bad in ([True], ["1"], [1.5], [None]):
            with self.assertRaisesRegex(ValueError, "must be integers"):
                analysis.sign_flip_p(bad)

    def test_far_tail_and_dp_time(self):
        values = [1] * 400
        started = time.perf_counter()
        p = analysis.sign_flip_p(values)
        elapsed = time.perf_counter() - started
        self.assertEqual(p, math.ldexp(1.0, -399))
        self.assertLess(elapsed, 2.0)

        # A mixed far-tail sample with the same bounded differences stays fast.
        mixed = ([3] * 150) + ([2] * 150) + ([1] * 150)
        started = time.perf_counter()
        p = analysis.sign_flip_p(mixed)
        elapsed = time.perf_counter() - started
        self.assertGreaterEqual(p, 0.0)
        self.assertLessEqual(p, 1.0)
        self.assertLess(elapsed, 2.0)

        # Compare DP against exhaustive enumeration for a small mixed case.
        small = [3, -2, 1, 0, -1]
        brute = 0
        for mask in range(2 ** len(small)):
            total = sum(
                (value if mask & (1 << i) else -value) for i, value in enumerate(small)
            )
            brute += abs(total) >= abs(sum(small))
        self.assertEqual(analysis.sign_flip_p(small), brute / 2 ** len(small))


if __name__ == "__main__":
    unittest.main()
