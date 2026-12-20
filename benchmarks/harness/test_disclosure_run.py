"""Offline checks for disclosure and review arms. No model or Git history needed."""

from pathlib import Path
import tempfile
import unittest
import disclosure_audit as audit
from types import SimpleNamespace
import disclosure_run as run
import disclosure_review as review


class ProtocolTest(unittest.TestCase):
    def test_pairs(self):
        order = run.jobs()
        self.assertEqual(order, run.jobs())
        self.assertEqual(len(order), len(set(order)))
        self.assertEqual(set(order), {(k, a) for k in run.KEYS for a in run.ARMS})
        for i in range(0, len(order), 2):
            self.assertEqual(order[i][0], order[i + 1][0])
            self.assertNotEqual(order[i][1], order[i + 1][1])
            self.assertGreaterEqual(len(run.cases.TASKS[order[i][0]]["hidden"]), 2)

    def test_prompt(self):
        f = SimpleNamespace(brief="Fix the conversion.")
        self.assertNotIn(run.SECOND, run.prompt(f, False))
        self.assertIn(run.SECOND, run.prompt(f, True))
        self.assertTrue(run.prompt(f, True).startswith(run.prompt(f, False)))

    def test_coverage_decision(self):
        self.assertTrue(review.finding("**FINDING** Example"))
        self.assertFalse(review.finding("CLEAR. No FINDING."))
        for bad in ["", "possibly CLEAR", "FINDINGS"]:
            with self.assertRaises(ValueError):
                review.finding(bad)

    def test_bytecode_isolated(self):
        files = {"src/mod.py": b"", "tests/test_file.py": b"", "src/no.pyc": b""}
        raw = dict(files)
        raw["src/__pycache__/mod.cpython-311.pyc"] = b"bad"
        self.assertEqual(run.source_files(raw), files)
        self.assertNotEqual(raw, files)

    def test_snapshot_rejects_source_change(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root)
            files = {"src/parser.py": b"return_value = 1"}
            run.r.h.write(out / "checks", files)
            audit.compare_snapshot(out, files)
            with self.assertRaisesRegex(ValueError, "differs"):
                audit.compare_snapshot(out, {"src/parser.py": b"return_value = 2"})
            with self.assertRaisesRegex(ValueError, "differs"):
                audit.compare_snapshot(out, {})

    def test_review_uses_final_green_submission(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            first = root / "upfront/first"
            first.mkdir(parents=True)
            green = [{"failure": None}, {"failure": None}]
            run.r.save(first / "results", green)
            self.assertEqual(review.source(root), first)
            retry = root / "upfront/retry"
            retry.mkdir()
            run.r.save(retry / "results", [{"failure": "broken"}, green[1]])
            with self.assertRaisesRegex(ValueError, "No green"):
                review.source(root)
            run.r.save(retry / "results", green)
            self.assertEqual(review.source(root), retry)
