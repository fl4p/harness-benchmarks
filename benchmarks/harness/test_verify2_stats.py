import json
import math
import time
import unittest

from verify2_stats import summarize


def make_rows(outcomes, policies=("base", "alt"), usd=None, seconds=None,
              tools=None):
    """Build rows from {task: (base_tuple, alt_tuple)}.

    Each arm tuple is (verified, accepted, usd, seconds, tools).
    """
    rows = []
    for task, pair in outcomes.items():
        for policy, values in zip(policies, pair):
            verified, accepted, cost, secs, calls = values
            rows.append(
                {
                    "task": task,
                    "policy": policy,
                    "verified": verified,
                    "accepted": accepted,
                    "usd": cost,
                    "seconds": secs,
                    "tools": calls,
                }
            )
    return rows


class SummarizeTest(unittest.TestCase):
    def test_known_totals_false_accepts_and_comparison(self):
        outcomes = {
            "t1": ((True, True, 1.0, 10.0, 2), (True, True, 0.5, 5.0, 1)),
            "t2": ((True, True, 2.0, 20.0, 3), (False, True, 1.0, 8.0, 2)),
            "t3": ((False, True, 3.0, 30.0, 4), (True, True, 1.5, 9.0, 2)),
            "t4": ((False, False, 4.0, 40.0, 5), (False, False, 2.0, 12.0, 3)),
        }
        rows = make_rows(outcomes)
        # Unrelated policy is ignored even with malformed metrics.
        rows.append(
            {
                "task": "t1",
                "policy": "other",
                "verified": "bad",
                "accepted": None,
                "usd": -1,
                "seconds": float("nan"),
                "tools": -5,
            }
        )
        result = summarize(rows, "base", "alt", draws=100)
        json.dumps(result, allow_nan=False)

        self.assertEqual(result["n"], 4)
        self.assertEqual(result["seed"], 191230)
        self.assertEqual(result["draws"], 100)

        base = result["arms"]["base"]
        self.assertEqual(base["n"], 4)
        self.assertEqual(base["passed"], 2)
        self.assertAlmostEqual(base["pass_rate"], 0.5)
        self.assertEqual(base["accepted"], 3)
        self.assertEqual(base["false_accepts"], 1)
        self.assertAlmostEqual(
            base["false_accept_fraction_among_accepted"], 1 / 3
        )
        self.assertAlmostEqual(base["usd"], 10.0)
        self.assertAlmostEqual(base["usd_per_verified_repair"], 5.0)
        self.assertIsNone(base["usd_per_verified_repair_reason"])
        self.assertAlmostEqual(base["seconds"], 100.0)
        self.assertAlmostEqual(base["seconds_per_verified_repair"], 50.0)
        self.assertEqual(base["tools"], 14)
        self.assertAlmostEqual(base["mean_tools"], 3.5)

        alt = result["arms"]["alt"]
        self.assertEqual(alt["passed"], 2)
        self.assertAlmostEqual(alt["pass_rate"], 0.5)
        self.assertEqual(alt["accepted"], 3)
        self.assertEqual(alt["false_accepts"], 1)
        self.assertAlmostEqual(
            alt["false_accept_fraction_among_accepted"], 1 / 3
        )
        self.assertAlmostEqual(alt["usd"], 5.0)
        self.assertAlmostEqual(alt["usd_per_verified_repair"], 2.5)
        self.assertAlmostEqual(alt["seconds"], 34.0)
        self.assertAlmostEqual(alt["seconds_per_verified_repair"], 17.0)
        self.assertEqual(alt["tools"], 8)

        pass_rate = result["comparison"]["pass_rate"]
        self.assertAlmostEqual(pass_rate["difference"], 0.0)
        self.assertAlmostEqual(pass_rate["difference_pp"], 0.0)
        self.assertEqual(
            pass_rate["discordant"],
            {"baseline_only": 1, "alternative_only": 1, "total": 2},
        )
        self.assertAlmostEqual(
            pass_rate["sign_test"]["p_value_two_sided"], 1.0
        )

        usd = result["comparison"]["usd_per_verified_repair"]
        self.assertAlmostEqual(usd["ratio"], 0.5)
        self.assertAlmostEqual(usd["relative_change"], -0.5)
        self.assertAlmostEqual(usd["pct_change"], -50.0)
        self.assertEqual(usd["bootstrap_valid_draws"] + usd["bootstrap_undefined_draws"], 100)
        self.assertIsNone(usd["reason"])
        usd_ci = usd["relative_change_ci95"]
        self.assertEqual(len(usd_ci), 2)
        self.assertLessEqual(usd_ci[0], usd["relative_change"])
        self.assertLessEqual(usd["relative_change"], usd_ci[1])
        self.assertAlmostEqual(usd["pct_change_ci95"][0], 100.0 * usd_ci[0])
        self.assertAlmostEqual(usd["pct_change_ci95"][1], 100.0 * usd_ci[1])

        secs = result["comparison"]["seconds_per_verified_repair"]
        expected = 17.0 / 50.0 - 1.0
        self.assertAlmostEqual(secs["relative_change"], expected)
        secs_ci = secs["relative_change_ci95"]
        self.assertEqual(len(secs_ci), 2)
        self.assertLessEqual(secs_ci[0], expected)
        self.assertLessEqual(expected, secs_ci[1])
        self.assertEqual(
            secs["bootstrap_valid_draws"]
            + secs["bootstrap_undefined_draws"],
            100,
        )

    def test_constant_ratio_bootstrap_interval_is_point(self):
        outcomes = {
            "t1": ((True, True, 2.0, 20.0, 1), (True, True, 1.0, 10.0, 1)),
            "t2": ((True, True, 4.0, 40.0, 1), (True, True, 2.0, 20.0, 1)),
        }
        result = summarize(make_rows(outcomes), "base", "alt", draws=50)
        usd = result["comparison"]["usd_per_verified_repair"]
        self.assertEqual(usd["bootstrap_valid_draws"], 50)
        self.assertEqual(usd["bootstrap_undefined_draws"], 0)
        self.assertEqual(usd["relative_change_ci95"], [-0.5, -0.5])
        secs = result["comparison"]["seconds_per_verified_repair"]
        self.assertEqual(secs["relative_change_ci95"], [-0.5, -0.5])

    def test_sign_test_known_small_case(self):
        outcomes = {
            "t1": ((True, True, 1.0, 1.0, 1), (False, True, 1.0, 1.0, 1)),
            "t2": ((True, True, 1.0, 1.0, 1), (False, True, 1.0, 1.0, 1)),
            "t3": ((True, True, 1.0, 1.0, 1), (False, True, 1.0, 1.0, 1)),
            "t4": ((False, False, 1.0, 1.0, 1), (True, True, 1.0, 1.0, 1)),
            "t5": ((True, True, 1.0, 1.0, 1), (True, True, 1.0, 1.0, 1)),
        }
        result = summarize(make_rows(outcomes), "base", "alt", draws=20)
        pass_rate = result["comparison"]["pass_rate"]
        self.assertEqual(
            pass_rate["discordant"],
            {"baseline_only": 3, "alternative_only": 1, "total": 4},
        )
        # Two-sided exact binomial for k=1, n=4: 2*(C(4,0)+C(4,1))/16 = 10/16.
        self.assertAlmostEqual(
            pass_rate["sign_test"]["p_value_two_sided"], 10 / 16
        )
        self.assertAlmostEqual(pass_rate["difference"], 0.4 - 0.8)
        self.assertAlmostEqual(pass_rate["difference_pp"], -40.0)

    def test_deterministic_seeded_and_order_invariant(self):
        outcomes = {}
        for index in range(6):
            task = f"task-{index}"
            outcomes[task] = (
                (index % 2 == 0, True, 1.0 + index, 10.0 + index, index),
                (index % 3 != 0, True, 0.5 + index / 2, 5.0 + index / 2, 1),
            )
        rows = make_rows(outcomes)
        first = summarize(rows, "base", "alt", draws=200, seed=7)
        second = summarize(list(reversed(rows)), "base", "alt", draws=200, seed=7)
        other = summarize(rows, "base", "alt", draws=200, seed=8)
        self.assertEqual(first, second)
        self.assertNotEqual(
            first["comparison"]["usd_per_verified_repair"][
                "relative_change_ci95"
            ],
            other["comparison"]["usd_per_verified_repair"][
                "relative_change_ci95"
            ],
        )
        ci = first["comparison"]["usd_per_verified_repair"][
            "relative_change_ci95"
        ]
        self.assertEqual(len(ci), 2)
        self.assertLessEqual(ci[0], ci[1])
        self.assertTrue(all(math.isfinite(value) for value in ci))

    def test_zero_verified_repairs_undefined_ratios_and_draws(self):
        outcomes = {
            "t1": ((False, True, 1.0, 2.0, 1), (False, True, 1.0, 2.0, 1)),
            "t2": ((False, False, 2.0, 3.0, 1), (False, False, 2.0, 3.0, 1)),
        }
        result = summarize(make_rows(outcomes), "base", "alt", draws=30)
        json.dumps(result, allow_nan=False)
        for arm in ("base", "alt"):
            summary = result["arms"][arm]
            self.assertEqual(summary["passed"], 0)
            self.assertIsNone(summary["usd_per_verified_repair"])
            self.assertEqual(
                summary["usd_per_verified_repair_reason"],
                "no_verified_repairs",
            )
            self.assertIsNone(summary["seconds_per_verified_repair"])
            self.assertEqual(summary["false_accepts"], 1)
            self.assertAlmostEqual(
                summary["false_accept_fraction_among_accepted"], 1.0
            )
        for key in ("usd_per_verified_repair", "seconds_per_verified_repair"):
            comparison = result["comparison"][key]
            self.assertIsNone(comparison["ratio"])
            self.assertIsNone(comparison["relative_change"])
            self.assertIsNone(comparison["pct_change"])
            self.assertIsNone(comparison["relative_change_ci95"])
            self.assertIsNone(comparison["pct_change_ci95"])
            self.assertIsNotNone(comparison["reason"])
            self.assertEqual(comparison["bootstrap_valid_draws"], 0)
            self.assertEqual(comparison["bootstrap_undefined_draws"], 30)

    def test_zero_baseline_cost_and_partial_bootstrap_undefined(self):
        outcomes = {
            "t1": ((True, True, 0.0, 1.0, 1), (True, True, 1.0, 2.0, 1)),
            "t2": ((True, True, 0.0, 1.0, 1), (False, False, 1.0, 2.0, 1)),
        }
        result = summarize(make_rows(outcomes), "base", "alt", draws=40)
        usd = result["comparison"]["usd_per_verified_repair"]
        self.assertEqual(usd["baseline"], 0.0)
        self.assertIsNone(usd["ratio"])
        self.assertIsNone(usd["relative_change"])
        self.assertEqual(usd["reason"], "zero_baseline_per_verified_repair")
        self.assertEqual(usd["bootstrap_valid_draws"], 0)
        self.assertEqual(usd["bootstrap_undefined_draws"], 40)

        # Seconds are defined at the point estimate, but some resamples omit
        # the only alternative verified task and have zero alternative passes.
        secs = result["comparison"]["seconds_per_verified_repair"]
        self.assertIsNotNone(secs["relative_change"])
        self.assertGreater(secs["bootstrap_undefined_draws"], 0)
        self.assertEqual(
            secs["bootstrap_valid_draws"] + secs["bootstrap_undefined_draws"],
            40,
        )

    def test_no_accepted_rows_gives_none_false_accept_fraction(self):
        outcomes = {
            "t1": ((False, False, 1.0, 1.0, 0), (False, False, 1.0, 1.0, 0))
        }
        result = summarize(make_rows(outcomes), "base", "alt", draws=5)
        for arm in ("base", "alt"):
            self.assertIsNone(
                result["arms"][arm]["false_accept_fraction_among_accepted"]
            )

    def test_known_bad_inputs_rejected(self):
        outcomes = {
            "t1": ((True, True, 1.0, 1.0, 1), (True, True, 1.0, 1.0, 1)),
            "t2": ((False, False, 2.0, 2.0, 2), (True, True, 2.0, 2.0, 2)),
        }
        rows = make_rows(outcomes)

        with self.assertRaises(ValueError):
            summarize([], "base", "alt")
        with self.assertRaises(ValueError):
            summarize(rows, "", "alt")
        with self.assertRaises(ValueError):
            summarize(rows, "base", "base")
        with self.assertRaises(ValueError):
            summarize(rows, "missing", "alt")
        with self.assertRaises(ValueError):
            summarize(rows[:-1], "base", "alt")  # missing t2 alt pair
        with self.assertRaises(ValueError):
            summarize(rows + [dict(rows[0])], "base", "alt")  # duplicate
        bad_row = [dict(row) for row in rows]
        bad_row[0] = "not a dict"
        with self.assertRaises(ValueError):
            summarize(bad_row, "base", "alt")

        field_cases = (
            (0, "task", ""),
            (0, "policy", ""),
            (0, "verified", 1),
            (0, "verified", None),
            (0, "accepted", 0),
            (0, "accepted", "yes"),
            (0, "usd", None),
            (0, "usd", True),
            (0, "usd", -0.1),
            (0, "usd", float("nan")),
            (0, "usd", float("inf")),
            (0, "seconds", None),
            (0, "seconds", True),
            (0, "seconds", -1.0),
            (0, "seconds", float("-inf")),
            (0, "tools", None),
            (0, "tools", True),
            (0, "tools", 1.0),
            (0, "tools", -1),
        )
        for index, field, value in field_cases:
            bad = [dict(row) for row in rows]
            bad[index][field] = value
            with self.subTest(index=index, field=field, value=value):
                with self.assertRaises(ValueError):
                    summarize(bad, "base", "alt", draws=5)

        missing_key = [dict(row) for row in rows]
        del missing_key[0]["seconds"]
        with self.assertRaises(ValueError):
            summarize(missing_key, "base", "alt", draws=5)

        for draws in (0, -1, True, 1.0):
            with self.subTest(draws=draws):
                with self.assertRaises(ValueError):
                    summarize(rows, "base", "alt", draws=draws)
        for seed in (True, 1.0, "seed"):
            with self.subTest(seed=seed):
                with self.assertRaises(ValueError):
                    summarize(rows, "base", "alt", draws=5, seed=seed)

    def test_100_pair_example_timing(self):
        outcomes = {}
        for index in range(100):
            baseline = (
                index % 3 != 0,
                index % 5 != 0,
                0.02 + (index % 7) * 0.003,
                30.0 + (index % 11) * 4.0,
                5 + index % 9,
            )
            alternative = (
                index % 4 != 0,
                index % 6 != 0,
                0.015 + (index % 5) * 0.002,
                25.0 + (index % 13) * 3.0,
                4 + index % 7,
            )
            outcomes[f"task-{index:03d}"] = (baseline, alternative)
        rows = make_rows(outcomes)
        started = time.perf_counter()
        result = summarize(rows, "base", "alt")
        elapsed = time.perf_counter() - started
        json.dumps(result, allow_nan=False)
        print(f"\n100-pair default summarize elapsed: {elapsed:.3f}s")
        self.assertEqual(result["n"], 100)
        self.assertEqual(result["draws"], 10000)
        self.assertLess(elapsed, 60.0)
        self.assertEqual(
            result["comparison"]["usd_per_verified_repair"][
                "bootstrap_valid_draws"
            ]
            + result["comparison"]["usd_per_verified_repair"][
                "bootstrap_undefined_draws"
            ],
            10000,
        )


if __name__ == "__main__":
    unittest.main()
