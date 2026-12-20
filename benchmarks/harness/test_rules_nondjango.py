"""Offline screen and assignment checks for the non-Django replication."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import rules_nondjango as trial


class NonDjangoTest(unittest.TestCase):
    def test_population(self):
        rows = trial.load(trial.exp.run.swe.DEFAULT_PARQUET)
        self.assertEqual(len(rows), 36)
        self.assertEqual(
            {x["repo"] for x in rows.values()}, {"sphinx-doc/sphinx", "sympy/sympy"}
        )
        plan = list(trial.exp.schedule(rows))
        self.assertEqual(len(set(map(tuple, plan))), 216)
        self.assertEqual(sum(a == "both" for _, _, a in plan[::2]), 54)

    def test_controls(self):
        with trial.SCREEN.open() as stream:
            valid = next(r for r in csv.DictReader(stream) if r["verified"] == "True")
        with TemporaryDirectory() as d:
            path = Path(d) / "screen.csv"
            with patch.object(trial, "SCREEN", path):
                for rows in (
                    [dict(valid, gold_rc="1")],
                    [dict(valid, base_failed="0")],
                    [dict(valid, gold_preserved="0")],
                    [valid] * 2,
                    [valid] * 1000,
                ):
                    with path.open("w") as out:
                        w = csv.DictWriter(out, fieldnames=list(valid))
                        w.writeheader()
                        w.writerows(rows)
                    with self.assertRaises(ValueError):
                        trial.load(trial.exp.run.swe.DEFAULT_PARQUET)
