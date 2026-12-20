import json
import math
import unittest

from cross_stats import ARMS, summarize

TASKS = [f"task-{index:02d}" for index in range(36)]
COSTS = {
    "pi-pi": 1.0,
    "pi-compact": 2.0,
    "fh-pi": 2.0,
    "fh-compact": 2.0,
}
PASSED = {
    "pi-pi": lambda task, rep: True,
    "pi-compact": lambda task, rep: True,
    "fh-pi": lambda task, rep: rep == 1 or (rep == 2 and task < 18),
    "fh-compact": lambda task, rep: rep == 1,
}


def make_rows(**overrides):
    costs = {**COSTS, **overrides.get("costs", {})}
    passed = {**PASSED, **overrides.get("passed", {})}
    seconds = overrides.get("seconds", 10.0)
    requests = overrides.get("requests", 2)
    tools = overrides.get("tools", 3)
    rows = []
    for task_index, task in enumerate(TASKS):
        for arm in ARMS:
            for rep in (1, 2, 3):
                rule = passed[arm]
                rows.append(
                    {
                        "task": task,
                        "arm": arm,
                        "rep": rep,
                        "passed": rule(task_index, rep)
                        if callable(rule)
                        else rule,
                        "estimated_usd": costs[arm],
                        "seconds": seconds,
                        "requests": requests,
                        "tools": tools,
                        "status": "completed",
                        "worker_s": seconds,
                    }
                )
    return rows


