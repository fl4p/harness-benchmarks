"""Offline checks for matched policy accounting and follow-up eligibility."""

import unittest
from unittest.mock import patch

import revision_followup as study
import revision_report as report
import revision_run as runner
import worker_recovery as recovery


class Revision(unittest.TestCase):
    def test_schedule(self):
        jobs = runner.jobs()
        self.assertEqual(len(set(jobs)), 40)
        self.assertEqual(len({t["revision"] for t in runner.cases.TASKS.values()}), 20)
        self.assertEqual(len(set(study.eligible())), 34)
        for i in range(0, len(jobs), 2):
            self.assertEqual(jobs[i][0], jobs[i + 1][0])
            self.assertEqual({jobs[i][1], jobs[i + 1][1]}, {"low", "high"})
        self.assertEqual(recovery.source("low-feedback"), "low")
        self.assertEqual(recovery.route("low-feedback")["effort"], "high")

    def test_keep_nontriggered_costs(self):
        def row(task, passed, run, parent=None):
            return dict(
                task=task,
                passed=str(passed),
                run=run,
                parent=parent,
                estimated_usd=1,
                seconds=1,
                tools=1,
                requests=1,
                output=1,
                reasoning=1,
            )

        first = [row("A", 1, "a"), row("B", 0, "b"), row("C", 0, "c")]
        fix = row("B", 1, "r", "b")
        wins, totals = report.summarize(first, [fix])
        self.assertEqual(wins, {"A", "B"})
        self.assertEqual(totals["estimated_usd"], 4)
        for extra in [
            [fix, fix],
            [dict(fix, parent="c")],
            [dict(fix, task="A", parent="a")],
        ]:
            with self.assertRaises(ValueError):
                report.summarize(first, extra)

    def test_secondary_uses_only_starter(self):
        case = dict(
            revision="abc",
            module="public",
            hidden=["test_stable", "test_broken", "test_other"],
        )
        fixture = {
            "tests/test_public.py": b"def test_broken(): pass\ndef test_stable(): pass\ndef test_other(): pass"
        }
        with (
            patch.dict(study.cases.TASKS, {"k": case}),
            patch.object(
                study.r,
                "load",
                return_value={
                    "bad": {
                        "t::test_stable": True,
                        "t::test_other": False,
                        "t::test_broken": False,
                    }
                },
            ),
            patch.object(study.r.h, "tests", return_value=(fixture, [])),
        ):
            name, public = study.select(study.Path("."), "k")
        self.assertEqual(name, "test_broken")
        self.assertNotIn(b"test_other", public)
        self.assertNotIn(b"test_stable", public)
