"""Focused offline tests for scope_stats."""

import contextlib
import csv
import io
import json
import math
from pathlib import Path
import tempfile
import unittest

import neighbor_effects
from scope_stats import ARMS, DRAWS, SEED, load, main, summarize

HEADER = "task,rep,arm,passed,requests,tools,observed_usd,metered"


def row(
    task="t1",
    rep=1,
    arm="both",
    passed=0,
    requests=2,
    tools=1,
    observed_usd=1.0,
    metered=None,
):
    return {
        "task": task,
        "rep": rep,
        "arm": arm,
        "passed": passed,
        "requests": requests,
        "tools": tools,
        "observed_usd": observed_usd,
        "metered": requests if metered is None else metered,
    }


def sample_rows():
    # Three issues, two rounds.  Paired pass-count differences are +1, 0, +1.
    passes = {
        "both": {"t1": (0, 1), "t2": (1, 0), "t3": (0, 0)},
        "scope": {"t1": (1, 1), "t2": (1, 0), "t3": (0, 1)},
    }
    rows = []
    for task in ("t1", "t2", "t3"):
        for rep in (1, 2):
            for arm, requests, usd in (
                ("both", 2, 1.0),
                ("scope", 3, 2.0),
            ):
                rows.append(
                    row(
                        task=task,
                        rep=rep,
                        arm=arm,
                        passed=passes[arm][task][rep - 1],
                        requests=requests,
                        tools=4,
                        observed_usd=usd,
                    )
                )
    return rows


def write_csv(path, rows, columns=None):
    columns = columns or tuple(rows[0])
    with Path(path).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=columns,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)
    return path


