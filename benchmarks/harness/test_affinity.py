"""Small offline examples for the cache attribution and live probe."""

import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import affinity_history as history
import affinity_probe as probe
import affinity_report as report


class CreditTest(unittest.TestCase):
    def test_patterns(self):
        observations = [
            (1700, 1570, 0.5),
            (2800, 1920, 1.1),
            (3500, 1570, 1.5),
            (4000, 670, 0.8),
            (9000, 0, 2.0),
            (14000, 1234, 3.8),
        ]
        counts = history.profile(observations)
        for label in ("zero", "older", "near", "step", "fixed", "other"):
            self.assertEqual(counts[label], 1)
        self.assertEqual(counts["long_zero"], 1)
        self.assertEqual(counts["long"], 2)
        self.assertEqual(counts["zero_delta"], 8870)
        self.assertEqual(counts["near_delta"], 0)
        self.assertEqual(counts["short_by_130"], 1)
        self.assertEqual(history.profile([(1700, 1571, 0.1)])["short_by_129"], 1)
        self.assertEqual(counts["older_delta"], 1800)
        for bad in [-1, 1701, 10**9]:
            with self.assertRaises(ValueError):
                history.profile([(1700, bad, 1)])

    @patch("affinity_probe.time.sleep")
    def test_header_scope_and_history(self, _):
        calls = []

        def record(key, headers, body):
            calls.append((headers, body))
            return {}

        for arm in ("plain", "affinity", "affinity"):
            probe.conversation(1, arm, "low", "unused", post=record)
        n = probe.TURNS
        self.assertEqual(len(calls), 3 * n)
        self.assertTrue(all(not h for h, _ in calls[:n]))
        self.assertNotEqual(calls[n][0], calls[2 * n][0])
        for offset in range(0, 3 * n, n):
            prev = []
            for j, (headers, body) in enumerate(calls[offset : offset + n]):
                if offset:
                    self.assertEqual(set(headers), {"x-session-affinity"})
                    self.assertEqual(headers, calls[offset][0])
                self.assertEqual(body["messages"][: len(prev)], prev)
                self.assertEqual(body["messages"][1:], calls[j][1]["messages"][1:])
                prev = body["messages"]
        self.assertNotEqual(calls[0][1]["messages"][0], calls[n][1]["messages"][0])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "probe.csv"
        self.rows = []
        for i, (effort, first) in enumerate(probe.schedule(4, 1), 1):
            for arm in sorted(probe.ARMS, key=lambda a: a != first):
                for turn in range(1, 7):
                    self.rows.append(
                        dict(
                            pair=i,
                            arm=arm,
                            effort=effort,
                            turn=turn,
                            input=turn * 1000,
                            cached=(turn - 1) * 1000 if arm == "plain" else 0,
                            output=20,
                            first_s=0.25,
                            seconds=1,
                        )
                    )

    def load(self, rows):
        with self.path.open("w", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=self.rows[0])
            writer.writeheader()
            writer.writerows(rows)
        return report.load(self.path, 4, 1)

    def test_paired_statistics(self):
        result = report.compare(self.load(self.rows), draws=100)
        self.assertEqual(result["plain"]["uncached"], 24000)
        self.assertEqual(result["affinity"]["zeros"], 20)
        self.assertEqual(result["plain"]["near"], 20)
        self.assertEqual(result["uncached"]["interval"], [250, 250])
        self.assertEqual(result["usd"]["higher"], 4)
        self.assertEqual(result["first_s"]["change_pct"], 0)

    def test_unmatched_and_invalid(self):
        with self.assertRaisesRegex(ValueError, "fresh history"):
            self.load([self.rows[0] | dict(cached=1000), *self.rows[1:]])
        with self.assertRaisesRegex(ValueError, "fresh history"):
            self.load([self.rows[0], self.rows[1] | dict(cached=1001), *self.rows[2:]])
        with self.assertRaises(ValueError):
            self.load(self.rows[:-1])
        for r in (
            dict(turn=1),
            dict(arm=self.rows[6]["arm"]),
            dict(input=2999),
            dict(cached=-1),
            dict(cached=10**9),
            dict(first_s="nan"),
            dict(seconds="inf"),
        ):
            with self.subTest(r=r), self.assertRaises(ValueError):
                self.load([self.rows[0], self.rows[1] | r, *self.rows[2:]])
