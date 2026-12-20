import json
import math
import random
import unittest

from triage_stats import paired


def row(task, low, final, low_usd, final_usd):
    return {
        "task": task,
        "low": low,
        "final": final,
        "low_usd": low_usd,
        "final_usd": final_usd,
    }


CLUSTERED = [
    row("A", True, True, 1.0, 2.0),
    row("A", True, False, 1.0, 2.0),
    row("A", False, False, 1.0, 2.0),
    row("B", False, True, 4.0, 8.0),
]


class PairedTest(unittest.TestCase):
    def test_clustered_attempt_weighted_point_and_interval(self):
        result = paired(CLUSTERED, draws=200, seed=9)
        self.assertEqual(
            set(result), {"delta_pp", "delta_pp_ci", "ratio", "ratio_ci", "undefined"}
        )
        # Attempts: low 2/4, final 2/4.  Task-mean averaging would give +33.3.
        self.assertAlmostEqual(result["delta_pp"], 0.0)
        # Low: 7/2 = 3.5 per pass; final: 14/2 = 7.0 per pass.
        self.assertAlmostEqual(result["ratio"], 2.0)
        self.assertGreater(result["undefined"], 0)
        self.assertLess(result["undefined"], 200)

        rng = random.Random(9)
        clusters = [
            (3, 2, 1, 3.0, 6.0),
            (1, 0, 1, 4.0, 8.0),
        ]
        deltas = []
        ratios = []
        undefined = 0
        for _ in range(200):
            picked = [clusters[rng.randrange(2)] for _ in range(2)]
            attempts = sum(c[0] for c in picked)
            low_passes = sum(c[1] for c in picked)
            final_passes = sum(c[2] for c in picked)
            deltas.append((final_passes - low_passes) / attempts * 100.0)
            if not low_passes or not final_passes:
                undefined += 1
                continue
            low_cost = sum(c[3] for c in picked) / low_passes
            final_cost = sum(c[4] for c in picked) / final_passes
            ratios.append(final_cost / low_cost)
        ordered_deltas = sorted(deltas)
        ordered_ratios = sorted(ratios)

        def quantile(values, q):
            pos = (len(values) - 1) * q
            lo, hi = math.floor(pos), math.ceil(pos)
            return values[lo] + (values[hi] - values[lo]) * (pos - lo)

        self.assertEqual(result["undefined"], undefined)
        self.assertAlmostEqual(
            result["delta_pp_ci"][0], quantile(ordered_deltas, 0.025)
        )
        self.assertAlmostEqual(
            result["delta_pp_ci"][1], quantile(ordered_deltas, 0.975)
        )
        self.assertAlmostEqual(result["ratio_ci"][0], quantile(ordered_ratios, 0.025))
        self.assertAlmostEqual(result["ratio_ci"][1], quantile(ordered_ratios, 0.975))
        self.assertLess(result["delta_pp_ci"][0], result["delta_pp_ci"][1])
        json.dumps(result, allow_nan=False)

    def test_unbalanced_repeated_observations_keep_attempt_weighting(self):
        rows = [
            row("one", True, True, 1.0, 3.0),
            row("one", True, True, 1.0, 3.0),
            row("two", False, True, 5.0, 15.0),
        ]
        result = paired(rows, draws=10, seed=1)
        self.assertAlmostEqual(result["delta_pp"], 100.0 / 3.0)
        # Low cost per pass = 7/2; final = 21/3; ratio = 2.0.
        self.assertAlmostEqual(result["ratio"], 2.0)

    def test_zero_passes_have_no_ratio_or_interval(self):
        rows = [
            row("t1", False, False, 1.0, 2.0),
            row("t2", False, True, 2.0, 4.0),
        ]
        result = paired(rows, draws=120, seed=4)
        self.assertAlmostEqual(result["delta_pp"], 50.0)
        self.assertIsNone(result["ratio"])
        self.assertIsNone(result["ratio_ci"])
        self.assertEqual(result["undefined"], 120)
        self.assertEqual(len(result["delta_pp_ci"]), 2)
        json.dumps(result, allow_nan=False)

        final_zero = [
            row("t1", True, False, 1.0, 2.0),
            row("t2", True, False, 2.0, 4.0),
        ]
        result = paired(final_zero, draws=50, seed=4)
        self.assertAlmostEqual(result["delta_pp"], -100.0)
        self.assertIsNone(result["ratio"])
        self.assertIsNone(result["ratio_ci"])
        self.assertEqual(result["undefined"], 50)

    def test_deterministic_and_order_invariant(self):
        first = paired(CLUSTERED, draws=150, seed=77)
        second = paired(CLUSTERED, draws=150, seed=77)
        shuffled = list(CLUSTERED)
        random.Random(5).shuffle(shuffled)
        third = paired(shuffled, draws=150, seed=77)
        self.assertEqual(first, second)
        self.assertEqual(first, third)
        self.assertEqual(set(paired(CLUSTERED, draws=150, seed=78)), set(first))

    def test_defaults_and_larger_clustered_design(self):
        rows = []
        for task_index in range(20):
            task = f"task-{task_index:02d}"
            for rep in range(3):
                low = (task_index + rep) % 3 == 0
                final = (task_index + rep) % 2 == 0
                rows.append(
                    row(
                        task,
                        low,
                        final,
                        1.0 + rep * 0.25,
                        2.0 + task_index * 0.1,
                    )
                )
        self.assertEqual(len(rows), 60)
        result = paired(rows)
        self.assertTrue(math.isfinite(result["delta_pp"]))
        self.assertIsNotNone(result["ratio"])
        self.assertIsNotNone(result["ratio_ci"])
        self.assertEqual(result["undefined"], 0)
        self.assertEqual(result, paired(rows))

    def test_missing_and_bad_data_rejected(self):
        with self.assertRaises(TypeError):
            paired("not-a-list")
        with self.assertRaises(TypeError):
            paired([CLUSTERED[0], "not-a-dict"])
        with self.assertRaises(ValueError):
            paired([])
        with self.assertRaises(ValueError):
            paired([CLUSTERED[0], dict(CLUSTERED[0])])
        field_values = (
            ("task", ""),
            ("task", "   "),
            ("task", None),
            ("low", 1),
            ("final", "yes"),
            ("low_usd", 0.0),
            ("low_usd", -1.0),
            ("low_usd", float("inf")),
            ("low_usd", float("nan")),
            ("final_usd", 0.0),
            ("final_usd", True),
            ("final_usd", "2.0"),
        )
        for field, value in field_values:
            bad = [dict(r) for r in CLUSTERED]
            bad[0][field] = value
            expected = (
                TypeError
                if field == "task" and value is None
                else (
                    TypeError
                    if field in ("low", "final")
                    else (
                        TypeError
                        if field == "final_usd" and value in (True, "2.0")
                        else ValueError
                    )
                )
            )
            with self.assertRaises(expected, msg=f"{field}={value!r}"):
                paired(bad, draws=10)
        for field in ("task", "low", "final", "low_usd", "final_usd"):
            bad = [dict(r) for r in CLUSTERED]
            del bad[0][field]
            with self.assertRaises(ValueError, msg=field):
                paired(bad, draws=10)
        with self.assertRaises(ValueError):
            paired(CLUSTERED, draws=0)
        with self.assertRaises(TypeError):
            paired(CLUSTERED, draws=True)
        with self.assertRaises(TypeError):
            paired(CLUSTERED, draws=10.0)
        with self.assertRaises(TypeError):
            paired(CLUSTERED, draws=10, seed=True)
        with self.assertRaises(TypeError):
            paired(CLUSTERED, draws=10, seed="seed")


if __name__ == "__main__":
    unittest.main()
