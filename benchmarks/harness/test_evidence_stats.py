import contextlib
import io
import json
import math
from pathlib import Path
import tempfile
import unittest

from evidence_stats import (
    ARMS,
    DRAWS,
    SEED,
    load,
    main,
    mcnemar_exact,
    summarize,
)

TASKS = [f"issue-{index}" for index in range(6)]
PASSES = {
    "both": [1, 1, 1, 0, 0, 0],
    "evidence": [1, 1, 1, 1, 1, 1],
    "review": [0, 1, 1, 1, 1, 1],
}
REQUESTS = {"both": 2, "evidence": 3, "review": 4}
TOOLS = {"both": 1, "evidence": 2, "review": 3}
USD = {"both": 0.5, "evidence": 1.0, "review": 2.0}


def make_rows():
    rows = []
    for index, task in enumerate(TASKS):
        for arm in ARMS:
            rows.append(
                {
                    "task": task,
                    "arm": arm,
                    "passed": PASSES[arm][index],
                    "requests": REQUESTS[arm],
                    "tools": TOOLS[arm],
                    "usd": USD[arm],
                }
            )
    return rows


def write_csv(path, rows, header="task,arm,passed,requests,tools,usd"):
    lines = [header]
    for row in rows:
        lines.append(
            ",".join(str(row[column]) for column in header.split(","))
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class SummarizeTest(unittest.TestCase):
    def test_happy_path_totals_differences_and_tests(self):
        result = summarize(make_rows())
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["seed"], SEED)
        self.assertEqual(result["draws"], DRAWS)
        self.assertEqual(result["tasks"], 6)

        expected = {
            "both": (3, 12, 6, 3.0, 4.0, 2.0, 1.0),
            "evidence": (6, 18, 12, 6.0, 3.0, 2.0, 1.0),
            "review": (5, 24, 18, 12.0, 4.8, 3.6, 2.4),
        }
        for arm, values in expected.items():
            total = result["totals"][arm]
            passes, requests, tools, usd, req_pass, tool_pass, cost_pass = values
            self.assertEqual(total["tasks"], 6)
            self.assertEqual(total["passes"], passes)
            self.assertAlmostEqual(total["accuracy"], passes / 6)
            self.assertAlmostEqual(total["accuracy_pct"], 100 * passes / 6)
            self.assertEqual(total["requests"], requests)
            self.assertEqual(total["tools"], tools)
            self.assertAlmostEqual(total["usd"], usd)
            self.assertAlmostEqual(total["requests_per_pass"], req_pass)
            self.assertAlmostEqual(total["tools_per_pass"], tool_pass)
            self.assertAlmostEqual(total["cost_per_pass"], cost_pass)
            self.assertIsNone(total["per_pass_reason"])

        comparisons = result["comparisons"]
        evidence = comparisons["evidence_vs_both"]
        self.assertEqual(evidence["arm"], "evidence")
        self.assertEqual(evidence["baseline"], "both")
        self.assertAlmostEqual(evidence["accuracy_diff_pp"], 50.0)
        self.assertEqual(evidence["gains"], 3)
        self.assertEqual(evidence["losses"], 0)
        self.assertAlmostEqual(evidence["mcnemar_p"], 0.25)
        ci = evidence["accuracy_diff_pp_ci95"]
        self.assertEqual(len(ci), 2)
        self.assertTrue(all(math.isfinite(value) for value in ci))
        self.assertLessEqual(ci[0], 50.0)
        self.assertLessEqual(50.0, ci[1])

        review = comparisons["review_vs_both"]
        self.assertAlmostEqual(review["accuracy_diff_pp"], 100.0 / 3.0)
        self.assertEqual(review["gains"], 3)
        self.assertEqual(review["losses"], 1)
        self.assertAlmostEqual(review["mcnemar_p"], 0.625)
        ci = review["accuracy_diff_pp_ci95"]
        self.assertEqual(len(ci), 2)
        self.assertTrue(all(math.isfinite(value) for value in ci))
        self.assertLessEqual(ci[0], 100.0 / 3.0)
        self.assertLessEqual(100.0 / 3.0, ci[1])

    def test_bootstrap_is_deterministic_and_order_invariant(self):
        rows = make_rows()
        first = summarize(rows)
        second = summarize(rows)
        third = summarize(list(reversed(rows)))
        self.assertEqual(first, second)
        self.assertEqual(first, third)

    def test_uniform_differences_give_exact_bootstrap_interval(self):
        rows = make_rows()
        for row in rows:
            if row["arm"] == "evidence":
                row["passed"] = 1
            elif row["arm"] == "both":
                row["passed"] = 0
            else:
                row["passed"] = 0
        result = summarize(rows, draws=50)
        self.assertEqual(
            result["comparisons"]["evidence_vs_both"][
                "accuracy_diff_pp_ci95"
            ],
            [100.0, 100.0],
        )
        self.assertEqual(
            result["comparisons"]["review_vs_both"]["accuracy_diff_pp_ci95"],
            [0.0, 0.0],
        )

    def test_zero_passes_are_explicit(self):
        rows = make_rows()
        for row in rows:
            if row["arm"] == "both":
                row["passed"] = 0
        result = summarize(rows, draws=20)
        total = result["totals"]["both"]
        self.assertEqual(total["passes"], 0)
        self.assertIsNone(total["requests_per_pass"])
        self.assertIsNone(total["tools_per_pass"])
        self.assertIsNone(total["cost_per_pass"])
        self.assertEqual(total["per_pass_reason"], "no_passes")

    def test_exact_mcnemar_known_values(self):
        self.assertEqual(mcnemar_exact(0, 0), 1.0)
        self.assertEqual(mcnemar_exact(1, 0), 1.0)
        self.assertEqual(mcnemar_exact(3, 0), 0.25)
        self.assertEqual(mcnemar_exact(3, 1), 0.625)
        self.assertEqual(mcnemar_exact(5, 5), 1.0)

    def test_incomplete_duplicate_malformed_and_nonfinite_rows_rejected(self):
        rows = make_rows()
        with self.assertRaises(ValueError):
            summarize([])
        with self.assertRaises(ValueError):
            summarize(rows[:-1], draws=10)
        with self.assertRaises(ValueError):
            summarize(rows + [dict(rows[0])], draws=10)
        with self.assertRaises(ValueError):
            summarize(rows[1:], draws=10)
        with self.assertRaises(ValueError):
            summarize(rows, draws=0)
        with self.assertRaises(ValueError):
            summarize(rows, draws=True)

        bad_fields = (
            ("task", ""),
            ("task", 3),
            ("arm", "other"),
            ("passed", 2),
            ("passed", True),
            ("passed", "1"),
            ("requests", -1),
            ("requests", 1.5),
            ("tools", -1),
            ("tools", None),
            ("usd", -0.1),
            ("usd", float("nan")),
            ("usd", float("inf")),
            ("usd", float("-inf")),
        )
        for field, value in bad_fields:
            bad = [dict(row) for row in rows]
            bad[0][field] = value
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    summarize(bad, draws=10)

        missing_key = [dict(row) for row in rows]
        del missing_key[0]["usd"]
        with self.assertRaises(ValueError):
            summarize(missing_key, draws=10)

        overflow = [dict(row) for row in rows]
        for index, row in enumerate(overflow):
            if row["arm"] == "both":
                row["usd"] = 1e308
        with self.assertRaises(ValueError):
            summarize(overflow, draws=10)

    def test_load_and_cli_reject_bad_csv_and_emit_json(self):
        rows = make_rows()
        with tempfile.TemporaryDirectory() as directory:
            good = Path(directory) / "good.csv"
            write_csv(good, rows)
            loaded = load(good)
            self.assertEqual(len(loaded), 18)
            self.assertEqual(loaded[0]["passed"], 1)

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main([str(good)]), 0)
            parsed = json.loads(output.getvalue())
            self.assertEqual(parsed["tasks"], 6)

            bad_header = Path(directory) / "header.csv"
            write_csv(bad_header, rows, "task,arm,passed,requests,tools")
            with self.assertRaises(ValueError):
                load(bad_header)

            duplicate = Path(directory) / "duplicate.csv"
            write_csv(duplicate, rows + [rows[0]])
            with self.assertRaises(ValueError):
                load(duplicate)

            for line in (
                "isnan",
                "inf",
                "-inf",
                "abc",
            ):
                bad_usd = Path(directory) / "usd.csv"
                bad_lines = ["task,arm,passed,requests,tools,usd"]
                for index, row in enumerate(rows):
                    usd = line if index == 0 else row["usd"]
                    bad_lines.append(
                        f"{row['task']},{row['arm']},{row['passed']},"
                        f"{row['requests']},{row['tools']},{usd}"
                    )
                bad_usd.write_text(
                    "\n".join(bad_lines) + "\n", encoding="utf-8"
                )
                with self.subTest(usd=line):
                    with self.assertRaises(ValueError):
                        load(bad_usd)

            bad_passed = Path(directory) / "passed.csv"
            bad_lines = ["task,arm,passed,requests,tools,usd"]
            for index, row in enumerate(rows):
                passed = "2" if index == 0 else row["passed"]
                bad_lines.append(
                    f"{row['task']},{row['arm']},{passed},"
                    f"{row['requests']},{row['tools']},{row['usd']}"
                )
            bad_passed.write_text(
                "\n".join(bad_lines) + "\n", encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                load(bad_passed)

            extra_fields = Path(directory) / "fields.csv"
            extra_fields.write_text(
                "task,arm,passed,requests,tools,usd,extra\n"
                "issue-0,both,1,1,1,1\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load(extra_fields)

            bad_cli = io.StringIO()
            with contextlib.redirect_stderr(bad_cli):
                self.assertEqual(main([str(bad_passed)]), 2)
            self.assertIn("evidence_stats:", bad_cli.getvalue())


if __name__ == "__main__":
    unittest.main()
