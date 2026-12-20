import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from deepseek_effort import load, compare, components, HASHES
from pi_effort_report import summarize


def sample():
    return [
        dict(
            task=str(t),
            effort=e,
            passed="1",
            status="completed",
            test_edit="0",
            prompt=str(t),
            estimated_usd="1" if e == "low" else "2",
            requests="1",
            metered="1",
            tools="1",
            input="10",
            cached="5",
            output="3",
            reasoning="2",
            seconds="3",
        )
        for t in range(30)
        for e in ("low", "high")
    ]


class EffortTests(unittest.TestCase):
    def test_digest(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "file"
            p.write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "Wrong release"):
                load(p, HASHES[0])

    def test_cost_ratio(self):
        x = np.zeros((2, 2, 9))
        x[:, :, 2] = 3
        x[:, :, 1] = [[3, 3], [1, 2]]
        x[:, :, 0] = [[2, 5], [2, 5]]
        x[0, 0, 3] = 2
        report = compare(x, np.array([[1, 1], [2, 0], [0, 2]]))
        self.assertEqual(report["saving_pct"], 50)
        self.assertEqual(report["low_including_excluded_per_pass"], 1.5)
        self.assertEqual(components(x)["both3_pairs"], 1)

    def test_paired(self):
        r = summarize(sample(), 30)
        self.assertEqual(r["saving_interval"], [50, 50])
        self.assertEqual(r["paired_p"], 1)

    def test_incomplete(self):
        rows = sample()
        for bad in [rows[:-1], rows + rows[:1]]:
            with self.assertRaises(ValueError):
                summarize(bad, 30)
        rows[0]["prompt"] = "changed"
        with self.assertRaises(ValueError):
            summarize(rows, 30)

    def test_timeout(self):
        rows = sample()
        rows[0].update(status="timeout", metered="0", estimated_usd="")
        with self.assertRaises(ValueError):
            summarize(rows, 30)
        rows[0]["passed"] = "0"
        r = summarize(rows, 30)
        self.assertIsNone(r["saving_pct"])
        self.assertEqual(r["high_only"], 1)
        self.assertEqual(r["low"]["passed"], 29)
