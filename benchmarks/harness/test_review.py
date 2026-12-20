"""Offline checks for the review benchmark. No clients or credentials required."""

from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import review
from review_cases import CASES


class ReviewTests(unittest.TestCase):
    def test_all_pairs_calibrate(self):
        review.calibrate()
        for case in CASES:
            with self.subTest(case=case.name):
                before, after = [review.files(case, fixed) for fixed in (False, True)]
                self.assertNotEqual(
                    before.pop("candidate.py"), after.pop("candidate.py")
                )
                self.assertEqual(before, after)
                self.assertEqual(
                    json.loads(before["inputs.json"]), [a for a, _ in case.examples]
                )

    def test_public_smoke(self):
        with tempfile.TemporaryDirectory() as folder:
            for case in CASES:
                for fixed in (True, False):
                    for name, contents in review.files(case, fixed).items():
                        (Path(folder) / name).write_text(contents)
                    subprocess.run(
                        [sys.executable, "-B", "test_public.py"], cwd=folder, check=True
                    )

    def test_known_bad_and_control(self):
        case = next(c for c in CASES if c.name == "slope-bound")
        for index in (1, 3, 4):  # finite underbound, singularity, beyond singularity
            witness = dict(
                verdict="bug",
                index=index,
                actual=True,
                expected=False,
                severity="P1",
                reason="The slope bound omits the feedback term.",
            )
            self.assertEqual(
                review.grade(case, False, json.dumps(witness)), ("tp", True)
            )
            self.assertEqual(
                review.grade(case, True, json.dumps(witness)), ("unsupported", None)
            )
            for bad in (
                dict(index=-1),
                dict(index=9999),
                dict(index=0),
                dict(actual=1),
                dict(expected=0),
                dict(actual=False),
            ):
                self.assertEqual(
                    review.grade(case, False, json.dumps(witness | bad)),
                    ("unsupported", None),
                )
            witness["severity"] = "P2"
            self.assertEqual(
                review.grade(case, False, json.dumps(witness)), ("tp", False)
            )

    def test_invalid_is_never_clean(self):
        for bad in (
            "",
            None,
            "[]",
            "clean",
            '{"verdict":"clean","extra":0}',
            '{"verdict":"bug","verdict":"clean"}',
            '{"verdict":"bug"}',
            '{"verdict":"bug","index":true,"severity":"P1","actual":true,"expected":false,"reason":"x"}',
        ):
            for fixed in (False, True):
                self.assertEqual(review.grade(CASES[0], fixed, bad), ("invalid", None))
        for fixed, expected in [(False, "miss"), (True, "tn")]:
            self.assertEqual(
                review.grade(CASES[0], fixed, '{"verdict":"clean"}'), (expected, None)
            )

    def test_balanced_reproducible_plan(self):
        def schedule(seed):
            return [
                (c.name, f, m, r)
                for c, f, m, r in review.plan(CASES, ["luna", "astra"], 3, seed)
            ]

        jobs = schedule(1)
        self.assertEqual(jobs, schedule(1))
        self.assertNotEqual(jobs, schedule(2))
        self.assertEqual(len(set(jobs)), 240)
        self.assertEqual(set(Counter((f, m, r) for _, f, m, r in jobs).values()), {20})


if __name__ == "__main__":
    unittest.main()
