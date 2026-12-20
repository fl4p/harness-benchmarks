"""Focused offline tests for countercheck_stats."""

import contextlib
import csv
import io
import json
import math
from pathlib import Path
import tempfile
import unittest

from countercheck_stats import (
    ARMS,
    COLUMNS,
    load,
    main,
    sign_test_p,
    summarize,
)

HEADER = ",".join(COLUMNS)


def row(
    task,
    arm,
    initial=0,
    flag=0,
    confirmed=0,
    direct=0,
    final=0,
    requests=2,
    tools=1,
    usd=2.0,
    unmetered=0,
):
    return {
        "task": task,
        "arm": arm,
        "initial": initial,
        "flag": flag,
        "confirmed": confirmed,
        "direct": direct,
        "final": final,
        "requests": requests,
        "tools": tools,
        "usd": usd,
        "unmetered": unmetered,
    }


def sample_rows():
    # Seven fixed patches: f1-f4 initially fail, p1-p3 initially pass.
    # Tuples are (flag, confirmed, direct, final).
    outcomes = {
        "f1": {
            "ordinary": (0, 0, 0, 0),
            "probe": (1, 1, 1, 1),
        },
        "f2": {
            "ordinary": (0, 0, 0, 0),
            "probe": (1, 1, 1, 1),
        },
        "f3": {
            "ordinary": (0, 0, 1, 1),
            "probe": (1, 1, 1, 0),
        },
        "f4": {
            "ordinary": (1, 0, 0, 0),
            "probe": (0, 0, 1, 1),
        },
        "p1": {
            "ordinary": (1, 0, 1, 1),
            "probe": (0, 0, 1, 1),
        },
        "p2": {
            "ordinary": (0, 0, 1, 1),
            "probe": (1, 1, 1, 1),
        },
        "p3": {
            "ordinary": (1, 1, 1, 1),
            "probe": (1, 0, 1, 1),
        },
    }
    initial = {"f1": 0, "f2": 0, "f3": 0, "f4": 0, "p1": 1, "p2": 1, "p3": 1}
    rows = []
    for task in outcomes:
        for arm in ARMS:
            flag, confirmed, direct, final = outcomes[task][arm]
            rows.append(
                row(
                    task=task,
                    arm=arm,
                    initial=initial[task],
                    flag=flag,
                    confirmed=confirmed,
                    direct=direct,
                    final=final,
                    requests=2 if arm == "ordinary" else 3,
                    tools=1 if arm == "ordinary" else 2,
                    usd=1.0 if arm == "ordinary" else 2.0,
                    unmetered=1 if (task, arm) == ("p1", "probe") else 0,
                )
            )
    return rows


def make_tmp(testcase):
    folder = tempfile.TemporaryDirectory()
    testcase.addCleanup(folder.cleanup)
    return Path(folder.name)


def write_csv(path, rows, columns=COLUMNS):
    with Path(path).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(columns),
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)
    return path


def run_cli(path):
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(path)])
    return code, out.getvalue(), err.getvalue()


class SignTestTest(unittest.TestCase):
    def test_known_exact_values(self):
        self.assertEqual(sign_test_p(0, 0), 1.0)
        self.assertEqual(sign_test_p(1, 0), 1.0)
        self.assertEqual(sign_test_p(2, 0), 0.5)
        self.assertEqual(sign_test_p(3, 0), 0.25)
        self.assertEqual(sign_test_p(3, 1), 0.625)
        self.assertEqual(sign_test_p(1, 4), 0.375)
        self.assertEqual(sign_test_p(5, 5), 1.0)
        self.assertEqual(sign_test_p(1, 1), 1.0)

    def test_rejects_invalid_counts(self):
        for gains, losses in (
            (-1, 0),
            (0, -1),
            (1.0, 0),
            (True, 0),
            ("1", 0),
        ):
            with self.assertRaises(ValueError):
                sign_test_p(gains, losses)


