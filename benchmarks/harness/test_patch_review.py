"""Offline checks for trial balance, blinded grading and reporting."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

import patch_cases
import patch_review
import patch_score
import price


class PatchTests(unittest.TestCase):
    def test_schedule(self):
        plan = list(patch_review.schedule(2, 1217))
        self.assertEqual(len(plan), 72)
        self.assertEqual(len(set(plan)), 72)
        self.assertEqual(plan, list(patch_review.schedule(2, 1217)))
        self.assertNotEqual(plan, list(patch_review.schedule(2, 1218)))
        self.assertEqual(set(patch_score.CODES), {c.name for c in patch_cases.PATCHES})
        for case in patch_cases.PATCHES:
            self.assertEqual(len(patch_score.CODES[case.name]), len(case.targets))
        self.assertEqual(
            len({t for codes in patch_score.CODES.values() for t in codes}), 10
        )

    def test_bad_grade(self):
        for bad in (
            None,
            [[]],
            [["sparse"], 1],
            [["decimal", "decimal"], 2],
            [["decimal"], 0],
            [[], True],
            [[], -1],
            [[], -100000],
        ):
            with self.assertRaises(ValueError):
                patch_score.validate_grade("recovery", bad)
        with self.assertRaises(ValueError):
            json.loads('{"a":[[],0],"a":[[],1]}', object_pairs_hook=patch_score.unique)

    def test_fingerprint_includes_code_and_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "change.diff").write_text("a")
            (work / "src").mkdir()
            (work / "src/package.py").write_text("old")
            before = patch_cases.fingerprint(work)
            (work / "src/package.py").write_text("new")
            after = patch_cases.fingerprint(work)
            self.assertNotEqual(before, after)
            (work / "change.diff").write_text("b")
            self.assertNotEqual(after, patch_cases.fingerprint(work))

    def test_missing_and_duplicate_rows_fail(self):
        rows = []
        for key, rep, client in patch_review.schedule(1, 1):
            case, fixed = key.split("-")
            row = dict(
                case=case,
                fixed=int(fixed),
                rep=rep,
                client=client,
                wall_s=1,
                matches="",
                findings=0,
                inputs=100,
                cached=0,
                output=5,
                cache_write=0,
            )
            row["usd"] = price.price(dict(row, model="astra"))["usd"]
            rows.append(row)
        with redirect_stdout(io.StringIO()):
            patch_score.report(rows, 1)
            with self.assertRaises(ValueError):
                patch_score.report(rows, 2)
            for bad in (
                [],
                rows[:-1],
                rows + [rows[0]],
                rows[:1] * len(rows),
                [dict(rows[0], wall_s=float("nan"))] + rows[1:],
                [dict(rows[0], usd="0")] + rows[1:],
            ):
                with self.assertRaises(ValueError):
                    patch_score.report(bad, 1)


if __name__ == "__main__":
    unittest.main()
