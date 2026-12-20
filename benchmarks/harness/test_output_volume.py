import unittest

from output_volume import LIMITS, summarize


EXPECTED_KEYS = {
    "tools",
    "bytes_total",
    "body_bytes",
    "repeated_bytes",
    "body_chars",
    *(f"over_{limit}" for limit in LIMITS),
    *(f"excess_{limit}" for limit in LIMITS),
}


class OutputVolumeTest(unittest.TestCase):
    def test_empty_iterables_and_footer_only(self):
        empty = summarize(iter(()))
        self.assertEqual(set(empty), EXPECTED_KEYS)
        self.assertTrue(all(type(value) is int for value in empty.values()))
        self.assertTrue(all(value == 0 for value in empty.values()))

        footer = "[exit 0, 0.7s]"
        result = summarize([footer, ""])
        self.assertEqual(result["tools"], 2)
        self.assertEqual(result["bytes_total"], len(footer.encode()))
        self.assertEqual(result["body_bytes"], 0)
        self.assertEqual(result["body_chars"], 0)
        self.assertEqual(result["repeated_bytes"], 0)

    def test_no_footer_and_footer_like_body_content(self):
        no_footer = "plain output\n[exit 0]"
        internal = "line\n[exit 0, 0.1s]\nmore"
        attached = "literal [exit 0, 0.7s]"
        multiple = "body\n[exit 0, 0.1s]\n[killed after 30s timeout]"
        delimited = "extra\n\n[exit 1, 21.3s]"
        bodies = [no_footer, internal, attached, "body\n[exit 0, 0.1s]", "extra\n"]
        result = summarize([no_footer, internal, attached, multiple, delimited])
        self.assertEqual(result["tools"], len(bodies))
        self.assertEqual(result["body_chars"], sum(map(len, bodies)))
        self.assertEqual(
            result["body_bytes"], sum(len(body.encode()) for body in bodies)
        )
        self.assertEqual(
            result["bytes_total"],
            sum(
                len(value.encode())
                for value in (no_footer, internal, attached, multiple, delimited)
            ),
        )

    def test_unicode_bytes_and_characters(self):
        body = "é😀"
        first = body + "\n[exit 0, 0.7s]"
        second = body + "\n[exit 1, 21.3s]"
        result = summarize([first, second])
        self.assertEqual(result["tools"], 2)
        self.assertEqual(
            result["bytes_total"], len(first.encode()) + len(second.encode())
        )
        self.assertEqual(result["body_bytes"], 2 * len(body.encode()))
        self.assertEqual(result["body_chars"], 4)
        self.assertEqual(result["repeated_bytes"], len(body.encode()))
        self.assertGreater(len(body.encode()), len(body))

    def test_one_exact_repeat_across_durations(self):
        result = summarize(
            [
                "same\n[exit 0, 0.7s]",
                "same\n[exit 1, 21.3s]",
                "same \n[exit 0, 0.7s]",
            ]
        )
        self.assertEqual(result["body_bytes"], len("same") * 2 + len("same "))
        self.assertEqual(result["body_chars"], len("same") * 2 + len("same "))
        self.assertEqual(result["repeated_bytes"], len("same"))

    def test_repeat_counts_after_first_occurrence(self):
        result = summarize(
            ["x\n[exit 0, 0.1s]", "x\n[exit 0, 0.2s]", "x\n[exit 0, 0.3s]"]
        )
        self.assertEqual(result["repeated_bytes"], 2)

    def test_limit_boundaries_and_excess(self):
        for limit in LIMITS:
            with self.subTest(limit=limit):
                exact = summarize(["a" * limit])
                self.assertEqual(exact["body_chars"], limit)
                self.assertEqual(exact[f"over_{limit}"], 0)
                self.assertEqual(exact[f"excess_{limit}"], 0)

                over = summarize(["a" * (limit + 1)])
                self.assertEqual(over["body_chars"], limit + 1)
                self.assertEqual(over[f"over_{limit}"], 1)
                self.assertEqual(over[f"excess_{limit}"], 1)

        combined = summarize(["a" * 8001, "b" * 9000, "c" * 4000])
        self.assertEqual(combined["tools"], 3)
        self.assertEqual(combined["body_chars"], 21001)
        self.assertEqual(combined["over_4000"], 2)
        self.assertEqual(combined["excess_4000"], 9001)
        self.assertEqual(combined["over_6000"], 2)
        self.assertEqual(combined["excess_6000"], 5001)
        self.assertEqual(combined["over_8000"], 2)
        self.assertEqual(combined["excess_8000"], 1001)
        self.assertEqual(combined["over_12000"], 0)
        self.assertEqual(combined["excess_12000"], 0)
        self.assertEqual(combined["over_16000"], 0)
        self.assertEqual(combined["excess_16000"], 0)
        self.assertEqual(combined["over_24000"], 0)
        self.assertEqual(combined["excess_24000"], 0)

    def test_footer_delimiters_preserve_other_content(self):
        result = summarize(
            [
                "one extra newline\n\n[exit 0, 0.7s]",
                "no delimiter[exit 1, 21.3s]",
                "[killed after 30s timeout]",
                "trailing newline\n[exit 0, 0.7s]\n",
            ]
        )
        expected_bodies = [
            "one extra newline\n",
            "no delimiter[exit 1, 21.3s]",
            "",
            "trailing newline\n[exit 0, 0.7s]\n",
        ]
        self.assertEqual(result["body_chars"], sum(map(len, expected_bodies)))
        self.assertEqual(
            result["body_bytes"],
            sum(len(body.encode()) for body in expected_bodies),
        )


if __name__ == "__main__":
    unittest.main()
