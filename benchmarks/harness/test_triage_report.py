"""Small offline routing counterexamples."""

from pathlib import Path
import tempfile
import unittest

import triage_report as report
from triage_rules import signals, caveat


def attempt(t, low, high, selected):
    return dict(
        task=t,
        low=low,
        high=high,
        low_usd=1.0,
        high_usd=3.0,
        low_s=7.0,
        high_s=13.0,
        check_s=2.0,
        flags={"public_issue": selected, "long_output": selected},
    )


class Triage(unittest.TestCase):
    def setUp(self):
        self.rows = [
            attempt("gain", False, True, True),
            attempt("loss", True, False, True),
            attempt("miss", False, True, False),
            attempt("kept", True, True, False),
        ]

    def test_selected_retry_pays_both_and_can_regress(self):
        p = report.policy(self.rows, "long_output", draws=20)
        self.assertEqual(
            (p["selected"], p["caught"], p["gained"], p["lost"]), (2, 1, 1, 1)
        )
        self.assertEqual((p["passed"], p["usd"], p["seconds"]), (2, 10, 54))
        self.assertEqual(p["ratio"], 2.5)
        self.assertEqual(report.policy(self.rows, "public_issue", 20)["seconds"], 62)

    def test_standalone_and_perfect_detection(self):
        p = report.policy(self.rows, "high", 20)
        self.assertEqual((p["passed"], p["usd"], p["seconds"]), (3, 12, 52))
        self.rows[2]["high"] = False
        detection = report.policy(self.rows, "perfect_detection", 20)
        recoveries = report.policy(self.rows, "only_recoveries", 20)
        self.assertEqual((detection["passed"], detection["usd"]), (3, 10))
        self.assertEqual((recoveries["passed"], recoveries["usd"]), (3, 7))

    def test_boundaries(self):
        r = signals(tools=25, output=16000, reasoning=12000, uncached=64000, files=2)
        self.assertFalse(r.pop("few_tools"))
        self.assertTrue(all(r.values()))
        self.assertFalse(
            any(
                signals(
                    tools=10, output=15999, reasoning=11999, uncached=63999, files=1
                ).values()
            )
        )
        self.assertTrue(caveat("Unable to run tests"))
        self.assertTrue(caveat("0 errors"))
        self.assertFalse(caveat("All tests passed."))

    def test_rematching_stays_within_tasks(self):
        rows = [
            attempt(t, True, i == 1 and t == "t", i == 1)
            | dict(repeat=i, high_id=f"{t}{i}")
            for t in ("t", "u")
            for i in (1, 2, 3)
        ]
        x = report.rematch(rows)
        self.assertEqual(sorted(r["passed"] for r in x), [4, 4, 4, 4, 5, 5])

    def test_missing_grade(self):
        for v in ("", None, "unknown", "1"):
            with self.assertRaises(ValueError):
                report.boolean(v)

    def test_edited_pair(self):
        with tempfile.TemporaryDirectory() as work:
            p = Path(work) / "data.csv"
            p.write_text("changed")
            p.with_suffix(".json").write_text('{"csv":"incorrect"}')
            with self.assertRaisesRegex(ValueError, "changed data"):
                report.load(p)
