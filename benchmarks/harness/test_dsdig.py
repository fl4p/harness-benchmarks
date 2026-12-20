"""Offline checks for the matched-48 coding sample."""

import shutil
import unittest

import dsdig_tasks
import paired
import tune


class DsdigFixtures(unittest.TestCase):
    def test_isolated_sample(self):
        cases = tune.suite("dsdig")
        self.assertEqual(len(cases), 4)
        self.assertEqual(
            len({r["chart"] for pair in dsdig_tasks.DATA.values() for r in pair}), 8
        )
        self.assertEqual(len(tune.suite("original")), 30)
        for case in cases:
            public, held = dsdig_tasks.DATA[case["name"].removeprefix("dsdig-")]
            self.assertIn(repr(public["a"]), case["files"]["test_public.py"])
            self.assertIn(repr(held["a"]), case["hidden"])
            for text in [case["prompt"], *case["files"].values()]:
                self.assertNotIn(repr(held["a"]), text)
            self.assertNotIn(case, paired.SUITE)

    @unittest.skipUnless(shutil.which("sandbox-exec"), "requires macOS sandbox")
    def test_sandbox_grading(self):
        for case in dsdig_tasks.CASES:
            with self.subTest(case=case["name"]):
                paired.calibrate(case)


if __name__ == "__main__":
    unittest.main()
