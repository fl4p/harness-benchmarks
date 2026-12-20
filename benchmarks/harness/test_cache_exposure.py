import unittest

from cache_exposure import exposure


def row(requests, input_tokens, cached, zero_reads):
    return {
        "requests": str(requests),
        "input": str(input_tokens),
        "cached": str(cached),
        "zero_reads": zero_reads,
    }


class ExposureTest(unittest.TestCase):
    def test_success_counts_and_ceiling(self):
        result = exposure(
            [
                row(3, 1000, 200, "[[2,300],[3,250]]"),
                row(1, 500, 0, "[]"),
                row(4, 2000, 1000, "[[3,400]]"),
            ]
        )
        self.assertEqual(
            result,
            {
                "runs": 3,
                "followups": 5,
                "zero_runs": 2,
                "zeros": 3,
                "zero_input": 950,
                "ceiling_usd": 950 * 0.147 / 1e6,
            },
        )
        self.assertIsInstance(result["ceiling_usd"], float)

    def test_no_zero_reads(self):
        result = exposure([row(1, 10, 0, "[]"), row(2, 20, 10, "[]")])
        self.assertEqual(result["runs"], 2)
        self.assertEqual(result["followups"], 1)
        self.assertEqual(result["zero_runs"], 0)
        self.assertEqual(result["zeros"], 0)
        self.assertEqual(result["zero_input"], 0)
        self.assertEqual(result["ceiling_usd"], 0.0)
        self.assertIsInstance(result["ceiling_usd"], float)

    def test_rejects_empty_group(self):
        with self.assertRaises(ValueError):
            exposure([])
        with self.assertRaises(ValueError):
            exposure(iter(()))

    def test_rejects_malformed_zero_reads(self):
        for raw in (
            "",
            "not json",
            "{}",
            "null",
            "[2,10]",
            "[2]",
            "[[2,10,1]]",
            '[[2,"10"]]',
            "[[2,true]]",
            "[[2,10.0]]",
            "[[2,0]]",
            "[[2,-5]]",
            "[[1,10]]",
            "[[4,10]]",
            "[[2,20],[2,20]]",
            "[[2,20],[2,21]]",
            "[[2,20],[3,31]]",  # exceeds uncached input of 50
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                exposure([row(3, 100, 50, raw)])

    def test_rejects_inconsistent_counts(self):
        for invalid in (
            row(0, 100, 0, "[]"),
            row(-1, 100, 0, "[]"),
            row("x", 100, 0, "[]"),
            row(2, -1, 0, "[]"),
            row(2, 100, -1, "[]"),
            row(2, 100, 101, "[]"),
            row(2, "x", 0, "[]"),
            {"requests": "2", "input": "100", "cached": "0"},
            {"input": "100", "cached": "0", "zero_reads": "[]"},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                exposure([invalid])


if __name__ == "__main__":
    unittest.main()
