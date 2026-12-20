import json
import math
import unittest

from focus_stats import compare


def row(task, arm, passed, usd, seconds, tools=1, output=1, reasoning=1, uncached=1):
    return {
        "task": task,
        "arm": arm,
        "passed": passed,
        "usd": usd,
        "seconds": seconds,
        "tools": tools,
        "output": output,
        "reasoning": reasoning,
        "uncached": uncached,
    }


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.rows = [
            row("t1", "a", False, 2.0, 4.0, 1, 1, 2, 0),
            row("t2", "a", True, 4.0, 8.0, 2, 2, 4, 2),
            row("t3", "a", True, 6.0, 12.0, 3, 3, 6, 4),
            row("t4", "a", False, 8.0, 16.0, 4, 4, 8, 6),
            row("t1", "b", True, 4.0, 8.0, 2, 2, 4, 1),
            row("t2", "b", True, 8.0, 16.0, 4, 4, 8, 4),
            row("t3", "b", False, 12.0, 24.0, 6, 6, 12, 8),
            row("t4", "b", False, 16.0, 32.0, 8, 8, 16, 12),
            row("ignored", "c", True, 1.0, 1.0, 0, 0, 0, 0),
        ]

    def test_numerical_paired_example(self):
        result = compare(self.rows, "a", "b", draws=200, seed=1218)
        self.assertEqual(result["n"], 4)
        self.assertEqual(result["wins"], 1)
        self.assertEqual(result["losses"], 1)
        self.assertEqual(result["p_exact"], 1.0)
        self.assertAlmostEqual(result["delta_pp"], 0.0)
        self.assertEqual(len(result["delta_pp_ci"]), 2)
        self.assertTrue(all(math.isfinite(x) for x in result["delta_pp_ci"]))
        self.assertLessEqual(result["delta_pp_ci"][0], result["delta_pp_ci"][1])

        ratios = result["ratios"]
        self.assertEqual(
            set(ratios),
            {
                "usd_per_pass",
                "seconds_per_pass",
                "tools",
                "output",
                "reasoning",
                "uncached",
                "usd",
                "seconds",
            },
        )
        expected = {
            "usd_per_pass": 2.0,
            "seconds_per_pass": 2.0,
            "tools": 2.0,
            "output": 2.0,
            "reasoning": 2.0,
            "uncached": 25.0 / 12.0,
            "usd": 2.0,
            "seconds": 2.0,
        }
        for key, value in expected.items():
            entry = ratios[key]
            self.assertEqual(set(entry), {"ratio", "ci", "undefined"})
            self.assertAlmostEqual(entry["ratio"], value)
            self.assertEqual(len(entry["ci"]), 2)
            self.assertTrue(all(math.isfinite(x) for x in entry["ci"]))
            self.assertLessEqual(entry["ci"][0], entry["ci"][1])
            if key in ("usd_per_pass", "seconds_per_pass", "uncached"):
                # Some resamples have no pass in either arm or zero uncached.
                self.assertGreater(entry["undefined"], 0)
                self.assertLess(entry["undefined"], 200)
            else:
                self.assertEqual(entry["undefined"], 0)
                # Every task's totals scale by the same factor.
                self.assertAlmostEqual(entry["ci"][0], value)
                self.assertAlmostEqual(entry["ci"][1], value)
        json.dumps(result, allow_nan=False)

    def test_sign_test_and_delta_exact(self):
        rows = []
        for i in range(4):
            rows.append(row(f"t{i}", "a", False, 1.0, 1.0))
            rows.append(row(f"t{i}", "b", True, 1.0, 1.0))
        result = compare(rows, "a", "b", draws=50, seed=7)
        self.assertEqual(result["wins"], 4)
        self.assertEqual(result["losses"], 0)
        # Two-sided exact sign test: 2 * P[X <= 0] for Binomial(4, 0.5).
        self.assertEqual(result["p_exact"], 0.125)
        self.assertAlmostEqual(result["delta_pp"], 100.0)
        self.assertIsNone(result["ratios"]["usd_per_pass"]["ratio"])
        self.assertAlmostEqual(result["ratios"]["usd"]["ratio"], 1.0)

    def test_zero_pass_counts_and_zero_totals(self):
        rows = []
        for i in range(3):
            rows.append(row(f"t{i}", "a", False, 2.0, 4.0, 0, 1, 0, 0))
            rows.append(row(f"t{i}", "b", True, 4.0, 8.0, 2, 2, 3, 5))
        result = compare(rows, "a", "b", draws=120, seed=3)
        self.assertEqual(result["wins"], 3)
        self.assertEqual(result["losses"], 0)
        self.assertEqual(result["p_exact"], 0.25)
        self.assertAlmostEqual(result["delta_pp"], 100.0)
        self.assertAlmostEqual(result["delta_pp_ci"][0], 100.0)
        self.assertAlmostEqual(result["delta_pp_ci"][1], 100.0)

        ratios = result["ratios"]
        for key in ("usd_per_pass", "seconds_per_pass"):
            self.assertIsNone(ratios[key]["ratio"])
            self.assertIsNone(ratios[key]["ci"])
            self.assertEqual(ratios[key]["undefined"], 120)
        for key in ("tools", "reasoning", "uncached"):
            self.assertIsNone(ratios[key]["ratio"])
            self.assertIsNone(ratios[key]["ci"])
            self.assertEqual(ratios[key]["undefined"], 120)
        # Totals with nonzero denominator stay defined.
        self.assertAlmostEqual(ratios["usd"]["ratio"], 2.0)
        self.assertAlmostEqual(ratios["seconds"]["ratio"], 2.0)
        self.assertEqual(ratios["output"]["undefined"], 0)
        self.assertAlmostEqual(ratios["output"]["ratio"], 2.0)
        json.dumps(result, allow_nan=False)

    def test_permutation_invariance(self):
        base = compare(self.rows, "a", "b", draws=150, seed=55)
        reversed_rows = list(reversed(self.rows))
        shuffled = compare(reversed_rows, "a", "b", draws=150, seed=55)
        swapped_arms = compare(
            [
                dict(r, arm="b" if r["arm"] == "a" else "a")
                for r in reversed_rows
                if r["arm"] in ("a", "b")
            ],
            "b",
            "a",
            draws=150,
            seed=55,
        )
        self.assertEqual(base, shuffled)
        # Swapping rows and arm labels reproduces the same comparison.
        self.assertEqual(base, swapped_arms)

        # Reordering only one arm's rows must not change results either.
        arm_a = [r for r in self.rows if r["arm"] == "a"]
        arm_b = [r for r in self.rows if r["arm"] == "b"]
        mixed = list(reversed(arm_a)) + [self.rows[-1]] + list(reversed(arm_b))
        self.assertEqual(
            base,
            compare(mixed, "a", "b", draws=150, seed=55),
        )

    def test_missing_pairs_duplicates_and_shape(self):
        with self.assertRaises(ValueError):
            compare(self.rows[:-3], "a", "b")
        with self.assertRaises(ValueError):
            compare(
                [row("t1", "a", True, 1.0, 1.0)],
                "a",
                "b",
            )
        two_tasks_missing_pair = [
            row("t1", "a", True, 1.0, 1.0),
            row("t2", "a", True, 1.0, 1.0),
            row("t1", "b", True, 1.0, 1.0),
        ]
        with self.assertRaises(ValueError):
            compare(two_tasks_missing_pair, "a", "b")

        duplicate = self.rows + [row("t1", "a", False, 2.0, 4.0)]
        with self.assertRaises(ValueError):
            compare(duplicate, "a", "b")

        with self.assertRaises(ValueError):
            compare(self.rows, "a", "a")
        with self.assertRaises(TypeError):
            compare(self.rows, "a", 2)
        with self.assertRaises(TypeError):
            compare(self.rows, "a", "b", draws=1.5)
        with self.assertRaises(ValueError):
            compare(self.rows, "a", "b", draws=0)
        with self.assertRaises(TypeError):
            compare(self.rows, "a", "b", seed=True)
        with self.assertRaises(TypeError):
            compare("not a list", "a", "b")
        with self.assertRaises(TypeError):
            compare([None], "a", "b")

    def test_invalid_values(self):
        def bad(**changes):
            rows = [dict(r) for r in self.rows]
            target = next(r for r in rows if r["arm"] == "a" and r["task"] == "t1")
            target.update(changes)
            return rows

        cases = [
            {"passed": 1},
            {"passed": None},
            {"usd": 0.0},
            {"usd": -1.0},
            {"usd": float("nan")},
            {"usd": float("inf")},
            {"usd": True},
            {"usd": "2.0"},
            {"seconds": 0.0},
            {"seconds": -2.0},
            {"seconds": float("inf")},
            {"tools": -1},
            {"tools": 1.0},
            {"tools": False},
            {"output": -1},
            {"reasoning": 1.5},
            {"uncached": -2},
            {"uncached": True},
            {"task": 3},
            {"task": "   "},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                with self.assertRaises((TypeError, ValueError)):
                    compare(bad(**changes), "a", "b", draws=10)

        missing = [dict(r) for r in self.rows]
        del missing[0]["usd"]
        with self.assertRaises(ValueError):
            compare(missing, "a", "b", draws=10)

        missing_arm = [dict(r) for r in self.rows]
        del missing_arm[0]["arm"]
        with self.assertRaises(ValueError):
            compare(missing_arm, "a", "b", draws=10)

        bad_arm = [dict(r) for r in self.rows]
        bad_arm[0]["arm"] = 4
        with self.assertRaises(TypeError):
            compare(bad_arm, "a", "b", draws=10)

    def test_more_than_two_tasks_and_arm_matching(self):
        rows = [
            row("t1", "a", True, 1.0, 2.0, 1, 1, 1, 1),
            row("t1", "b", False, 2.0, 4.0, 2, 2, 2, 2),
            row("t2", "a", False, 3.0, 6.0, 3, 3, 3, 3),
            row("t2", "b", True, 6.0, 12.0, 6, 6, 6, 6),
        ]
        result = compare(rows, "a", "b", draws=25, seed=1)
        self.assertEqual(result["n"], 2)
        self.assertEqual(result["wins"], 1)
        self.assertEqual(result["losses"], 1)
        self.assertAlmostEqual(result["delta_pp"], 0.0)


if __name__ == "__main__":
    unittest.main()