class ScopeStatsTest(unittest.TestCase):
    def fixture(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Path(folder.name)

    def test_known_counts_comparison_and_spend(self):
        result = summarize(sample_rows(), draws=200, seed=7)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["seed"], 7)
        self.assertEqual(result["draws"], 200)
        self.assertEqual(result["ci_level"], 0.95)
        self.assertEqual(result["tasks"], 3)
        self.assertEqual(result["rounds"], 2)
        self.assertEqual(result["trials"], 12)
        self.assertEqual(result["arms"], ["both", "scope"])
        self.assertEqual(result["reps"], ["1", "2"])

        both = result["counts"]["both"]
        self.assertEqual(both["trials"], 6)
        self.assertEqual(both["passes"], 2)
        self.assertEqual(both["failures"], 4)
        self.assertAlmostEqual(both["pass_rate"], 2 / 6)
        self.assertEqual(both["requests"], 12)
        self.assertEqual(both["tools"], 24)
        self.assertAlmostEqual(both["observed_usd"], 6.0)
        # Spend includes all six attempts, including four failures.
        self.assertAlmostEqual(both["observed_usd_per_pass"], 3.0)
        self.assertTrue(both["observed_usd_per_pass_includes_failures"])
        self.assertEqual(both["unmetered_requests"], 0)
        self.assertFalse(both["observed_usd_lower_bound"])
        self.assertFalse(both["observed_usd_per_pass_lower_bound"])

        scope = result["counts"]["scope"]
        self.assertEqual(scope["trials"], 6)
        self.assertEqual(scope["passes"], 4)
        self.assertEqual(scope["failures"], 2)
        self.assertEqual(scope["requests"], 18)
        self.assertEqual(scope["tools"], 24)
        self.assertAlmostEqual(scope["observed_usd"], 12.0)
        self.assertAlmostEqual(scope["observed_usd_per_pass"], 3.0)

        comparison = result["comparison"]
        self.assertEqual(comparison["name"], "scope_vs_both")
        self.assertAlmostEqual(
            comparison["pass_rate_change_pp"], 100.0 * (4 / 6 - 2 / 6)
        )
        self.assertEqual(comparison["gains"], 2)
        self.assertEqual(comparison["losses"], 0)
        self.assertEqual(comparison["ties"], 1)
        self.assertEqual(comparison["sum_pass_difference"], 2)
        self.assertEqual(comparison["p_sign_flip"], 0.5)
        self.assertEqual(
            comparison["p_sign_flip"],
            neighbor_effects.sign_flip_p([1, 0, 1]),
        )
        self.assertAlmostEqual(comparison["relative_request_change_pct"], 50.0)
        # Every issue has the same 1.5x request ratio, so bootstrap is exact.
        self.assertEqual(comparison["relative_request_change_pct_ci95"], [50.0, 50.0])
        self.assertEqual(comparison["relative_request_bootstrap_undefined_draws"], 0)
        self.assertEqual(comparison["pass_rate_bootstrap_undefined_draws"], 0)
        ci = comparison["pass_rate_change_pp_ci95"]
        self.assertEqual(len(ci), 2)
        self.assertLessEqual(ci[0], comparison["pass_rate_change_pp"])
        self.assertLessEqual(comparison["pass_rate_change_pp"], ci[1])

        spend = result["observed_spend_per_pass"]
        self.assertTrue(spend["includes_failures"])
        self.assertAlmostEqual(spend["both"], 3.0)
        self.assertAlmostEqual(spend["scope"], 3.0)
        self.assertFalse(spend["lower_bound"])
        self.assertFalse(spend["both_lower_bound"])
        self.assertFalse(spend["scope_lower_bound"])
        self.assertIsNone(spend["reason"])
        self.assertFalse(result["lower_bounds"]["any"])

    def test_default_seed_draws_and_cluster_bootstrap_determinism(self):
        rows = sample_rows()
        first = summarize(rows)
        second = summarize(rows)
        shuffled = summarize(list(reversed(rows)))
        self.assertEqual(first["seed"], SEED)
        self.assertEqual(first["draws"], DRAWS)
        self.assertEqual(SEED, 20261220)
        self.assertEqual(DRAWS, 10000)
        self.assertEqual(first, second)
        self.assertEqual(first, shuffled)
        json.dumps(first, allow_nan=False)
        ci = first["comparison"]["pass_rate_change_pp_ci95"]
        self.assertTrue(all(math.isfinite(value) for value in ci))
        self.assertLessEqual(ci[0], ci[1])

    def test_exact_sign_flip_known_multi_round_differences(self):
        # Four issues with paired pass-count differences +1, +1, +1, -1.
        patterns = {
            "t1": ((1, 1, 0), (1, 1, 1)),
            "t2": ((1, 0, 0), (1, 1, 0)),
            "t3": ((0, 0, 0), (0, 0, 1)),
            "t4": ((1, 1, 0), (1, 0, 0)),
        }
        rows = []
        for task, (both_passes, scope_passes) in patterns.items():
            for rep in (1, 2, 3):
                for arm, passed in (
                    ("both", both_passes[rep - 1]),
                    ("scope", scope_passes[rep - 1]),
                ):
                    rows.append(row(task=task, rep=rep, arm=arm, passed=passed))
        result = summarize(rows, draws=100, seed=5)
        comparison = result["comparison"]
        self.assertEqual(comparison["gains"], 3)
        self.assertEqual(comparison["losses"], 1)
        self.assertEqual(comparison["ties"], 0)
        self.assertEqual(comparison["sum_pass_difference"], 2)
        self.assertEqual(comparison["p_sign_flip"], 10 / 16)
        self.assertEqual(
            comparison["p_sign_flip"],
            neighbor_effects.sign_flip_p([1, 1, 1, -1]),
        )
        self.assertEqual(result["tasks"], 4)
        self.assertEqual(result["rounds"], 3)

    def test_single_round_and_zero_passes(self):
        rows = [
            row("t1", 1, "both", 0, requests=2, tools=1, observed_usd=1.0),
            row("t1", 1, "scope", 1, requests=2, tools=1, observed_usd=2.0),
            row("t2", 1, "both", 0, requests=2, tools=1, observed_usd=1.0),
            row("t2", 1, "scope", 0, requests=2, tools=1, observed_usd=2.0),
        ]
        result = summarize(rows, draws=50, seed=3)
        self.assertEqual(result["reps"], ["1"])
        self.assertEqual(result["rounds"], 1)
        both = result["counts"]["both"]
        self.assertEqual(both["passes"], 0)
        self.assertIsNone(both["observed_usd_per_pass"])
        self.assertEqual(both["observed_usd_per_pass_reason"], "no_passes")
        comparison = result["comparison"]
        self.assertEqual(comparison["gains"], 1)
        self.assertEqual(comparison["losses"], 0)
        self.assertEqual(comparison["ties"], 1)
        self.assertEqual(comparison["p_sign_flip"], 1.0)
        self.assertAlmostEqual(comparison["pass_rate_change_pp"], 50.0)
        ci = comparison["pass_rate_change_pp_ci95"]
        self.assertEqual(len(ci), 2)
        self.assertLessEqual(ci[0], 50.0)
        self.assertLessEqual(50.0, ci[1])

    def test_unmetered_lower_bound_flags_are_clear(self):
        rows = sample_rows()
        target = next(
            item
            for item in rows
            if item["task"] == "t2" and item["rep"] == 2 and item["arm"] == "scope"
        )
        target["metered"] = 2
        result = summarize(rows, draws=50, seed=11)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["counts"]["both"]["unmetered_requests"], 0)
        self.assertEqual(result["counts"]["scope"]["unmetered_requests"], 1)
        self.assertFalse(result["counts"]["both"]["observed_usd_lower_bound"])
        self.assertFalse(result["counts"]["both"]["observed_usd_per_pass_lower_bound"])
        self.assertTrue(result["counts"]["scope"]["observed_usd_lower_bound"])
        self.assertTrue(result["counts"]["scope"]["observed_usd_per_pass_lower_bound"])
        # Observed value is still reported, but flagged as a lower bound.
        self.assertAlmostEqual(result["counts"]["scope"]["observed_usd_per_pass"], 3.0)
        spend = result["observed_spend_per_pass"]
        self.assertTrue(spend["lower_bound"])
        self.assertFalse(spend["both_lower_bound"])
        self.assertTrue(spend["scope_lower_bound"])
        self.assertIn("lower bound", spend["reason"])
        lower = result["lower_bounds"]
        self.assertTrue(lower["any"])
        self.assertEqual(lower["arms"], ["scope"])
        self.assertEqual(lower["unmetered_requests"], {"both": 0, "scope": 1})
        self.assertTrue(lower["observed_usd"])
        self.assertTrue(lower["observed_spend_per_pass"])
        self.assertIn("lower bound", lower["reason"])

    def test_cli_positional_csv_extra_columns_and_no_writes(self):
        folder = self.fixture()
        rows = [dict(item, extra_note="ignored") for item in sample_rows()]
        path = write_csv(folder / "trials.csv", rows)
        before = sorted(item.name for item in folder.iterdir())
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main([str(path)])
        self.assertEqual(status, 0)
        self.assertEqual(err.getvalue(), "")
        result = json.loads(out.getvalue())
        self.assertEqual(result["seed"], 20261220)
        self.assertEqual(result["draws"], 10000)
        self.assertEqual(result["trials"], 12)
        self.assertEqual(result["comparison"]["p_sign_flip"], 0.5)
        after = sorted(item.name for item in folder.iterdir())
        self.assertEqual(before, after)
        loaded = load(path)
        self.assertEqual(len(loaded), 12)
        self.assertTrue(all("extra_note" not in item for item in loaded))

    def test_cli_reports_errors_without_stdout(self):
        folder = self.fixture()
        missing = folder / "missing.csv"
        bad = folder / "bad.csv"
        bad.write_text(HEADER + "\nt1,1,both,0,nan,1,1,2\n", encoding="utf-8")
        for argv in ([str(missing)], [str(bad)]):
            out = io.StringIO()
            err = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                status = main(argv)
            self.assertEqual(status, 2)
            self.assertEqual(out.getvalue(), "")
            self.assertTrue(err.getvalue().startswith("scope_stats: "))

    def test_duplicate_incomplete_and_malformed_designs_rejected(self):
        rows = sample_rows()
        duplicate = rows + [dict(rows[0])]
        with self.assertRaisesRegex(ValueError, "duplicate trial"):
            summarize(duplicate, draws=5)

        missing_row = rows[:-1]
        with self.assertRaisesRegex(ValueError, "incomplete paired design"):
            summarize(missing_row, draws=5)

        mismatch = rows + [
            row(
                task="t1",
                rep=3,
                arm=arm,
                passed=0,
                requests=2,
                metered=2,
            )
            for arm in ARMS
        ]
        with self.assertRaisesRegex(ValueError, "incomplete paired design"):
            summarize(mismatch, draws=5)

        one_arm = [item for item in rows if item["arm"] == "both"]
        with self.assertRaisesRegex(ValueError, "incomplete paired design"):
            summarize(one_arm, draws=5)

        with self.assertRaisesRegex(ValueError, "positive integer or label"):
            summarize(
                [dict(item, rep="0") for item in rows],
                draws=5,
            )

        folder = self.fixture()
        header_only = folder / "empty.csv"
        header_only.write_text(HEADER + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "no rows"):
            load(header_only)

        missing_column = folder / "missing-col.csv"
        missing_column.write_text(
            "task,rep,arm,passed,requests,tools,observed_usd\nt1,1,both,0,2,1,1\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "missing required columns"):
            load(missing_column)

        extra_fields = folder / "extra-fields.csv"
        extra_fields.write_text(
            HEADER + "\nt1,1,both,0,2,1,1,2,unexpected\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "extra fields"):
            load(extra_fields)

        duplicate_header = folder / "dup-header.csv"
        duplicate_header.write_text(
            HEADER + ",task\nt1,1,both,0,2,1,1,2,t1\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "duplicate columns"):
            load(duplicate_header)

    def test_bad_numbers_and_values_rejected(self):
        base = sample_rows()
        target_index = 0

        def with_change(**changes):
            rows = [dict(item) for item in base]
            rows[target_index].update(changes)
            return rows

        bad_cases = (
            (dict(passed=2), "must be 0 or 1"),
            (dict(passed="maybe"), "must be 0 or 1"),
            (dict(requests=-1), "must be a nonnegative integer"),
            (dict(requests=1.5), "must be a nonnegative integer"),
            (dict(requests="nan"), "must be a nonnegative integer"),
            (dict(requests="1_0"), "must be a nonnegative integer"),
            (dict(tools=-1), "must be a nonnegative integer"),
            (dict(tools="inf"), "must be a nonnegative integer"),
            (dict(tools=2.5), "must be a nonnegative integer"),
            (dict(observed_usd=-0.1), "must be a finite nonnegative number"),
            (dict(observed_usd=float("nan")), "must be a finite nonnegative number"),
            (dict(observed_usd="inf"), "must be a finite nonnegative number"),
            (dict(observed_usd="abc"), "must be a finite nonnegative number"),
            (dict(observed_usd=""), "must be a finite nonnegative number"),
            (dict(metered=-1), "must be a nonnegative integer"),
            (dict(metered="nan"), "must be a nonnegative integer"),
            (dict(metered=3, requests=2), "metered=3 exceeds requests=2"),
            (dict(arm="other"), "must be one of"),
            (dict(task=" "), "must be a nonempty string"),
            (dict(task=" t1"), "surrounding whitespace"),
        )
        for changes, message in bad_cases:
            with self.subTest(changes=changes):
                with self.assertRaisesRegex(ValueError, message):
                    summarize(with_change(**changes), draws=5)

        with self.assertRaises(ValueError):
            summarize([], draws=5)
        with self.assertRaises(ValueError):
            summarize([None], draws=5)
        with self.assertRaises(ValueError):
            summarize(base, draws=0)
        with self.assertRaises(ValueError):
            summarize(base, draws=True)
        with self.assertRaises(ValueError):
            summarize(base, seed=True)

        with self.assertRaises(ValueError):
            summarize(
                [dict(item, rep="1.5") for item in base],
                draws=5,
            )
        with self.assertRaises(ValueError):
            summarize(
                [dict(item, observed_usd=True) for item in base],
                draws=5,
            )


if __name__ == "__main__":
    unittest.main()
