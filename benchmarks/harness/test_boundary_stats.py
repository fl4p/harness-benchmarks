import json
import math
import unittest
from boundary_stats import summarize


def row(
    task,
    policy,
    initial,
    passed=None,
    cohort="original",
    decision=None,
    usd=1.0,
    seconds=10.0,
):
    passed = initial if passed is None else passed
    decision = (
        ("none" if policy == "baseline" else "clear") if decision is None else decision
    )
    return {
        "task": task,
        "cohort": cohort,
        "policy": policy,
        "passed": passed,
        "initial": initial,
        "decision": decision,
        "usd": usd,
        "seconds": seconds,
    }


def sample_rows():
    specs = [
        (
            "t1",
            "original",
            False,
            (False, True, False),
            ("none", "flag", "unknown"),
            (1, 2, 1.5),
            (10, 20, 15),
        ),
        (
            "t2",
            "original",
            True,
            (True, True, False),
            ("none", "clear", "flag"),
            (2, 1, 3),
            (30, 40, 50),
        ),
        (
            "t3",
            "fresh",
            True,
            (True, False, True),
            ("none", "flag", "flag"),
            (3, 4, 2),
            (20, 60, 10),
        ),
        (
            "t4",
            "fresh",
            False,
            (False, False, True),
            ("none", "unknown", "flag"),
            (1, 1, 5),
            (40, 30, 20),
        ),
    ]
    rows = []
    for task, cohort, initial, passed, decision, usd, sec in specs:
        for i, policy in enumerate(("baseline", "standard", "boundary")):
            rows.append(
                row(
                    task,
                    policy,
                    initial,
                    passed[i],
                    cohort,
                    decision[i],
                    usd[i],
                    sec[i],
                )
            )
    return rows


class BoundaryStatsTest(unittest.TestCase):
    def test_totals_and_comparisons(self):
        result = summarize(sample_rows(), draws=300)
        json.dumps(result, allow_nan=False)
        self.assertEqual(set(result), {"policies", "comparisons"})
        keys = (
            "n",
            "initial_passed",
            "passed",
            "recovered",
            "regressed",
            "flags",
            "flagged_good",
            "flagged_bad",
            "unknown",
            "usd",
            "usd_per_pass",
            "median_s",
        )
        expected = {
            "baseline": (4, 2, 2, 0, 0, 0, 0, 0, 0, 7.0, 3.5, 25.0),
            "standard": (4, 2, 2, 1, 1, 2, 1, 1, 1, 8.0, 4.0, 35.0),
            "boundary": (4, 2, 2, 1, 1, 3, 2, 1, 1, 11.5, 5.75, 17.5),
        }
        for policy, values in expected.items():
            self.assertEqual(result["policies"][policy], dict(zip(keys, values)))
        comparisons = result["comparisons"]
        self.assertEqual(
            set(comparisons),
            {"standard_vs_baseline", "boundary_vs_baseline", "boundary_vs_standard"},
        )
        counts = {
            "standard_vs_baseline": (1, 1, 2),
            "boundary_vs_baseline": (1, 1, 2),
            "boundary_vs_standard": (2, 2, 0),
        }
        for name, (wins, losses, ties) in counts.items():
            comp = comparisons[name]
            self.assertEqual(
                (comp["wins"], comp["losses"], comp["ties"]), (wins, losses, ties)
            )
            self.assertEqual(comp["sign_test_p"], 1.0)
            self.assertEqual(comp["success_rate_diff"], 0.0)
            lo, hi = comp["success_rate_diff_ci95"]
            self.assertTrue(math.isfinite(lo) and math.isfinite(hi) and lo <= hi)

    def test_exact_sign_test_and_constant_bootstrap_ci(self):
        rows = []
        for i in range(3):
            task = f"t{i}"
            rows += [
                row(task, "baseline", False),
                row(task, "standard", False, True, decision="flag"),
                row(task, "boundary", False, True, decision="flag"),
            ]
        result = summarize(rows, draws=50)
        comp = result["comparisons"]["standard_vs_baseline"]
        self.assertEqual((comp["wins"], comp["losses"], comp["ties"]), (3, 0, 0))
        self.assertEqual(comp["sign_test_p"], 0.25)
        self.assertEqual(comp["success_rate_diff"], 1.0)
        self.assertEqual(comp["success_rate_diff_ci95"], [1.0, 1.0])
        tie = result["comparisons"]["boundary_vs_standard"]
        self.assertEqual((tie["wins"], tie["losses"], tie["ties"]), (0, 0, 3))
        self.assertEqual(tie["sign_test_p"], 1.0)
        self.assertEqual(tie["success_rate_diff_ci95"], [0.0, 0.0])

    def test_undefined_ratio_and_determinism(self):
        rows = []
        for i in range(2):
            task = f"t{i}"
            rows += [
                row(task, "baseline", False),
                row(task, "standard", False, decision="unknown"),
                row(task, "boundary", False, decision="clear"),
            ]
        result = summarize(rows, draws=20)
        for policy in ("baseline", "standard", "boundary"):
            self.assertIsNone(result["policies"][policy]["usd_per_pass"])
        rows = sample_rows()
        self.assertEqual(summarize(rows, draws=200), summarize(rows, draws=200))
        self.assertEqual(
            summarize(rows, draws=200), summarize(list(reversed(rows)), draws=200)
        )

    def test_invalid_data_rejected(self):
        def changed(index, **values):
            data = [dict(item) for item in sample_rows()]
            data[index].update(values)
            return data

        def assert_bad(rows, **kwargs):
            with self.assertRaises(ValueError):
                summarize(rows, **kwargs)

        assert_bad([])
        assert_bad("not a list")
        assert_bad(sample_rows() + [dict(sample_rows()[0])])
        assert_bad(
            [
                r
                for r in sample_rows()
                if not (r["task"] == "t1" and r["policy"] == "boundary")
            ]
        )
        std_t2 = next(
            i
            for i, r in enumerate(sample_rows())
            if r["task"] == "t2" and r["policy"] == "standard"
        )
        assert_bad(
            changed(std_t2, initial=False, passed=False)
        )  # mismatched initial truth
        assert_bad(changed(0, cohort="fresh"))  # mismatched cohort
        assert_bad(changed(0, decision="flag"))
        assert_bad(changed(std_t2, decision="bogus"))
        assert_bad(changed(std_t2, passed=False))  # revision without flag
        assert_bad(changed(0, task=""))
        assert_bad(changed(0, policy="other"))
        assert_bad(changed(0, cohort="other"))
        assert_bad(changed(0, passed=1))
        for field, value in (
            ("usd", float("nan")),
            ("usd", float("inf")),
            ("usd", -1),
            ("usd", True),
            ("seconds", float("inf")),
            ("seconds", -0.1),
        ):
            assert_bad(changed(0, **{field: value}))
        assert_bad(sample_rows(), draws=0)
        assert_bad(sample_rows(), draws=True)
        assert_bad(sample_rows(), seed=1.5)


if __name__ == "__main__":
    unittest.main()
