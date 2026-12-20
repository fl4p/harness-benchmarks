"""Offline cross-table checks for the supplemental comparisons."""

import csv
import json
from pathlib import Path
import tempfile
import unittest

import boundary_pi_report as pi
from boundary_report import digest, metrics
from boundary_summary import repeat_outcomes
import repair_effort_report as prior


class WorkerRepeat(unittest.TestCase):
    def test_pairs_by_issue_and_excludes_unsampled_tasks(self):
        baseline = dict(a=True, b=False, c=True, d=False, e=True, unused=True)
        repeat = [dict(task=t, passed=t in "bce") for t in "edcba"]
        self.assertEqual(
            repeat_outcomes(repeat, baseline),
            dict(previous=3, both_pass=2, both_fail=1, gained=1, lost=1),
        )


class PiReport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "pi.csv"
        self.rows = []
        self.originals = {
            x["task"]: x for x in prior.load_csv(prior.DATA) if x["stage"] == "low"
        }
        for t, r in self.originals.items():
            s = dict(run_id="supplement-" + t, estimated_usd=0.01, seconds=12)
            self.rows.append(
                dict(
                    task=t,
                    patch=r["patch"],
                    decision="clear",
                    gate="clear",
                    witness="",
                    replay_s=0,
                    pi_passed="",
                    self_passed="",
                    **metrics("review", s),
                    **metrics("pi", {}),
                    **metrics("self", {}),
                )
            )

    def score(self, attempts=None):
        with self.out.open("w", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=self.rows[0])
            writer.writeheader()
            writer.writerows(self.rows)
        self.out.with_suffix(".json").write_text(
            json.dumps(
                dict(
                    csv=digest(self.out),
                    previous=digest(pi.previous.DATA),
                    experiment=dict(attempts=attempts or digest(prior.DATA)),
                )
            )
        )
        return pi.analyze(self.out)

    def test_accounting(self):
        score = self.score()
        self.assertEqual(score["launches"], 36)
        self.assertAlmostEqual(score["incremental_usd"], 0.36)
        self.assertAlmostEqual(
            score["self"]["usd"],
            sum(a["estimated_usd"] for a in self.originals.values()) + 0.36,
        )
        self.assertEqual(score["pi"], score["self"])

    def test_stale_attempts_or_unused_cost(self):
        with self.assertRaisesRegex(ValueError, "changed Pi data"):
            self.score("stale")
        self.rows[0]["pi_estimated_usd"] = 100
        with self.assertRaisesRegex(ValueError, "unused Pi"):
            self.score()

    def test_historical_launch(self):
        r = self.rows[0]
        r["review_run_id"] = self.originals[r["task"]]["run_id"]
        with self.assertRaisesRegex(ValueError, "repeated"):
            self.score()

    def test_false_routing(self):
        self.rows[0].update(decision="flag", witness="green", gate="flag")
        with self.assertRaisesRegex(ValueError, "witness"):
            self.score()


if __name__ == "__main__":
    unittest.main()
