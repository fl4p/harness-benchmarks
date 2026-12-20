"""Offline corruption tests for the neighboring check experiment."""

import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import neighbor_run as nr


class NeighborEvidenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wave = Path(tmp.name) / "wave"
        (self.wave / "baseline").mkdir(parents=True)
        self.task = "sympy__sympy-1"
        self.path = self.wave / "baseline" / (self.task + ".patch")
        self.path.touch()
        self.row = dict(
            instance_id=self.task,
            verified="True",
            control_ok="True",
            base_rc="1",
            gold_rc="0",
            f2p="1",
            base_failed="1",
            gold_passed="1",
            p2p="1",
            base_preserved="1",
            gold_preserved="1",
            base_commit="abc",
            untouched_sha256=nr.hs.digest(self.path),
        )

    def load(self, *rows):
        with (self.wave / "roster.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=self.row)
            writer.writeheader()
            writer.writerows(rows)
        data = {self.task: dict(fail_to_pass=["a"], pass_to_pass=["b"])}
        meta = {self.task: dict(base_commit="abc")}
        with (
            patch.object(nr, "candidates", return_value=(data, meta)),
            patch.object(nr.exp, "configure"),
            patch.object(nr.exp, "load"),
            patch.object(nr.exp, "manifest"),
            patch.object(nr.exp, "ARMS"),
            patch.dict(nr.exp.PROMPTS),
        ):
            return nr.configure(self.wave)(None)

    def test_control_evidence(self):
        self.assertEqual(list(self.load(self.row)), [self.task])
        with self.assertRaisesRegex(ValueError, "No verified"):
            self.load(dict(self.row, verified="False"))
        with self.assertRaisesRegex(ValueError, "Invalid control"):
            self.load(self.row, self.row)
        for changes in (
            dict(base_commit="def"),
            dict(control_ok="False"),
            dict(gold_preserved="0"),
            dict(base_failed="10000"),
        ):
            with (
                self.subTest(changes=changes),
                self.assertRaisesRegex(ValueError, "Invalid control"),
            ):
                self.load(dict(self.row, **changes))

    def test_dirty_baseline_even_with_matching_hash(self):
        self.path.write_text("changed")
        with self.assertRaisesRegex(ValueError, "Invalid control"):
            self.load(dict(self.row, untouched_sha256=nr.hs.digest(self.path)))

    def test_altered_dataset(self):
        (self.wave / "subset.json").write_text("{}")
        (self.wave.parent / "fresh.parquet").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Unexpected source dataset"):
            nr.candidates(self.wave)
