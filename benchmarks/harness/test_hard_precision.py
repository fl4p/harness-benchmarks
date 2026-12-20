"""Offline regression tests for the follow-up benchmark."""

import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import hard_precision as p
import hard_precision_summary as report
import hard_reviews as hr


class FollowupTests(unittest.TestCase):
    def test_check_cost_on_generator(self):
        rows = ({"seconds": "1", "estimated_usd": "0.25"} for _ in range(4))
        self.assertEqual(report.totals(rows), (4, 1))

    def test_effort_schedule(self):
        for jobs in [hr.plan(), hr.hard_cases.plan()]:
            paired = hr.effort_pair(jobs)
            for original, j in zip(jobs, paired, strict=True):
                self.assertEqual(original, dict(j, arm=original["arm"]))
                self.assertEqual(hr.brief(original), hr.brief(j))
                self.assertEqual(hr.setting(j)[0], "native")
                self.assertEqual(hr.setting(original), (original["arm"], "high"))
            for key in {j["task"] for j in paired}:
                a, b, c, d = [hr.setting(j)[1] for j in paired if j["task"] == key]
                self.assertEqual({a, b}, {"low", "high"})
                self.assertEqual((a, b), (d, c))

    def test_claim_units(self):
        self.assertEqual(p.split("hold", "CLEAN\n"), [])
        self.assertEqual(
            p.split("audit_rank", "- **No truth leak**\n- risk\n"), ["- risk"]
        )
        self.assertEqual(
            p.split(
                "audit_support",
                "## Findings\n### 1. Issue\n1. Repro\n## Finding 2 — More",
            ),
            ["### 1. Issue\n1. Repro", "## Finding 2 — More"],
        )
        self.assertEqual(
            p.split("status", "**Defect**\n- trigger\n- effect"),
            ["**Defect**\n- trigger\n- effect"],
        )

    def test_second_check_is_per_original_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            jobs = hr.plan()[:2]
            group = {"one": [(d, j, i, f"risk {i}") for j in jobs for i in [1, 2]]}
            with (
                patch.object(p, "groups", return_value=group),
                patch.object(p, "matches", return_value={"C0101": "K1"}),
            ):
                full = list(p.prepare(d, d))
                self.assertEqual(len(full), 1)
                extra = list(p.prepare(d, d, True))
                self.assertEqual(len(extra), 2)
                self.assertNotIn("C0101", "".join(x[2] for x in extra))
                self.assertEqual(sum(body.count("risk ") for _, _, body in extra), 3)

    def test_verdict_integrity(self):
        token = "C0102"
        valid = token + "|S|func|evidence"
        self.assertEqual(
            p.parse_checks(valid, [token]), {token: ("S", "func|evidence")}
        )
        for bad in [
            "",
            valid + "\n" + valid,
            valid.replace(token, "C9999"),
            token + "|S|",
            token + "|M|text",
            valid + "\nC0101|S|more",
        ]:
            with self.assertRaises(ValueError):
                p.parse_checks(bad, [token])


if __name__ == "__main__":
    unittest.main()
