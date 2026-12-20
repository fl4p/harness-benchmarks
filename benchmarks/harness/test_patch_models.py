import unittest
from unittest.mock import patch

import patch_models
import patch_models_score as score
import price
from patch_score import read


def sample():
    rows = []
    for i, job in enumerate(patch_models.schedule(), 1):
        case, fixed = job["patch"].split("-")
        row = dict(
            status="done",
            answer_sha256="b" * 64,
            order=i,
            case=case,
            fixed=fixed,
            rep=job["rep"],
            model=job["model"],
            inputs=100,
            cached=0,
            output=5,
            cache_write=0,
            calls=1,
            wall_s=1,
            matches="",
            findings=0,
        )
        row.update(price.price(row))
        rows.append(row)
    return rows


class PatchModelTests(unittest.TestCase):
    def setUp(self):
        # The synthetic scorecards use only the archived FreeHand rows. Keep
        # validation of the live launcher's source tree in the integration run.
        path = patch_models.BASE
        baseline = read(path.with_name("patch-review-manifest.json"))
        self.assertEqual(patch_models.digest(path), baseline["scores_sha256"])
        self.enterContext(
            patch.object(patch_models, "sources", return_value=({}, baseline))
        )

    def test_complement(self):
        rows = sample()
        for row in rows:
            if row["model"] == "luna" and row["case"] == "ownership":
                row.update(
                    matches="sparse overlap" if row["fixed"] == "0" else "sparse",
                    findings=2,
                )
            if (
                row["model"] == "glm"
                and row["case"] == "uncertainty"
                and row["fixed"] == "0"
            ):
                row.update(matches="slope", findings=1)
        totals = score.report(rows)
        self.assertEqual(len(totals["astra"]["hits"]), 11)
        self.assertEqual(totals["luna"]["new"], {"overlap"})
        self.assertEqual(totals["luna"]["extra"], {(1, "overlap"), (2, "overlap")})
        self.assertEqual(totals["luna"]["alarms"], {(1, "sparse"), (2, "sparse")})
        self.assertEqual(totals["glm"]["extra"], {(1, "slope")})
        self.assertIsNone(totals["glm"]["per_new"])
        self.assertIsNone(totals["opus"]["per_extra"])

    def test_missing_and_duplicate(self):
        rows = sample()
        for broken in (rows[:-1], rows[:48], [], rows[:1] + rows[:-1], rows + rows):
            with self.assertRaises(ValueError):
                score.report(broken)

    def test_unverified(self):
        for key, bad in [
            ("wall_s", [0, -1, -1e10, float("nan"), float("inf")]),
            ("output", [0, -1, -10000]),
            ("usd", ["0", "1e10"]),
            ("calls", [0, -1]),
            ("findings", [-1, -9999]),
            ("model", ["astra", "unknown"]),
        ]:
            for val in bad:
                rows = sample()
                rows[-1][key] = val
                with self.subTest(key=key, val=val), self.assertRaises(ValueError):
                    score.report(rows)

    def test_timeout_is_unanswered(self):
        rows = sample()
        r = rows[0]
        r.update(status="timeout", wall_s=240, findings="", answer_sha256="")
        stats = score.report(rows)[r["model"]]
        self.assertEqual(len(stats["timeouts"]), 1)
        self.assertEqual(stats["hits"], set())
        for field, value in (
            ("findings", 0),
            ("wall_s", 239),
            ("wall_s", 1),
            ("status", "unknown"),
            ("matches", "zero"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                score.report([{**r, field: value}, *rows[1:]])

    def test_missing_grade(self):
        rows = {"one": {"patch": "recovery-0", "status": "done"}}
        reports = {"one": {"text": "a concrete issue"}}
        for grades in ({}, {"one": [[], 0]}, {"one": [["slope"], 1]}):
            with self.assertRaises(ValueError):
                list(score.grade(rows, reports, grades))


if __name__ == "__main__":
    unittest.main()
