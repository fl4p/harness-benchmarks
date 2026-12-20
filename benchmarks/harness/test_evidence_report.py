import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import evidence_report as er
import evidence_run as run


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(
                task=task,
                arm=arm,
                requests=req,
                tools=1,
                observed_usd=0.01,
                passed=int(arm == "review"),
                after_write=1,
            )
            for task, req in (("x", 30), ("y", 29))
            for arm in er.evidence_stats.ARMS
        ]

    def test_selective(self):
        result = er.policy(self.rows)
        self.assertEqual(result["flagged"], ["x"])
        self.assertEqual(result["requests"], 89)
        self.assertEqual(result["passed"], 1)
        self.assertAlmostEqual(result["usd"], 0.03)
        self.rows[3]["after_write"] = 0
        self.assertEqual(er.policy(self.rows)["passed"], 2)

    def test_missing_duplicate(self):
        for rows in (self.rows[:-1], self.rows + self.rows):
            with self.assertRaises(ValueError):
                list(er.strategies(rows))

    def test_malformed_price(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "input.csv"
            f.write_text(
                'task,arm,passed,requests,tools,usd\nx,both,0,2,1,1\nx,evidence,0,2,1,1\nx,review,1,4,2,"1'
            )
            with self.assertRaisesRegex(ValueError, "malformed CSV"):
                er.evidence_stats.load(f)

    def test_apply_only_to_review(self):
        with (
            patch.object(run, "start_checkout"),
            patch.object(run.subprocess, "run") as call,
        ):
            run.start("worker", {}, "vol")
            call.assert_not_called()
            token = run.source.set(b"patch")
            try:
                run.start("review", {}, "vol")
            finally:
                run.source.reset(token)
            self.assertEqual(call.call_args.kwargs["input"], b"patch")
            self.assertTrue(call.call_args.kwargs["check"])
            self.assertIn("review", call.call_args.args[0])
            self.assertIn("apply", call.call_args.args[0])