class SummarizeTest(unittest.TestCase):
    def test_arm_aggregates_and_empty_denominator_rates(self):
        result = summarize(sample_rows())
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["tasks"], 7)
        self.assertEqual(result["rows"], 14)
        self.assertEqual(result["arms"], ["ordinary", "probe"])
        self.assertEqual(result["control"], "ordinary")
        self.assertEqual(result["treatment"], "probe")

        ordinary = result["counts"]["ordinary"]
        self.assertEqual(ordinary["tasks"], 7)
        self.assertEqual(ordinary["failing_patches"], 4)
        self.assertEqual(ordinary["passing_patches"], 3)
        self.assertEqual(ordinary["flags_on_failing_patches"], 1)
        self.assertEqual(ordinary["false_alarms_on_passing_patches"], 2)
        self.assertEqual(ordinary["confirmed_on_failing_patches"], 0)
        self.assertEqual(ordinary["confirmed_on_passing_patches"], 1)
        self.assertEqual(ordinary["improvements"], 1)
        self.assertEqual(ordinary["regressions"], 0)
        self.assertEqual(ordinary["final_pass"], 4)
        self.assertEqual(ordinary["direct_pass"], 4)
        self.assertAlmostEqual(ordinary["flag_rate_on_failing_patches"], 0.25)
        self.assertAlmostEqual(ordinary["false_alarm_rate_on_passing_patches"], 2 / 3)
        self.assertAlmostEqual(ordinary["confirmed_rate_on_failing_patches"], 0.0)
        self.assertAlmostEqual(ordinary["confirmed_rate_on_passing_patches"], 1 / 3)
        self.assertAlmostEqual(ordinary["final_pass_rate"], 4 / 7)
        self.assertAlmostEqual(ordinary["direct_pass_rate"], 4 / 7)
        self.assertAlmostEqual(ordinary["spend_usd"], 7.0)
        self.assertAlmostEqual(ordinary["cost_per_final_pass_usd"], 7.0 / 4)
        self.assertTrue(ordinary["cost_per_final_pass_includes_failures"])
        self.assertEqual(ordinary["traffic"]["requests"], 14)
        self.assertEqual(ordinary["traffic"]["tools"], 7)
        self.assertEqual(ordinary["traffic"]["unmetered"], 0)
        self.assertAlmostEqual(ordinary["traffic"]["requests_per_final_pass"], 14 / 4)
        self.assertAlmostEqual(ordinary["traffic"]["tools_per_final_pass"], 7 / 4)
        self.assertFalse(ordinary["lower_bound"])
        self.assertFalse(ordinary["spend_lower_bound"])
        self.assertFalse(ordinary["cost_per_final_pass_lower_bound"])
        self.assertIsNone(ordinary["lower_bound_reason"])

        probe = result["counts"]["probe"]
        self.assertEqual(probe["failing_patches"], 4)
        self.assertEqual(probe["passing_patches"], 3)
        self.assertEqual(probe["flags_on_failing_patches"], 3)
        self.assertEqual(probe["false_alarms_on_passing_patches"], 2)
        self.assertEqual(probe["confirmed_on_failing_patches"], 3)
        self.assertEqual(probe["confirmed_on_passing_patches"], 1)
        self.assertEqual(probe["improvements"], 3)
        self.assertEqual(probe["regressions"], 0)
        self.assertEqual(probe["final_pass"], 6)
        self.assertEqual(probe["direct_pass"], 7)
        self.assertAlmostEqual(probe["flag_rate_on_failing_patches"], 0.75)
        self.assertAlmostEqual(probe["false_alarm_rate_on_passing_patches"], 2 / 3)
        self.assertAlmostEqual(probe["confirmed_rate_on_failing_patches"], 0.75)
        self.assertAlmostEqual(probe["confirmed_rate_on_passing_patches"], 1 / 3)
        self.assertAlmostEqual(probe["final_pass_rate"], 6 / 7)
        self.assertAlmostEqual(probe["direct_pass_rate"], 1.0)
        self.assertAlmostEqual(probe["spend_usd"], 14.0)
        self.assertAlmostEqual(probe["cost_per_final_pass_usd"], 14.0 / 6)
        self.assertEqual(probe["traffic"]["requests"], 21)
        self.assertEqual(probe["traffic"]["tools"], 14)
        self.assertEqual(probe["traffic"]["unmetered"], 1)
        self.assertAlmostEqual(probe["traffic"]["requests_per_final_pass"], 21 / 6)
        self.assertAlmostEqual(probe["traffic"]["tools_per_final_pass"], 14 / 6)
        self.assertTrue(probe["lower_bound"])
        self.assertTrue(probe["spend_lower_bound"])
        self.assertTrue(probe["cost_per_final_pass_lower_bound"])
        self.assertIn("Unmetered", probe["lower_bound_reason"])

        lower = result["lower_bounds"]
        self.assertTrue(lower["any"])
        self.assertEqual(lower["arms"], ["probe"])
        self.assertEqual(lower["unmetered_requests"], {"ordinary": 0, "probe": 1})
        self.assertTrue(lower["spend"])
        self.assertTrue(lower["cost_per_final_pass"])
        self.assertIn("Unmetered", lower["reason"])

    def test_paired_comparisons_gains_losses_and_p_values(self):
        comparisons = summarize(sample_rows())["comparisons"]

        flag_fail = comparisons["flag_on_failures"]
        self.assertEqual(flag_fail["eligible"], 4)
        self.assertEqual(flag_fail["gains"], 3)
        self.assertEqual(flag_fail["losses"], 1)
        self.assertEqual(flag_fail["ties"], 0)
        self.assertEqual(flag_fail["discordant"], 4)
        self.assertEqual(flag_fail["p_value"], 0.625)
        self.assertEqual(flag_fail["method"], "exact two-sided paired sign test")

        flag_pass = comparisons["flag_on_passes"]
        self.assertEqual(flag_pass["eligible"], 3)
        self.assertEqual(flag_pass["gains"], 1)
        self.assertEqual(flag_pass["losses"], 1)
        self.assertEqual(flag_pass["ties"], 1)
        self.assertEqual(flag_pass["p_value"], 1.0)
        self.assertEqual(flag_pass["direction"], "lower_is_better")

        confirmed = comparisons["confirmed_on_failures"]
        self.assertEqual(confirmed["eligible"], 4)
        self.assertEqual(confirmed["gains"], 3)
        self.assertEqual(confirmed["losses"], 0)
        self.assertEqual(confirmed["ties"], 1)
        self.assertEqual(confirmed["p_value"], 0.25)

        final = comparisons["final"]
        self.assertEqual(final["eligible"], 7)
        self.assertEqual(final["gains"], 3)
        self.assertEqual(final["losses"], 1)
        self.assertEqual(final["ties"], 3)
        self.assertEqual(final["p_value"], 0.625)

        direct = comparisons["direct"]
        self.assertEqual(direct["eligible"], 7)
        self.assertEqual(direct["gains"], 3)
        self.assertEqual(direct["losses"], 0)
        self.assertEqual(direct["ties"], 4)
        self.assertEqual(direct["p_value"], 0.25)

    def test_rates_and_cost_are_null_when_denominators_are_empty(self):
        rows = [
            row("only-pass", "ordinary", initial=1, direct=1, final=0),
            row("only-pass", "probe", initial=1, direct=1, final=0),
        ]
        result = summarize(rows)
        for arm in ARMS:
            counts = result["counts"][arm]
            self.assertEqual(counts["failing_patches"], 0)
            self.assertEqual(counts["passing_patches"], 1)
            self.assertIsNone(counts["flag_rate_on_failing_patches"])
            self.assertIsNone(counts["confirmed_rate_on_failing_patches"])
            self.assertEqual(counts["false_alarm_rate_on_passing_patches"], 0.0)
            self.assertEqual(counts["confirmed_rate_on_passing_patches"], 0.0)
            self.assertIsNone(counts["cost_per_final_pass_usd"])
            self.assertIsNone(counts["traffic"]["requests_per_final_pass"])
            self.assertIsNone(counts["traffic"]["tools_per_final_pass"])
            self.assertEqual(counts["regressions"], 1)
        self.assertEqual(result["comparisons"]["flag_on_failures"]["p_value"], 1.0)
        self.assertEqual(result["comparisons"]["flag_on_passes"]["p_value"], 1.0)

        rows = [
            row("only-fail", "ordinary", initial=0, direct=1, final=1),
            row("only-fail", "probe", initial=0, direct=1, final=1),
        ]
        result = summarize(rows)
        for arm in ARMS:
            counts = result["counts"][arm]
            self.assertEqual(counts["failing_patches"], 1)
            self.assertEqual(counts["passing_patches"], 0)
            self.assertEqual(counts["flag_rate_on_failing_patches"], 0.0)
            self.assertEqual(counts["confirmed_rate_on_failing_patches"], 0.0)
            self.assertIsNone(counts["false_alarm_rate_on_passing_patches"])
            self.assertIsNone(counts["confirmed_rate_on_passing_patches"])

    def test_input_order_does_not_change_report(self):
        rows = sample_rows()
        first = summarize(rows)
        second = summarize(list(reversed(rows)))
        self.assertEqual(first, second)
        json.dumps(first, allow_nan=False)

    def test_cli_reads_source_csv_without_caching(self):
        folder = make_tmp(self)
        path = folder / "countercheck.csv"
        rows = sample_rows()
        write_csv(path, rows)
        code, out, err = run_cli(path)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        first = json.loads(out)
        self.assertAlmostEqual(first["counts"]["probe"]["spend_usd"], 14.0)
        self.assertEqual(first["tasks"], 7)

        # Edit the source CSV in place and confirm the next run reflects it.
        for item in rows:
            if item["task"] == "f1" and item["arm"] == "probe":
                item["usd"] = 5.0
        write_csv(path, rows)
        code, out, err = run_cli(path)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        second = json.loads(out)
        self.assertAlmostEqual(second["counts"]["probe"]["spend_usd"], 17.0)
        self.assertNotEqual(first, second)

    def test_cli_error_cases_exit_nonzero_without_json(self):
        folder = make_tmp(self)
        missing = folder / "missing.csv"
        code, out, err = run_cli(missing)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("countercheck_stats:", err)

        bad = folder / "bad.csv"
        rows = sample_rows()[:-1]  # incomplete pair
        write_csv(bad, rows)
        code, out, err = run_cli(bad)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("incomplete pair", err)

        bad_bool = folder / "bad-bool.csv"
        rows = sample_rows()
        rows[0]["initial"] = 2
        write_csv(bad_bool, rows)
        code, out, err = run_cli(bad_bool)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("0 or 1", err)


