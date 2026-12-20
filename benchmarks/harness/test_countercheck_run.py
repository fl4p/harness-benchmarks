"""Offline checks for review isolation, ordering and recorded evidence."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import countercheck_run as run


class ReviewDesign(unittest.TestCase):
    def test_schedule(self):
        ids = [str(i) for i in range(20)]
        plan = run.schedule(ids)
        self.assertEqual(plan, run.schedule(reversed(ids)))
        self.assertEqual(len(plan), 40)
        self.assertEqual(len(set(plan)), 40)
        for i in range(0, 40, 2):
            self.assertEqual(plan[i][0], plan[i + 1][0])
            self.assertEqual(plan[i][1], run.ARMS[(i // 2) % 2])
            self.assertNotEqual(plan[i][1], plan[i + 1][1])

    def test_no_hidden_or_other_arm_evidence(self):
        issue = dict(
            repo="a/b",
            problem_statement="original",
            patch="secret diff",
            test_patch="hidden check",
        )
        for stage in ("review", "revise"):
            texts = [run.prompt(issue, stage, a, "own feedback") for a in run.ARMS]
            for text in texts:
                self.assertIn("original", text)
                self.assertNotIn("secret diff", text)
                self.assertNotIn("hidden check", text)
                self.assertEqual("own feedback" in text, stage == "revise")
            self.assertEqual(texts[0] == texts[1], stage == "revise")

    def test_verdict(self):
        for text in ("CLEAR\nNo defect", "No DEFECT", "", "CLEAR\nDEFECT"):
            self.assertFalse(run.flagged(text))
        for text in ("DEFECT\nx", "**DEFECT**\nx"):
            self.assertTrue(run.flagged(text))

    def test_reject_changed_state_and_patch(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder) / "task" / "probe"
            f.mkdir(parents=True)
            for name in ("before.patch", "model.patch"):
                (f / name).write_text("patch")
            (f / "task.txt").write_text("review")
            (f / "worker.json").write_text(json.dumps(dict(stats={}, rc=0)))
            (f / "state.json").write_text(
                json.dumps(dict(before_files=["x"], files=["x"], tests=False))
            )
            row = dict(
                task="task",
                arm="probe",
                modified=False,
                files=["x"],
                tests=False,
                hashes=run.digest_files(f),
                start_sha="sha",
                stats={},
                rc=0,
                wire={},
                meter={},
            )
            with (
                patch.object(run.exp, "audit", return_value={}),
                patch.object(run.field_report, "trace", return_value={}),
            ):
                (f / "result.json").write_text(json.dumps(row))
                run.verify(f, "review", "sha")
                (f / "result.json").write_text(json.dumps(dict(row, modified=True)))
                with self.assertRaises(ValueError):
                    run.verify(f, "review", "sha")
                (f / "result.json").write_text(json.dumps(row))
                (f / "model.patch").write_text("corrupted")
                with self.assertRaises(ValueError):
                    run.verify(f, "review", "sha")
