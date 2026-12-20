"""Tests for offline candidate source-path localization counts."""

import unittest

from location_stats import summarize


EXPECTED_KEYS = {
    "tasks",
    "suggested",
    "single",
    "multi",
    "first",
    "any",
    "all",
    "targets",
    "hits",
}


def record(task, ranked, target):
    return {"task": task, "ranked": ranked, "target": target}


class LocationStatsTest(unittest.TestCase):
    def test_counts_single_multi_misses_and_empty_suggestions(self):
        records = [
            record("single-first", ["src/a.py", "src/b.py"], ["src/a.py"]),
            record("miss", ["src/x.py"], ["src/y.py"]),
            record("empty-ranked", [], ["src/z.py"]),
            record("multi-all", ["src/b.py", "src/a.py"], ["src/b.py", "src/a.py"]),
            record(
                "multi-partial",
                ["src/other.py", "src/c.py"],
                ["src/d.py", "src/c.py"],
            ),
        ]
        result = summarize(record_item for record_item in records)
        self.assertEqual(set(result), EXPECTED_KEYS)
        self.assertTrue(all(type(value) is int for value in result.values()))
        self.assertEqual(
            result,
            {
                "tasks": 5,
                "suggested": 4,
                "single": 3,
                "multi": 2,
                "first": 2,
                "any": 3,
                "all": 2,
                "targets": 7,
                "hits": 4,
            },
        )

    def test_no_hits_and_multiple_targets(self):
        result = summarize(
            [record("miss", ["src/a.py", "src/b.py"], ["src/c.py", "src/d.py"])]
        )
        self.assertEqual(result["tasks"], 1)
        self.assertEqual(result["suggested"], 1)
        self.assertEqual(result["single"], 0)
        self.assertEqual(result["multi"], 1)
        self.assertEqual(result["first"], 0)
        self.assertEqual(result["any"], 0)
        self.assertEqual(result["all"], 0)
        self.assertEqual(result["targets"], 2)
        self.assertEqual(result["hits"], 0)

    def test_first_uses_ranked_order_and_targets_are_order_invariant(self):
        first_hit = summarize(
            [record("t", ["b.py", "c.py", "a.py"], ["a.py", "b.py", "c.py"])]
        )
        self.assertEqual(first_hit["first"], 1)
        self.assertEqual(first_hit["any"], 1)
        self.assertEqual(first_hit["all"], 1)
        self.assertEqual(first_hit["hits"], 3)

        first_miss = summarize(
            [record("t", ["other.py", "c.py", "a.py"], ["a.py", "c.py"])]
        )
        self.assertEqual(first_miss["first"], 0)
        self.assertEqual(first_miss["any"], 1)
        self.assertEqual(first_miss["all"], 1)
        self.assertEqual(first_miss["hits"], 2)

        reordered = summarize(
            [record("t", ["b.py", "c.py", "a.py"], ["c.py", "a.py", "b.py"])]
        )
        self.assertEqual(first_hit, reordered)

    def test_record_order_does_not_change_counts(self):
        records = [
            record("t1", ["a.py"], ["a.py"]),
            record("t2", [], ["b.py"]),
            record("t3", ["x.py", "c.py"], ["c.py", "d.py"]),
        ]
        self.assertEqual(summarize(records), summarize(reversed(records)))

    def test_duplicates_rejected(self):
        with self.assertRaises(ValueError):
            summarize(
                [
                    record("same", ["a.py"], ["a.py"]),
                    record("same", ["b.py"], ["b.py"]),
                ]
            )
        with self.assertRaises(ValueError):
            summarize([record("t", ["a.py", "a.py"], ["a.py"])])
        with self.assertRaises(ValueError):
            summarize([record("t", ["a.py"], ["a.py", "a.py"])])

    def test_excess_guesses_rejected_at_four_and_one_thousand(self):
        for count in (4, 1000):
            with self.subTest(count=count):
                ranked = [f"src/file_{index}.py" for index in range(count)]
                with self.assertRaises(ValueError):
                    summarize([record("t", ranked, ["src/file_0.py"])])

        three = summarize([record("t", ["a.py", "b.py", "c.py"], ["c.py"])])
        self.assertEqual(three["suggested"], 1)
        self.assertEqual(three["first"], 0)
        self.assertEqual(three["any"], 1)
        self.assertEqual(three["hits"], 1)

    def test_empty_and_malformed_inputs_rejected(self):
        valid = record("t", ["a.py"], ["a.py"])
        bad_inputs = [
            [],
            iter(()),
            None,
            42,
            "not records",
            [None],
            ["not a record"],
            [[]],
        ]
        for records in bad_inputs:
            with self.subTest(records=records):
                with self.assertRaises(ValueError):
                    summarize(records)

        for field in ("task", "ranked", "target"):
            missing = dict(valid)
            del missing[field]
            with self.subTest(missing=field):
                with self.assertRaises(ValueError):
                    summarize([missing])

        for task in ("", "   ", None, 1, ["t"]):
            with self.subTest(task=task):
                with self.assertRaises(ValueError):
                    summarize([record(task, ["a.py"], ["a.py"])])

        for ranked in ("a.py", ("a.py",), None, {}, [""], ["  "], [None], [1]):
            with self.subTest(ranked=ranked):
                with self.assertRaises(ValueError):
                    summarize([record("t", ranked, ["a.py"])])

        for target in ("a.py", ("a.py",), None, {}, [], [""], ["  "], [None], [1]):
            with self.subTest(target=target):
                with self.assertRaises(ValueError):
                    summarize([record("t", ["a.py"], target)])


if __name__ == "__main__":
    unittest.main()
