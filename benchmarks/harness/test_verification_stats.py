import unittest
from verification_stats import compare, summarize


def R(task, sample, failed, decision, usd=0.0, seconds=0.0):
    return {
        "task": task,
        "sample": sample,
        "failed": failed,
        "decision": decision,
        "usd": usd,
        "seconds": seconds,
    }


class SummarizeTest(unittest.TestCase):
    def test_counts_and_metrics(self):
        rows = [
            R("t1", "s1", True, "flag", 1.0, 1.0),
            R("t1", "s2", True, "clear", 2.0, 3.0),
            R("t1", "s3", True, "unknown", 3.0, 100.0),
            R("t2", "s1", False, "flag", 4.0, 5.0),
            R("t2", "s2", False, "clear", 5.0, 7.0),
            R("t2", "s3", False, "unknown", 6.0, 9.0),
        ]
        s = summarize(rows)
        self.assertEqual(
            [s[k] for k in ("tp", "fn", "unknown_bad", "fp", "tn", "unknown_good")],
            [1, 1, 1, 1, 1, 1],
        )
        for key, want in (
            ("recall", 1 / 3),
            ("fpr", 1 / 3),
            ("precision", 1 / 2),
            ("coverage", 4 / 6),
            ("usd_per_hit", 21.0),
        ):
            self.assertAlmostEqual(s[key], want)
        self.assertEqual((s["usd"], s["median_s"]), (21.0, 6.0))

    def test_none_denominators_and_empty(self):
        s = summarize([R("t", "s", False, "unknown", 1.5, 2.0)])
        self.assertEqual(
            (s["recall"], s["precision"], s["usd_per_hit"]), (None, None, None)
        )
        self.assertEqual((s["fpr"], s["coverage"], s["unknown_good"]), (0.0, 0.0, 1))
        e = summarize([])
        self.assertEqual((e["coverage"], e["median_s"], e["usd"]), (None, None, 0.0))

    def test_validation(self):
        good = R("t", "s", True, "flag")
        cases = [
            [good, dict(good)],
            [{k: v for k, v in good.items() if k != "seconds"}],
            [R("t", "s", 1, "flag")],
            [R("t", "s", True, "skip")],
            [R("t", "s", True, "flag", usd=-1.0)],
            [R("t", "s", True, "flag", seconds=float("nan"))],
        ]
        for rows in cases:
            with self.assertRaises(ValueError):
                summarize(rows)


class CompareTest(unittest.TestCase):
    def test_paired_deltas_and_determinism(self):
        a = [
            R("t1", "s1", True, "clear"),
            R("t1", "s2", False, "clear"),
            R("t2", "s1", True, "flag"),
            R("t2", "s2", False, "flag"),
            R("t3", "s1", True, "clear"),
            R("t3", "s2", False, "clear"),
        ]
        b = [
            R("t1", "s1", True, "flag"),
            R("t1", "s2", False, "clear"),
            R("t2", "s1", True, "flag"),
            R("t2", "s2", False, "clear"),
            R("t3", "s1", True, "flag"),
            R("t3", "s2", False, "clear"),
        ]
        c = compare(a, b, seed=7, draws=2000)
        self.assertAlmostEqual(c["recall_delta"], 2 / 3)
        self.assertAlmostEqual(c["fpr_delta"], -1 / 3)
        self.assertEqual((c["recall_undefined"], c["fpr_undefined"]), (0, 0))
        self.assertTrue(-1 <= c["recall_ci"][0] <= c["recall_ci"][1] <= 1)
        self.assertTrue(-1 <= c["fpr_ci"][0] <= c["fpr_ci"][1] <= 1)
        self.assertEqual(c, compare(a, b, seed=7, draws=2000))

    def test_undefined_draws_and_none_deltas(self):
        a = [R("t1", "s1", False, "clear"), R("t2", "s1", False, "flag")]
        c = compare(a, a, draws=10)
        self.assertEqual(
            (c["recall_delta"], c["recall_ci"], c["recall_undefined"]), (None, None, 10)
        )
        self.assertEqual(
            (c["fpr_undefined"], c["fpr_delta"], c["fpr_ci"]), (0, 0.0, [0.0, 0.0])
        )
        a2 = [R("t1", "s1", True, "flag"), R("t2", "s1", False, "clear")]
        b2 = [R("t1", "s1", True, "clear"), R("t2", "s1", False, "flag")]
        c2 = compare(a2, b2, draws=20)
        self.assertEqual((c2["recall_delta"], c2["fpr_delta"]), (-1.0, 1.0))
        self.assertGreater(c2["recall_undefined"], 0)
        self.assertGreater(c2["fpr_undefined"], 0)
        self.assertEqual(compare([], [], draws=3)["recall_undefined"], 3)

    def test_join_and_truth_checks(self):
        a = [R("t", "s", True, "flag")]
        for other in ([R("t", "s", False, "flag")], [], [R("t", "s2", True, "flag")]):
            with self.assertRaises(ValueError):
                compare(a, other)
        with self.assertRaises(ValueError):
            compare(a, a, draws=0)


if __name__ == "__main__":
    unittest.main()
