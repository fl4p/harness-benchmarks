import json
import math
import unittest

from repair_memory_stats import ARMS, REQUIRED_KEYS, summarize


def _row(
    task,
    repeat,
    arm,
    passed,
    usd,
    worker_usd,
    seconds,
    tools,
    input_tokens,
    output_tokens,
):
    return {
        "task": task,
        "repeat": repeat,
        "arm": arm,
        "passed": passed,
        "usd": usd,
        "worker_usd": worker_usd,
        "seconds": seconds,
        "tools": tools,
        "input": input_tokens,
        "output": output_tokens,
    }


def _tiny_rows():
    return [
        _row("A", 1, "none", True, 2.0, 1.0, 10.0, 1, 100, 10),
        _row("A", 1, "parent", True, 4.0, 2.0, 12.0, 2, 110, 20),
        _row("A", 1, "hybrid", True, 3.0, 1.5, 11.0, 1, 105, 15),
        _row("A", 2, "none", False, 6.0, 2.0, 20.0, 3, 200, 30),
        _row("A", 2, "parent", True, 2.0, 1.0, 8.0, 1, 90, 10),
        _row("A", 2, "hybrid", False, 5.0, 2.5, 25.0, 2, 190, 25),
        _row("B", 1, "none", True, 1.0, 0.5, 5.0, 0, 50, 5),
        _row("B", 1, "parent", True, 3.0, 1.5, 9.0, 1, 70, 15),
        _row("B", 1, "hybrid", True, 2.0, 1.0, 7.0, 1, 60, 10),
        _row("B", 2, "none", True, 3.0, 1.5, 15.0, 2, 150, 20),
        _row("B", 2, "parent", False, 5.0, 2.0, 21.0, 3, 180, 35),
        _row("B", 2, "hybrid", True, 4.0, 2.0, 16.0, 2, 160, 25),
    ]


def _valid_rows(tasks=("A",), repeats=(1, 2)):
    rows = []
    for task in tasks:
        for repeat in repeats:
            for arm_index, arm in enumerate(ARMS):
                rows.append(
                    _row(
                        task,
                        repeat,
                        arm,
                        repeat == 1,
                        1.0 + arm_index,
                        0.5 + arm_index,
                        2.0,
                        1,
                        10,
                        4,
                    )
                )
    return rows


