"""Offline regression checks for normalization, missing data and paired summaries."""

from decimal import Decimal
import unittest

from paired_stats import ROUTES, compare, median_interval, sign_test, summarize
from price import price


class Pricing(unittest.TestCase):
    def setUp(self):
        self.row = dict(
            model="astra",
            inputs="1000000",
            cached="750000",
            cache_write="100000",
            output="150000",
            reasoning="130000",
            grade="pass",
            wall_s="2",
        )

    def test_rates(self):
        self.assertEqual(Decimal(price(self.row)["usd"]), Decimal("8.5"))
        self.assertEqual(
            Decimal(price(self.row)["all_fresh_written_usd"]), Decimal("8.8")
        )
        self.assertEqual(
            Decimal(price(dict(self.row, model="opus"))["usd"]), Decimal("4.25")
        )
        self.assertEqual(
            Decimal(price(dict(self.row, model="ultra", cache_write=0))["usd"]),
            Decimal(".324375"),
        )

    def test_luna_and_glm(self):
        luna = price(dict(self.row, model="luna"))
        self.assertEqual(Decimal(luna["usd"]), Decimal(".110"))
        self.assertEqual(Decimal(luna["all_fresh_written_usd"]), Decimal(".11375"))
        glm = price(dict(self.row, model="glm", cache_write=0))
        self.assertEqual(Decimal(glm["usd"]), Decimal(".135"))
        with self.assertRaises(ValueError):
            price(dict(self.row, model="glm"))

    def test_missing(self):
        for key in ["inputs", "output", "cached"]:
            partial = dict(self.row)
            del partial[key]
            self.assertNotIn("usd", price(partial))
        self.assertNotIn("usd", price(dict(self.row, model="opus", cache_write="")))
        self.assertEqual(
            price(dict(self.row, cache_write=""))["pricing"], "assume zero writes"
        )
        with self.assertRaises(KeyError):
            price(dict(self.row, model="unknown"))

    def test_impossible(self):
        for field in ("cached", "cache_write"):
            for value in (-1, 1000001, 10**18, "bad"):
                with self.assertRaises(ValueError):
                    price(dict(self.row, **{field: value}))
        with self.assertRaises(ValueError):
            price(dict(self.row, model="ultra"))

    def test_failures(self):
        a = {**self.row, **price(self.row)}
        b = dict(a, grade="fail", wall_s="4")
        self.assertEqual(summarize([a, b])["cost_per_pass"], 17)
        self.assertEqual(summarize([a, b])["seconds_per_pass"], 6)
        self.assertNotIn("cost_per_pass", summarize([b]))
        self.assertNotIn(
            "cost_per_pass", summarize([a, dict(grade="timeout", wall_s="180")])
        )

    def test_task_signs(self):
        self.assertEqual(sign_test(2, 0), 0.5)
        self.assertEqual(sign_test(15, 15), 1.0)
        self.assertIsNone(sign_test(0, 0))
        self.assertEqual(
            median_interval(range(1, 31)), dict(ratio_low=10, ratio_high=21)
        )
        self.assertFalse(median_interval([1, 2]))
        data = [
            dict(task=t, route=h, usd=str(j + 1), wall_s=str(j + 1), grade="pass")
            for t in range(30)
            for j, h in enumerate(ROUTES)
            for i in range(3)
        ]
        result = compare(data)[0]
        self.assertEqual(result["wins"], 30)
        self.assertEqual(result["p"], 2 / 2**30)


if __name__ == "__main__":
    unittest.main()