class SummarizeTest(unittest.TestCase):
    def test_known_arm_totals_and_effects(self):
        result = summarize(make_rows(), draws=200)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["seed"], 20261218)
        self.assertEqual(result["design"]["tasks"], 36)
        self.assertEqual(result["design"]["total_trials"], 432)

        arms = result["arms"]
        expected = {
            "pi-pi": (108, 108.0, 1.0, 1.0),
            "pi-compact": (108, 216.0, 2.0, 1.0),
            "fh-pi": (54, 216.0, 4.0, 0.5),
            "fh-compact": (36, 216.0, 6.0, 1.0 / 3.0),
        }
        for arm, (passes, cost, per_repair, pass_rate) in expected.items():
            summary = arms[arm]
            self.assertEqual(summary["n"], 108)
            self.assertEqual(summary["passes"], passes)
            self.assertAlmostEqual(summary["pass_rate"], pass_rate)
            self.assertAlmostEqual(summary["estimated_usd"], cost)
            self.assertAlmostEqual(
                summary["usd_per_verified_repair"], per_repair
            )
            self.assertIsNone(summary["usd_per_verified_repair_reason"])
            self.assertAlmostEqual(summary["seconds"], 1080.0)
            self.assertAlmostEqual(summary["mean_seconds"], 10.0)
            self.assertAlmostEqual(summary["requests"], 216.0)
            self.assertAlmostEqual(summary["mean_requests"], 2.0)
            self.assertAlmostEqual(summary["tools"], 324.0)
            self.assertAlmostEqual(summary["mean_tools"], 3.0)

        comparisons = result["comparisons"]
        checks = {
            "prompt_effect_runtime_pi": ("pi-compact", "pi-pi", 0.5, -50.0, 0.0),
            "prompt_effect_runtime_fh": (
                "fh-compact",
                "fh-pi",
                2.0 / 3.0,
                100.0 * (2.0 / 3.0 - 1.0),
                100.0 / 6.0,
            ),
            "runtime_effect_prompt_pi": ("fh-pi", "pi-pi", 0.25, -75.0, 50.0),
            "runtime_effect_prompt_compact": (
                "fh-compact",
                "pi-compact",
                1.0 / 3.0,
                100.0 * (1.0 / 3.0 - 1.0),
                200.0 / 3.0,
            ),
        }
        for name, (left, right, ratio, pct, pp) in checks.items():
            comparison = comparisons[name]
            self.assertEqual(comparison["left"], left)
            self.assertEqual(comparison["right"], right)
            primary = comparison["usd_per_verified_repair"]
            self.assertAlmostEqual(primary["ratio"], ratio)
            self.assertAlmostEqual(primary["pct_change"], pct)
            self.assertIsNone(primary["reason"])
            self.assertEqual(primary["bootstrap_valid_draws"], 200)
            self.assertEqual(primary["bootstrap_undefined_draws"], 0)
            ci = primary["pct_change_ci95"]
            self.assertEqual(len(ci), 2)
            self.assertLessEqual(ci[0], pct)
            self.assertLessEqual(pct, ci[1])
            secondary = comparison["pass_rate"]
            self.assertAlmostEqual(
                secondary["difference_pp"], pp
            )
            pp_ci = secondary["difference_pp_ci95"]
            self.assertEqual(len(pp_ci), 2)
            self.assertLessEqual(pp_ci[0], pp)
            self.assertLessEqual(pp, pp_ci[1])

        self.assertEqual(
            comparisons["prompt_effect_runtime_pi"]["usd_per_verified_repair"][
                "pct_change_ci95"
            ],
            [-50.0, -50.0],
        )

        interaction = comparisons["interaction"]["usd_per_verified_repair"]
        self.assertAlmostEqual(interaction["ratio_of_ratios"], 0.75)
        self.assertAlmostEqual(interaction["pct_change"], -25.0)
        self.assertAlmostEqual(interaction["prompt_ratio_runtime_pi"], 0.5)
        self.assertAlmostEqual(interaction["prompt_ratio_runtime_fh"], 2.0 / 3.0)
        self.assertAlmostEqual(interaction["runtime_ratio_prompt_pi"], 0.25)
        self.assertAlmostEqual(
            interaction["runtime_ratio_prompt_compact"], 1.0 / 3.0
        )
        self.assertEqual(interaction["bootstrap_valid_draws"], 200)
        self.assertEqual(interaction["bootstrap_undefined_draws"], 0)
        inter_ci = interaction["pct_change_ci95"]
        self.assertTrue(all(math.isfinite(value) for value in inter_ci))

        pass_interaction = comparisons["interaction"]["pass_rate"]
        self.assertAlmostEqual(
            pass_interaction["prompt_difference_pp_runtime_pi"], 0.0
        )
        self.assertAlmostEqual(
            pass_interaction["prompt_difference_pp_runtime_fh"], 100.0 / 6.0
        )
        self.assertAlmostEqual(
            pass_interaction["runtime_difference_pp_prompt_pi"], 50.0
        )
        self.assertAlmostEqual(
            pass_interaction["runtime_difference_pp_prompt_compact"],
            200.0 / 3.0,
        )
        self.assertAlmostEqual(
            pass_interaction["difference_in_differences_pp"], -100.0 / 6.0
        )
        self.assertEqual(pass_interaction["bootstrap_valid_draws"], 200)
        self.assertEqual(pass_interaction["bootstrap_undefined_draws"], 0)

    def test_deterministic_and_order_invariant(self):
        rows = make_rows()
        first = summarize(rows, draws=100)
        second = summarize(rows, draws=100)
        third = summarize(list(reversed(rows)), draws=100)
        self.assertEqual(first, second)
        self.assertEqual(first, third)

    def test_incomplete_or_missing_data_rejected(self):
        rows = make_rows()
        with self.assertRaises(ValueError):
            summarize([])
        with self.assertRaises(ValueError):
            summarize(rows[:-1], draws=10)
        with self.assertRaises(ValueError):
            summarize(rows + [dict(rows[0])], draws=10)
        without_task = [row for row in rows if row["task"] != TASKS[0]]
        with self.assertRaises(ValueError):
            summarize(without_task, draws=10)

        for index, field, value in (
            (0, "arm", "pi"),
            (0, "rep", 4),
            (0, "passed", 1),
            (0, "task", ""),
            (0, "estimated_usd", None),
            (0, "estimated_usd", -1.0),
            (0, "estimated_usd", float("nan")),
            (0, "seconds", None),
            (0, "seconds", float("inf")),
            (0, "requests", None),
            (0, "requests", -1),
            (0, "tools", None),
            (0, "tools", -1),
        ):
            bad = [dict(row) for row in rows]
            bad[index][field] = value
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    summarize(bad, draws=10)

        missing_key = [dict(row) for row in rows]
        del missing_key[0]["seconds"]
        with self.assertRaises(ValueError):
            summarize(missing_key, draws=10)

        for draws in (0, -1, True, 1.0):
            with self.subTest(draws=draws):
                with self.assertRaises(ValueError):
                    summarize(rows, draws=draws)

    def test_zero_passes_are_explicit(self):
        rows = make_rows(passed={"pi-compact": False})
        result = summarize(rows, draws=50)
        json.dumps(result, allow_nan=False)
        arm = result["arms"]["pi-compact"]
        self.assertEqual(arm["passes"], 0)
        self.assertIsNone(arm["usd_per_verified_repair"])
        self.assertEqual(arm["usd_per_verified_repair_reason"], "no_passes")

        comparison = result["comparisons"]["prompt_effect_runtime_pi"][
            "usd_per_verified_repair"
        ]
        self.assertIsNone(comparison["ratio"])
        self.assertIsNone(comparison["pct_change"])
        self.assertIsNone(comparison["pct_change_ci95"])
        self.assertIsNotNone(comparison["reason"])
        self.assertEqual(comparison["bootstrap_valid_draws"], 0)
        self.assertEqual(comparison["bootstrap_undefined_draws"], 50)

        interaction = result["comparisons"]["interaction"][
            "usd_per_verified_repair"
        ]
        self.assertIsNone(interaction["ratio_of_ratios"])
        self.assertIsNotNone(interaction["reason"])
        self.assertEqual(interaction["bootstrap_undefined_draws"], 50)


if __name__ == "__main__":
    unittest.main()