class ValidationTest(unittest.TestCase):
    def assert_bad_rows(self, rows, message=None):
        with self.assertRaises(ValueError) as caught:
            summarize(rows)
        if message is not None:
            self.assertIn(message, str(caught.exception))

    def test_csv_accepts_reordered_columns(self):
        folder = make_tmp(self)
        path = folder / "reordered.csv"
        rows = sample_rows()
        write_csv(path, rows, columns=tuple(reversed(COLUMNS)))
        loaded = load(path)
        self.assertEqual(len(loaded), 14)
        self.assertEqual(summarize(loaded), summarize(rows))

    def test_rejects_missing_invalid_and_incomplete_rows(self):
        rows = sample_rows()
        missing = rows[0].copy()
        del missing["usd"]
        self.assert_bad_rows([missing], "missing keys")

        self.assert_bad_rows(rows + [rows[0].copy()], "duplicate row")
        self.assert_bad_rows(rows[:-1], "incomplete pair")

        inconsistent = [item.copy() for item in rows]
        inconsistent[0]["initial"] = 1 - inconsistent[0]["initial"]
        self.assert_bad_rows(inconsistent, "inconsistent initials")

        impossible = [item.copy() for item in rows]
        impossible[0]["unmetered"] = impossible[0]["requests"] + 1
        self.assert_bad_rows(impossible, "impossible counts")

        invalid_pass = [item.copy() for item in rows]
        invalid_pass[0].update(final=1, direct=0)
        self.assert_bad_rows(invalid_pass, "Full pass requires direct pass")

        confirmed_no_flag = [item.copy() for item in rows]
        confirmed_no_flag[0]["flag"] = 0
        confirmed_no_flag[0]["confirmed"] = 1
        self.assert_bad_rows(confirmed_no_flag, "confirmed check requires flag")

        for field, value in (
            ("initial", 2),
            ("flag", -1),
            ("confirmed", "1"),
            ("direct", None),
            ("final", 0.0),
        ):
            broken = [item.copy() for item in rows]
            broken[0][field] = value
            self.assert_bad_rows(broken, "0 or 1")

        for field, value in (
            ("requests", -1),
            ("tools", 1.5),
            ("unmetered", True),
        ):
            broken = [item.copy() for item in rows]
            broken[0][field] = value
            self.assert_bad_rows(broken, "nonnegative integer")

        for value in (-0.1, math.nan, math.inf, "1.0"):
            broken = [item.copy() for item in rows]
            broken[0]["usd"] = value
            self.assert_bad_rows(broken, "finite nonnegative number")

        unknown_arm = [item.copy() for item in rows]
        unknown_arm[0]["arm"] = "control"
        self.assert_bad_rows(unknown_arm, "must be one of")

        blank_task = [item.copy() for item in rows]
        blank_task[0]["task"] = "  "
        self.assert_bad_rows(blank_task, "nonempty")

        self.assert_bad_rows([], "nonempty list")

    def test_rejects_malformed_csv_files(self):
        folder = make_tmp(self)
        cases = {
            "empty": "",
            "header-only": HEADER + "\n",
            "missing-column": ",".join(COLUMNS[:-1]) + "\n",
            "extra-column": HEADER + ",extra\n",
            "duplicate-header": HEADER + "," + COLUMNS[0] + "\n",
            "bad-row-width": HEADER + "\n" + "t1,ordinary\n",
            "bad-arm": HEADER + "\nt1,control,0,0,0,0,0,1,1,1.0,0\n",
            "bad-bool": HEADER + "\nt1,ordinary,true,0,0,0,0,1,1,1.0,0\n",
            "bad-int": HEADER + "\nt1,ordinary,0,0,0,0,0,-1,1,1.0,0\n",
            "bad-usd": HEADER + "\nt1,ordinary,0,0,0,0,0,1,1,nan,0\n",
            "bad-task": HEADER + "\n,ordinary,0,0,0,0,0,1,1,1.0,0\n",
        }
        for name, text in cases.items():
            path = folder / f"{name}.csv"
            path.write_text(text, encoding="utf-8")
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    load(path)

        path = folder / "latin1.csv"
        path.write_bytes(b"\xff\xfe")
        with self.assertRaises(ValueError):
            load(path)


if __name__ == "__main__":
    unittest.main()
