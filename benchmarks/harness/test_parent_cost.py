"""Offline checks for parent/solo cost pricing and aggregation."""

import copy
import csv
import json
from pathlib import Path
import unittest

import parent_cost

SAMPLE = Path(__file__).resolve().parents[2] / "docs/harness-samples/parent-solo.csv"


def load_pilot():
    with SAMPLE.open(newline="") as source:
        return list(csv.DictReader(source))


def row(
    case="x",
    arm="parent",
    source="1",
    model="astra-6.3",
    requests=1,
    inputs=1000,
    cached=0,
    cache_write=0,
    output=10,
    **extra,
):
    return {
        "case": case,
        "arm": arm,
        "source": source,
        "model": model,
        "requests": requests,
        "inputs": inputs,
        "cached": cached,
        "cache_write": cache_write,
        "output": output,
        **extra,
    }


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.rows = load_pilot()

    def test_priced_reproduces_every_pilot_row(self):
        original = copy.deepcopy(self.rows)
        priced = parent_cost.priced(self.rows)
        self.assertEqual(original, self.rows)
        self.assertEqual(priced, self.rows)
        self.assertIsNot(priced, self.rows)
        self.assertTrue(all(a is not b for a, b in zip(priced, self.rows)))

    def test_derived_columns_are_ignored_and_extras_preserved(self):
        rows = [
            dict(
                self.rows[0],
                usd="999",
                warm_usd="999",
                warm_read_delta="999",
                phase="launch",
                note="keep",
            )
        ]
        priced = parent_cost.priced(rows)
        self.assertEqual(priced[0]["usd"], self.rows[0]["usd"])
        self.assertEqual(priced[0]["warm_usd"], self.rows[0]["warm_usd"])
        self.assertEqual(priced[0]["warm_read_delta"], self.rows[0]["warm_read_delta"])
        self.assertEqual(priced[0]["phase"], "launch")
        self.assertEqual(priced[0]["note"], "keep")
        self.assertEqual(rows[0]["usd"], "999")

    def test_integer_meters_are_accepted(self):
        rows = [
            dict(
                self.rows[0],
                **{
                    key: int(self.rows[0][key])
                    for key in ("requests", "inputs", "cached", "cache_write", "output")
                },
            )
        ]
        priced = parent_cost.priced(rows)[0]
        for key in ("usd", "warm_usd", "warm_read_delta"):
            self.assertEqual(priced[key], self.rows[0][key])
        self.assertEqual(priced["inputs"], 41143)

    def test_summary_reproduces_pilot_totals(self):
        summary = parent_cost.summarize(self.rows, {"books"})
        self.assertEqual(set(summary), {"media", "charts", "switch", "retry", "books"})
        for case in ("media", "charts", "switch", "retry"):
            self.assertTrue(summary[case]["complete"], case)
        self.assertFalse(summary["books"]["complete"])
        media = summary["media"]
        self.assertAlmostEqual(media["delegated_usd"], 0.094620502)
        self.assertAlmostEqual(media["broad_usd"], 0.198036502)
        self.assertAlmostEqual(media["solo_usd"], 0.4403384)
        self.assertAlmostEqual(media["warm_usd"], 0.1317556)
        self.assertAlmostEqual(media["partial_usd"], 0)
        self.assertEqual(media["delegated_tokens"], 153963)
        books = summary["books"]
        self.assertAlmostEqual(books["delegated_usd"], 0.097781685)
        self.assertEqual(books["delegated_tokens"], 3941348)
        full = [summary[case] for case in ("media", "charts", "switch", "retry")]
        self.assertAlmostEqual(sum(item["delegated_usd"] for item in full), 0.579445118)
        self.assertAlmostEqual(sum(item["solo_usd"] for item in full), 3.314173)
        self.assertAlmostEqual(sum(item["warm_usd"] for item in full), 1.252011)
        self.assertIn("books", summary)
        self.assertAlmostEqual(
            sum(item["delegated_usd"] for item in summary.values()), 0.677226803
        )
        self.assertEqual(json.loads(json.dumps(summary)), summary)

    def test_summary_accepts_raw_and_priced_rows(self):
        raw = parent_cost.summarize(self.rows, {"books"})
        priced = parent_cost.summarize(parent_cost.priced(self.rows), {"books"})
        self.assertEqual(raw, priced)


