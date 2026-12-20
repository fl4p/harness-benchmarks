"""Offline regression checks for the recorded pairs."""

import contextlib
import csv
import io
from pathlib import Path
import tempfile
import shutil
import unittest

import docs_report

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples/docs-access"


class Audit(unittest.TestCase):
    def test_recorded(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            docs_report.compare([DATA / "run", DATA / "reverse"])
        self.assertIn("24 offline 24 passed", out.getvalue())
        self.assertIn("24 docs 24 passed", out.getvalue())

    def test_damage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            shutil.copytree(DATA / "run", root)
            path = root / "results.csv"
            with path.open() as f:
                rows = list(csv.DictReader(f))
            for key, bad in (
                ("metered", 0),
                ("seconds", 0),
                ("web_calls", 9999999),
                ("brief", "x"),
                ("cached", 10**12),
                ("estimated_usd", 1),
                ("outcome", "unverified"),
                ("run_id", rows[1]["run_id"]),
            ):
                with self.subTest(key=key):
                    with path.open("w") as f:
                        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                        writer.writeheader()
                        writer.writerows([{**rows[0], key: bad}, *rows[1:]])
                    with self.assertRaises(ValueError):
                        docs_report.compare([root, DATA / "reverse"])