class RepairMemoryStatsTests(unittest.TestCase):
    def assert_bad(self, rows, **kwargs):
        options = {"draws": 10, "seed": 1}
        options.update(kwargs)
        with self.assertRaises(ValueError):
            summarize(rows, **options)

    def test_tiny_example_hand_checked(self):
        rows = _tiny_rows()
        result = summarize(rows, draws=500, seed=1214)
        self.assertEqual(
            result["design"],
            {"issues": 2, "repeats": 2, "trials_per_arm": 4},
        )

        expected_arms = {
            "none": {
                "cost_per_verified_fix": 12.0 / 3.0,
                "worker_cost_per_verified_fix": 5.0 / 3.0,
                "seconds_per_fix": 50.0 / 3.0,
                "mean_input": 125.0,
                "mean_output": 16.25,
                "mean_tools": 1.5,
            },
            "parent": {
                "cost_per_verified_fix": 14.0 / 3.0,
                "worker_cost_per_verified_fix": 13.0 / 6.0,
                "seconds_per_fix": 50.0 / 3.0,
                "mean_input": 112.5,
                "mean_output": 20.0,
                "mean_tools": 1.75,
            },
            "hybrid": {
                "cost_per_verified_fix": 14.0 / 3.0,
                "worker_cost_per_verified_fix": 7.0 / 3.0,
                "seconds_per_fix": 59.0 / 3.0,
                "mean_input": 128.75,
                "mean_output": 18.75,
                "mean_tools": 1.5,
            },
        }
        for arm, expected in expected_arms.items():
            got = result["arms"][arm]
            self.assertEqual(got["n"], 4)
            self.assertEqual(got["successes"], 3)
            self.assertAlmostEqual(got["pass_rate"], 0.75)
            for key, value in expected.items():
                self.assertAlmostEqual(got[key], value)
            for reason_key in (
                "cost_per_verified_fix_reason",
                "worker_cost_per_verified_fix_reason",
                "seconds_per_fix_reason",
            ):
                self.assertIsNone(got[reason_key])

        expected_contrasts = {
            "none->parent": (
                14.0 / 12.0 - 1.0,
                {
                    "left_pass_right_fail": 1,
                    "right_pass_left_fail": 1,
                },
                [-0.5, 0.5],
            ),
            "none->hybrid": (
                14.0 / 12.0 - 1.0,
                {
                    "left_pass_right_fail": 0,
                    "right_pass_left_fail": 0,
                },
                [0.0, 0.0],
            ),
            "parent->hybrid": (
                0.0,
                {
                    "left_pass_right_fail": 1,
                    "right_pass_left_fail": 1,
                },
                [-0.5, 0.5],
            ),
        }
        for name, (ratio, discordant, pass_ci) in expected_contrasts.items():
            contrast = result["contrasts"][name]
            cost = contrast["cost_per_verified_fix"]
            passes = contrast["pass_rate"]
            self.assertAlmostEqual(cost["ratio_minus_1"], ratio)
            self.assertEqual(cost["bootstrap_valid_draws"], 500)
            self.assertIsNone(cost["reason"])
            self.assertIsNone(cost["ci_reason"])
            low, high = cost["ci95"]
            self.assertLessEqual(low, ratio)
            self.assertGreaterEqual(high, ratio)
            self.assertTrue(math.isfinite(cost["p_raw"]))
            self.assertTrue(0.0 < cost["p_raw"] <= 1.0)
            self.assertAlmostEqual(passes["difference"], 0.0)
            self.assertEqual(passes["ci95"], pass_ci)
            self.assertEqual(passes["discordant"], discordant)

        # With two issues, every permutation is at least as extreme as the
        # observed cross-product statistic (6, 6, and 0 respectively), so p=1.
        for contrast in result["contrasts"].values():
            cost = contrast["cost_per_verified_fix"]
            self.assertEqual(cost["p_raw"], 1.0)
            self.assertEqual(cost["p_holm"], 1.0)

        # JSON-safe, deterministic, and independent of input row order.
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertEqual(result, summarize(rows, draws=500, seed=1214))
        self.assertEqual(result, summarize(list(reversed(rows)), draws=500, seed=1214))

    def test_missing_prices_are_null_with_reasons(self):
        rows = _valid_rows()
        for row in rows:
            row["passed"] = True
            if row["arm"] == "parent" and row["repeat"] == 1:
                row["usd"] = None
            if row["arm"] == "hybrid" and row["repeat"] == 2:
                row["worker_usd"] = None

        result = summarize(rows, draws=200, seed=5)
        parent = result["arms"]["parent"]
        hybrid = result["arms"]["hybrid"]
        self.assertIsNone(parent["cost_per_verified_fix"])
        self.assertEqual(parent["cost_per_verified_fix_reason"], "missing_price")
        self.assertAlmostEqual(parent["worker_cost_per_verified_fix"], 1.5)
        self.assertAlmostEqual(hybrid["cost_per_verified_fix"], 3.0)
        self.assertIsNone(hybrid["worker_cost_per_verified_fix"])
        self.assertEqual(hybrid["worker_cost_per_verified_fix_reason"], "missing_price")

        not_parent = result["contrasts"]["none->parent"]["cost_per_verified_fix"]
        not_hybrid = result["contrasts"]["none->hybrid"]["cost_per_verified_fix"]
        parent_hybrid = result["contrasts"]["parent->hybrid"]["cost_per_verified_fix"]
        for cost in (not_parent, parent_hybrid):
            self.assertIsNone(cost["ratio_minus_1"])
            self.assertIsNone(cost["ci95"])
            self.assertIsNone(cost["p_raw"])
            self.assertIsNone(cost["p_holm"])
            self.assertEqual(cost["reason"], "missing_price")
            self.assertEqual(cost["ci_reason"], "missing_price")
            self.assertEqual(cost["bootstrap_valid_draws"], 0)

        self.assertAlmostEqual(not_hybrid["ratio_minus_1"], 2.0)
        self.assertIsNotNone(not_hybrid["p_raw"])
        # Only one contrast is testable, but Holm uses the prespecified family of 3.
        self.assertAlmostEqual(
            not_hybrid["p_holm"], min(1.0, 3.0 * not_hybrid["p_raw"])
        )
        for contrast in result["contrasts"].values():
            self.assertEqual(contrast["pass_rate"]["ci95"], [0.0, 0.0])
            self.assertEqual(contrast["pass_rate"]["difference"], 0.0)

    def test_no_passes_and_zero_left_cost_do_not_divide_by_zero(self):
        rows = _valid_rows()
        for row in rows:
            row["passed"] = False
        result = summarize(rows, draws=50, seed=2)
        for arm in ARMS:
            stats = result["arms"][arm]
            self.assertEqual(stats["successes"], 0)
            self.assertIsNone(stats["cost_per_verified_fix"])
            self.assertEqual(stats["cost_per_verified_fix_reason"], "no_passes")
            self.assertIsNone(stats["worker_cost_per_verified_fix"])
            self.assertIsNone(stats["seconds_per_fix"])
            self.assertEqual(stats["seconds_per_fix_reason"], "no_passes")
            self.assertIsNotNone(stats["mean_input"])
        for contrast in result["contrasts"].values():
            cost = contrast["cost_per_verified_fix"]
            self.assertIsNone(cost["ratio_minus_1"])
            self.assertIsNone(cost["ci95"])
            self.assertIsNone(cost["p_raw"])
            self.assertIsNone(cost["p_holm"])
            self.assertEqual(cost["reason"], "no_passes")
            self.assertEqual(
                contrast["pass_rate"]["discordant"],
                {
                    "left_pass_right_fail": 0,
                    "right_pass_left_fail": 0,
                },
            )
            self.assertEqual(contrast["pass_rate"]["ci95"], [0.0, 0.0])

        rows = _valid_rows(repeats=(1,))
        for row in rows:
            row["passed"] = True
            row["usd"] = {"none": 0.0, "parent": 1.0, "hybrid": 2.0}[row["arm"]]
        result = summarize(rows, draws=20, seed=3)
        self.assertEqual(result["arms"]["none"]["cost_per_verified_fix"], 0.0)
        for name in ("none->parent", "none->hybrid"):
            cost = result["contrasts"][name]["cost_per_verified_fix"]
            self.assertIsNone(cost["ratio_minus_1"])
            self.assertIsNone(cost["ci95"])
            self.assertIsNone(cost["p_raw"])
            self.assertEqual(cost["reason"], "zero_left_cost")
            self.assertEqual(cost["ci_reason"], "zero_left_cost")
        available = result["contrasts"]["parent->hybrid"]["cost_per_verified_fix"]
        self.assertAlmostEqual(available["ratio_minus_1"], 1.0)
        self.assertEqual(available["p_raw"], 1.0)

    def test_holm_adjustment_uses_three_contrast_family(self):
        rows = []
        costs = {"none": 1.0, "parent": 2.0, "hybrid": 3.0}
        for issue in range(20):
            task = f"T{issue:02d}"
            for arm in ARMS:
                rows.append(
                    _row(
                        task,
                        1,
                        arm,
                        True,
                        costs[arm],
                        costs[arm] / 2.0,
                        1.0,
                        0,
                        1,
                        1,
                    )
                )
        result = summarize(rows, draws=200, seed=1214)
        names = list(result["contrasts"])
        raw = [
            result["contrasts"][name]["cost_per_verified_fix"]["p_raw"]
            for name in names
        ]
        self.assertTrue(all(0.0 < p < 0.05 for p in raw), raw)
        ordered = sorted((p, index) for index, p in enumerate(raw))
        expected = [None] * len(raw)
        running = 0.0
        for rank, (p, index) in enumerate(ordered):
            running = max(running, min(1.0, p * (len(raw) - rank)))
            expected[index] = running
        for name, wanted in zip(names, expected):
            got = result["contrasts"][name]["cost_per_verified_fix"]
            self.assertAlmostEqual(got["p_holm"], wanted)
            self.assertGreaterEqual(got["p_holm"], got["p_raw"])

    def test_invalid_input(self):
        for bad in (None, (), "rows", 3):
            self.assert_bad(bad)
        self.assert_bad([])

        rows = _valid_rows()
        rows[0] = "not a dict"
        self.assert_bad(rows)

        for key in sorted(REQUIRED_KEYS):
            rows = _valid_rows()
            del rows[0][key]
            self.assert_bad(rows)

        bad_values = [
            ("task", ""),
            ("task", " "),
            ("task", 1),
            ("task", None),
            ("repeat", 0),
            ("repeat", -1),
            ("repeat", True),
            ("repeat", 1.0),
            ("repeat", "1"),
            ("arm", "control"),
            ("arm", None),
            ("arm", 1),
            ("passed", 1),
            ("passed", "yes"),
            ("passed", None),
            ("usd", -0.01),
            ("usd", math.nan),
            ("usd", math.inf),
            ("usd", "1"),
            ("usd", True),
            ("worker_usd", -0.01),
            ("worker_usd", math.nan),
            ("worker_usd", math.inf),
            ("worker_usd", "1"),
            ("seconds", None),
            ("seconds", -1.0),
            ("seconds", math.inf),
            ("seconds", "1"),
            ("seconds", False),
        ]
        for field in ("tools", "input", "output"):
            bad_values.extend(
                [
                    (field, -1),
                    (field, True),
                    (field, 1.0),
                    (field, "1"),
                    (field, None),
                ]
            )
        for field, value in bad_values:
            rows = _valid_rows()
            rows[0][field] = value
            with self.subTest(field=field, value=value):
                self.assert_bad(rows)

        rows = _valid_rows()
        rows.append(dict(rows[0]))
        self.assert_bad(rows)

        rows = _valid_rows()
        rows.pop(0)
        self.assert_bad(rows)

        rows = _valid_rows(tasks=("A", "B"))
        rows = [row for row in rows if not (row["task"] == "B" and row["repeat"] == 2)]
        self.assert_bad(rows)

        rows = _valid_rows()
        rows = [row for row in rows if row["repeat"] != 1]
        self.assert_bad(rows)

        for draws in (0, -1, True, 1.5, "10", None):
            with self.subTest(draws=draws):
                self.assert_bad(_valid_rows(), draws=draws)
        for seed in (True, 1.5, "1", None):
            with self.subTest(seed=seed):
                self.assert_bad(_valid_rows(), seed=seed)


if __name__ == "__main__":
    unittest.main()