class FailureTests(unittest.TestCase):
    def test_duplicate_case_arm_source_rejected(self):
        rows = [row(), row(source=1)]
        with self.assertRaises(ValueError):
            parent_cost.priced(rows)
        with self.assertRaises(ValueError):
            parent_cost.summarize(rows)

    def test_malformed_meters_rejected(self):
        bad = [
            row(inputs=-1),
            row(inputs=0),
            row(cached=-1),
            row(cached=1001),
            row(cache_write=-1),
            row(cache_write=1001),
            row(cached=600, cache_write=500),
            row(output=-1),
            row(requests=0),
            row(requests="bad"),
            row(inputs="1.5"),
            row(cached="x"),
            row(model="unknown"),
            row(arm="unknown"),
            row(case=""),
            row(source=""),
            row(model="deepseek-standard", cache_write=5),
            row(model="opus-5.5", cache_write=""),
            dict(row(), inputs=None),
            dict(row(), phase=5),
            [dict(row(), requests=True)],
        ]
        for item in bad:
            with self.subTest(item=item):
                with self.assertRaises(ValueError):
                    parent_cost.priced(item if isinstance(item, list) else [item])

    def test_claude_first_write_requirements_and_warm_reprice(self):
        aggregate = row(
            arm="solo",
            model="opus-5.5",
            requests=2,
            inputs=1000,
            cached=400,
            cache_write=500,
            output=10,
        )
        with self.assertRaises(ValueError):
            parent_cost.priced([aggregate])
        bad_values = [
            dict(aggregate, requests=1, first_write=501),
            dict(aggregate, requests=1, first_write=499),
            dict(aggregate, requests=1, first_write=-1),
            dict(aggregate, first_write=501),
        ]
        for item in bad_values:
            with self.subTest(item=item):
                with self.assertRaises(ValueError):
                    parent_cost.priced([item])

        rows = [
            row(
                arm="parent",
                source="1",
                model="opus-5.5",
                inputs=1000,
                cached=500,
                cache_write=100,
                output=10,
            ),
            row(
                arm="solo",
                source="2",
                model="opus-5.5",
                requests=1,
                inputs=1000,
                cached=400,
                cache_write=500,
                output=10,
            ),
        ]
        priced = parent_cost.priced(rows)
        solo = priced[1]
        self.assertEqual(solo["first_write"], "500")
        self.assertEqual(solo["warm_read_delta"], "400")
        self.assertEqual(solo["usd"], "0.0031800000")
        self.assertEqual(solo["warm_usd"], "0.0012600000")

    def test_missing_parent_leaves_solo_unwarmed_and_incomplete(self):
        rows = [
            row(arm="solo", source="1", inputs=1000, output=10),
            row(
                arm="child",
                source="2",
                model="deepseek-standard",
                inputs=1000,
                output=10,
            ),
        ]
        priced = parent_cost.priced(rows)
        self.assertEqual(priced[0]["warm_usd"], priced[0]["usd"])
        self.assertEqual(priced[0]["warm_read_delta"], "0")
        summary = parent_cost.summarize(rows)["x"]
        self.assertFalse(summary["complete"])


class PartialAndPhaseTests(unittest.TestCase):
    def test_partial_and_phases_are_separate_and_retries_count(self):
        rows = [
            row(arm="parent", source="1", phase="setup", inputs=1000, output=10),
            row(
                arm="child",
                source="2",
                model="deepseek-standard",
                inputs=2000,
                output=20,
                phase="work",
            ),
            row(
                arm="child",
                source="3",
                model="deepseek-standard",
                inputs=2000,
                output=20,
            ),
            row(
                arm="partial",
                source="4",
                model="deepseek-standard",
                inputs=500,
                output=5,
                phase="missing",
            ),
            row(arm="solo", source="5", inputs=1000, output=10),
            row(arm="extra", source="6", inputs=300, output=3),
        ]
        priced = parent_cost.priced(rows)
        summary = parent_cost.summarize(priced, set())["x"]
        parent_usd = float(priced[0]["usd"])
        child_usd = sum(float(priced[i]["usd"]) for i in (1, 2))
        partial_usd = float(priced[3]["usd"])
        extra_usd = float(priced[5]["usd"])
        self.assertFalse(summary["complete"])
        self.assertTrue(
            parent_cost.summarize([rows[i] for i in [0, 1, 2, 4]])["x"]["complete"]
        )
        self.assertAlmostEqual(summary["delegated_usd"], parent_usd + child_usd)
        self.assertAlmostEqual(summary["broad_usd"], parent_usd + child_usd + extra_usd)
        self.assertAlmostEqual(summary["partial_usd"], partial_usd)
        self.assertEqual(summary["delegated_tokens"], 1010 + 2020 * 2)
        self.assertEqual(summary["broad_tokens"], 1010 + 2020 * 2 + 303)
        self.assertEqual(summary["solo_tokens"], 1010)
        self.assertEqual(
            summary["phases"],
            {
                "setup": parent_usd,
                "work": float(priced[1]["usd"]),
                "child": float(priced[2]["usd"]),
                "missing": partial_usd,
                "solo": float(priced[4]["usd"]),
                "extra": extra_usd,
            },
        )

    def test_partial_does_not_satisfy_or_inflate_core_arms(self):
        rows = [
            row(arm="parent", source="1", inputs=1000, output=10),
            row(
                arm="partial",
                source="2",
                model="deepseek-standard",
                inputs=1000,
                output=10,
            ),
            row(arm="solo", source="3", inputs=1000, output=10),
            row(arm="extra", source="4", inputs=1000, output=10),
        ]
        summary = parent_cost.summarize(rows)["x"]
        self.assertFalse(summary["complete"])
        self.assertAlmostEqual(
            summary["delegated_usd"], float(parent_cost.priced(rows)[0]["usd"])
        )
        self.assertAlmostEqual(
            summary["broad_usd"],
            summary["delegated_usd"] + float(parent_cost.priced(rows)[3]["usd"]),
        )
        self.assertGreater(summary["partial_usd"], 0)


if __name__ == "__main__":
    unittest.main()
