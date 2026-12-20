import json
import unittest

from repair_effort_stats import exact_p
from requirement_stats import summarize


def row(task, initial, revised, standard, evidence):
    return {
        "task": task,
        "initial": initial,
        "revised": revised,
        "standard": standard,
        "evidence": evidence,
    }


def sample_rows():
    return [
        row("t1", False, True, "flag", "flag"),
        row("t2", False, True, "clear", "flag"),
        row("t3", True, False, "flag", "clear"),
        row("t4", True, True, "unknown", "unknown"),
        row("t5", False, False, "flag", "flag"),
        row("t6", True, False, "clear", "flag"),
        row("t7", True, False, "clear", "flag"),
    ]


class RequirementStatsTest(unittest.TestCase):
    def test_policy_counts(self):
        result = summarize(sample_rows())
        self.assertEqual(set(result), {"policies", "comparisons"})
        self.assertEqual(set(result["policies"]), {"standard", "evidence"})
        expected = {
            "standard": {
                "flags": 3,
                "unknowns": 1,
                "flagged_initial_failures": 2,
                "flagged_initial_passes": 1,
                "recoveries": 1,
                "regressions": 1,
                "missed_possible_recoveries": 1,
                "final_passes": 4,
            },
            "evidence": {
                "flags": 5,
                "unknowns": 1,
                "flagged_initial_failures": 3,
                "flagged_initial_passes": 2,
                "recoveries": 2,
                "regressions": 2,
                "missed_possible_recoveries": 0,
                "final_passes": 4,
            },
        }
        for policy, counts in expected.items():
            self.assertEqual(
                set(result["policies"][policy]),
                {
                    "flags",
                    "unknowns",
                    "flagged_initial_failures",
                    "flagged_initial_passes",
                    "recoveries",
                    "regressions",
                    "missed_possible_recoveries",
                    "final_passes",
                },
            )
            self.assertEqual(result["policies"][policy], counts)

    def test_paired_comparisons(self):
        result = summarize(sample_rows())
        self.assertEqual(set(result["comparisons"]), {"accepted_flags", "final_passes"})
        self.assertEqual(
            result["comparisons"]["accepted_flags"],
            {"gains": 3, "losses": 1, "p_exact": exact_p(3, 1)},
        )
        self.assertAlmostEqual(
            result["comparisons"]["accepted_flags"]["p_exact"], 0.625
        )
        self.assertEqual(
            result["comparisons"]["final_passes"],
            {"gains": 2, "losses": 2, "p_exact": 1.0},
        )
        json.dumps(result, allow_nan=False)

    def test_only_flag_selects_revised(self):
        rows = [
            row("clear_pass", True, False, "clear", "clear"),
            row("unknown_pass", True, False, "unknown", "unknown"),
            row("missed_clear", False, True, "clear", "clear"),
            row("missed_unknown", False, True, "unknown", "unknown"),
            row("flag_recovery", False, True, "flag", "flag"),
            row("flag_regression", True, False, "flag", "flag"),
        ]
        result = summarize(rows)
        for policy in ("standard", "evidence"):
            counts = result["policies"][policy]
            self.assertEqual(counts["flags"], 2)
            self.assertEqual(counts["unknowns"], 2)
            self.assertEqual(counts["flagged_initial_failures"], 1)
            self.assertEqual(counts["flagged_initial_passes"], 1)
            self.assertEqual(counts["recoveries"], 1)
            self.assertEqual(counts["regressions"], 1)
            self.assertEqual(counts["missed_possible_recoveries"], 2)
            self.assertEqual(counts["final_passes"], 3)
        for name in ("accepted_flags", "final_passes"):
            self.assertEqual(
                result["comparisons"][name],
                {"gains": 0, "losses": 0, "p_exact": 1.0},
            )

    def test_pairing_direction_and_order_invariance(self):
        rows = [
            row("a", False, True, "clear", "flag"),
            row("b", False, True, "flag", "flag"),
            row("c", True, False, "flag", "clear"),
            row("d", False, True, "flag", "clear"),
        ]
        result = summarize(rows)
        self.assertEqual(
            result["comparisons"]["accepted_flags"],
            {"gains": 1, "losses": 2, "p_exact": exact_p(1, 2)},
        )
        self.assertEqual(
            result["comparisons"]["final_passes"],
            {"gains": 2, "losses": 1, "p_exact": exact_p(2, 1)},
        )
        snapshot = [dict(item) for item in rows]
        self.assertEqual(summarize(rows), result)
        self.assertEqual(rows, snapshot)
        self.assertEqual(summarize(list(reversed(rows))), result)

    def test_invalid_inputs_rejected(self):
        good = row("t", True, True, "clear", "clear")
        cases = [
            None,
            "not a list",
            (good,),
            [],
            [good, "not a dict"],
            [good, dict(good)],
        ]
        for field in ("task", "initial", "revised", "standard", "evidence"):
            cases.append([{k: v for k, v in good.items() if k != field}])
        for field, value in (
            ("task", ""),
            ("task", "   "),
            ("task", 3),
            ("initial", 1),
            ("initial", None),
            ("revised", 0),
            ("revised", "True"),
            ("standard", "FLAG"),
            ("standard", "skip"),
            ("standard", None),
            ("evidence", ""),
            ("evidence", 1),
        ):
            bad = dict(good)
            bad[field] = value
            cases.append([bad])
        for rows in cases:
            with self.assertRaises(ValueError, msg=repr(rows)):
                summarize(rows)


if __name__ == "__main__":
    unittest.main()
