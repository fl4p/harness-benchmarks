"""Offline checks for the two paired Pi review comparisons."""

import csv
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

import hard_reviews as hr
import hard_review_summary as summary


class HardReviews(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_schedule(self):
        for jobs, count in ((hr.plan(), 7), (hr.hard_cases.plan(), 8)):
            self.assertEqual(len(jobs), 4 * count)
            for name in {j["task"] for j in jobs}:
                family = [j for j in jobs if j["task"] == name]
                self.assertEqual(len(family), 4)
                a, b, c, d = family
                self.assertEqual({a["arm"], b["arm"]}, set(hr.ARMS))
                self.assertEqual((a["arm"], b["arm"]), (d["arm"], c["arm"]))
                self.assertEqual(hr.brief(a), hr.brief(d))
                self.assertEqual(hr.workspace(self.root, a), hr.workspace(self.root, b))
                if "fixed" in a:
                    self.assertNotEqual(a["fixed"], c["fixed"])
                    self.assertNotEqual(
                        hr.workspace(self.root, a), hr.workspace(self.root, c)
                    )

    def test_blind_join_and_alarms(self):
        jobs = hr.hard_cases.plan()[:2]
        rows = []
        for job in jobs:
            out = hr.path(self.root, job)
            out.mkdir(parents=True)
            data = f"Finding {job['order']}\r\nwith examples\r"
            (out / "answer").write_text(data)
            rows.append(dict(**job, answer_sha256=hr.digest(data.encode())))
        hr.blind(self.root, jobs)
        records = json.loads((self.root / "blind.json").read_text())
        self.assertEqual(set(records[0]), {"task", "id", "text"})
        grades = self.root / "grades"
        labels = {r["id"]: hr.hard_cases.TARGETS[r["task"]] for r in records}
        grades.write_text(json.dumps(labels))
        out = io.StringIO()
        with redirect_stdout(out):
            hr.export(self.root, rows, grades)
        for row in csv.DictReader(io.StringIO(out.getvalue())):
            self.assertEqual(
                (row["hits"], row["alarms"], row["possible"]), ("0", "1", "0")
            )
        grades.write_text("{}")
        with self.assertRaises(ValueError):
            hr.export(self.root, rows, grades)
        grades.write_text(json.dumps(labels))
        rows[0]["answer_sha256"] = "changed"
        with self.assertRaises(ValueError):
            hr.export(self.root, rows, grades)

    def test_summary(self):
        path = self.root / "scores.csv"

        def write(rows):
            with path.open("w") as file:
                writer = csv.DictWriter(file, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)

        rows = [
            dict(
                suite="example",
                task="a",
                repeat=1,
                arm=arm,
                possible=1 - f,
                hits=int(arm == "native") * (1 - f),
                alarms=f,
                seconds=1 + f,
                tools=1,
                requests=1,
                input=10,
                cached=3,
                output=8,
                reasoning=1,
                estimated_usd=1 + f,
                fixed=f,
            )
            for f in (0, 1)
            for arm in summary.ARMS
        ]
        write(rows)
        (report,) = summary.summarize(summary.load(path))
        m = report["arms"]["native"]
        self.assertEqual(
            (m["hits"], m["alarms"], m["possible"], m["usd_per_hit"]), (1, 1, 1, 3)
        )
        self.assertEqual(m["tokens"], dict(input=20, cached=6, output=16, reasoning=2))
        self.assertEqual(report["families"]["a"]["native"], (1, 3))
        self.assertEqual(summary.sign_flip_p([1, 1, 1]), 0.25)
        self.assertEqual(summary.sign_flip_p([1, -1, 0]), 1)
        for bad in [
            rows[:-1],
            rows[:2],
            rows + rows[:1],
            [dict(rows[0], hits=2), *rows[1:]],
            [dict(rows[0], estimated_usd="NaN"), *rows[1:]],
        ]:
            write(bad)
            with self.assertRaises(ValueError):
                summary.load(path)


if __name__ == "__main__":
    unittest.main()
