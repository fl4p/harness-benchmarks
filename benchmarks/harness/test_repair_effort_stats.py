import json
import math
import unittest

from repair_effort_stats import compare, exact_p


def record(task, passed, estimated_usd, seconds):
    return {
        "task": task,
        "passed": passed,
        "estimated_usd": estimated_usd,
        "seconds": seconds,
    }


class ExactPTest(unittest.TestCase):
    def test_known_two_sided_values(self):
        self.assertEqual(exact_p(0, 0), 1.0)
        self.assertEqual(exact_p(0, 2), 0.5)
        self.assertEqual(exact_p(1, 5), 0.21875)
        self.assertEqual(exact_p(1, 9), 22.0 / 1024.0)
        self.assertEqual(exact_p(10, 0), 2.0 / 1024.0)
        self.assertEqual(exact_p(2, 2), 1.0)

    def test_symmetric(self):
        for wins, losses in ((0, 3), (2, 7), (10, 4), (0, 0)):
            self.assertEqual(exact_p(wins, losses), exact_p(losses, wins))

    def test_rejects_invalid_counts(self):
        with self.assertRaises(TypeError):
            exact_p(1.0, 2)
        with self.assertRaises(TypeError):
            exact_p(True, 2)
        with self.assertRaises(ValueError):
            exact_p(-1, 2)
        with self.assertRaises(ValueError):
            exact_p(2, -1)


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.a = [
            record("t1", True, 2.0, 1.0),
            record("t2", False, 4.0, 2.0),
            record("t3", True, 3.0, 3.0),
            record("t4", False, 1.0, 4.0),
        ]
        self.b = [
            record("t1", True, 6.0, 2.0),
            record("t2", True, 9.0, 4.0),
            record("t3", True, 12.0, 6.0),
            record("t4", False, 3.0, 8.0),
        ]

    def test_point_statistics_and_intervals(self):
        result = compare(self.a, self.b, seed=123, draws=400)
        self.assertEqual(result["wins"], 1)
        self.assertEqual(result["losses"], 0)
        self.assertEqual(result["p_exact"], 1.0)
        self.assertAlmostEqual(result["delta_pp"], 25.0)
        self.assertAlmostEqual(result["usd_per_pass_ratio"], 2.0)
        self.assertAlmostEqual(result["median_seconds_ratio"], 2.0)
        self.assertGreater(result["undefined_draws"], 0)
        self.assertLess(result["undefined_draws"], 400)

        for key in (
            "delta_pp_ci",
            "usd_per_pass_ratio_ci",
            "median_seconds_ratio_ci",
        ):
            ci = result[key]
            self.assertIsInstance(ci, list)
            self.assertEqual(len(ci), 2)
            self.assertTrue(all(math.isfinite(x) for x in ci))
            self.assertLessEqual(ci[0], ci[1])

        json.dumps(result, allow_nan=False)

    def test_deterministic_and_order_invariant(self):
        r1 = compare(self.a, self.b, seed=99, draws=150)
        r2 = compare(self.a, self.b, seed=99, draws=150)
        r3 = compare(list(reversed(self.a)), list(reversed(self.b)), seed=99, draws=150)
        self.assertEqual(r1, r2)
        self.assertEqual(r1, r3)

    def test_zero_passes_all_resamples_undefined(self):
        a = [
            record("t1", False, 1.0, 1.0),
            record("t2", False, 2.0, 2.0),
        ]
        b = [
            record("t1", True, 2.0, 2.0),
            record("t2", False, 4.0, 4.0),
        ]
        result = compare(a, b, seed=7, draws=100)
        self.assertIsNone(result["usd_per_pass_ratio"])
        self.assertIsNone(result["usd_per_pass_ratio_ci"])
        self.assertEqual(result["undefined_draws"], 100)
        self.assertEqual(result["wins"], 1)
        self.assertEqual(result["losses"], 0)
        json.dumps(result, allow_nan=False)

    def test_partial_undefined_resamples_serialize(self):
        a = [
            record("t1", True, 1.0, 1.0),
            record("t2", False, 2.0, 2.0),
            record("t3", False, 3.0, 3.0),
        ]
        b = [
            record("t1", True, 2.0, 2.0),
            record("t2", False, 4.0, 4.0),
            record("t3", False, 6.0, 6.0),
        ]
        result = compare(a, b, seed=11, draws=500)
        self.assertAlmostEqual(result["usd_per_pass_ratio"], 2.0)
        self.assertGreater(result["undefined_draws"], 0)
        self.assertLess(result["undefined_draws"], 500)
        ci = result["usd_per_pass_ratio_ci"]
        self.assertIsNotNone(ci)
        self.assertTrue(all(math.isfinite(x) for x in ci))
        json.dumps(result, allow_nan=False)

    def test_body_changes_are_losses_and_negative_delta(self):
        a = [record("t1", True, 1.0, 2.0), record("t2", True, 1.0, 2.0)]
        b = [record("t1", False, 1.0, 1.0), record("t2", True, 1.0, 1.0)]
        result = compare(a, b, seed=1, draws=50)
        self.assertEqual(result["wins"], 0)
        self.assertEqual(result["losses"], 1)
        self.assertAlmostEqual(result["delta_pp"], -50.0)
        self.assertAlmostEqual(result["median_seconds_ratio"], 0.5)

    def test_validation(self):
        with self.assertRaises(TypeError):
            compare("not-a-list", self.b)
        with self.assertRaises(ValueError):
            compare(self.a[:1], self.b[:1])
        with self.assertRaises(ValueError):
            compare(self.a, self.b[:-1])
        duplicate = self.a + [record("t1", False, 1.0, 1.0)]
        with self.assertRaises(ValueError):
            compare(duplicate, self.b)
        with self.assertRaises(ValueError):
            bad = [dict(r) for r in self.a]
            del bad[0]["seconds"]
            compare(bad, self.b)
        with self.assertRaises(TypeError):
            bad = [dict(r) for r in self.a]
            bad[0]["passed"] = 1
            compare(bad, self.b)
        for field, value in (
            ("estimated_usd", 0.0),
            ("estimated_usd", -1.0),
            ("estimated_usd", float("inf")),
            ("estimated_usd", float("nan")),
            ("seconds", 0.0),
            ("seconds", -2.0),
            ("seconds", float("inf")),
        ):
            bad = [dict(r) for r in self.a]
            bad[0][field] = value
            with self.assertRaises(ValueError):
                compare(bad, self.b)
        with self.assertRaises(ValueError):
            compare(self.a, self.b, draws=0)


if __name__ == "__main__":
    unittest.main()
