import unittest

from acceptance_stats import analyze, ARMS
from acceptance_run import schedule, instructions


def sample(n=1):
    return [
        dict(
            task=str(i),
            arm=a,
            sha="a" * 64,
            start="a" * 64,
            script="b" * 64,
            full="0",
            direct="1",
            independent="1",
            invalid="0",
            review_usd="0",
            revision_usd="0.1",
            unmetered="0",
            requests="1",
            tools="2",
        )
        for i in range(n)
        for a in ARMS
    ]


class Acceptance(unittest.TestCase):
    def test_schedule(self):
        plan = schedule(map(str, range(20)))
        self.assertEqual(len(set(plan)), 60)
        self.assertEqual(plan, schedule(map(str, reversed(range(20)))))
        for i in range(3):
            for a in ARMS[-3:]:
                self.assertIn(sum(k == a for _, k in plan[i::3]), (6, 7, 8))

    def test_control(self):
        x = dict(repo="project", problem_statement="error")
        control = instructions(x, "alone", "secret feedback")
        self.assertNotIn("secret feedback", control)
        self.assertEqual(
            control.rsplit("\n", 1)[0],
            instructions(x, "probe", "defect").rsplit("\n", 1)[0],
        )

    def test_pairs(self):
        rows = sample(7)
        for r in rows:
            if r["task"] == "0":
                r.update(independent="", full="1")
            elif r["arm"] == "alone":
                r.update(independent="0")
        report = analyze(rows, 7)
        self.assertEqual(
            report["ordinary"]["independent"]["vs_alone"],
            dict(gains=6, losses=0, p=0.03125),
        )
        self.assertEqual(report["alone"]["independent"]["vs_initial"]["losses"], 6)
        self.assertEqual(report["alone"]["full"]["passed"], 1)
        self.assertEqual(report["ordinary"]["joint"]["passed"], 0)
        self.assertEqual(report["ordinary"]["joint"]["n"], 6)

    def test_incomplete(self):
        rows = sample()
        for bad in (rows[:-1], rows + rows[:1], []):
            with self.assertRaises(ValueError):
                analyze(bad, 1)

    def test_corrupt(self):
        for change in (
            dict(sha="short"),
            dict(start="c" * 64),
            dict(script="d" * 64),
            dict(independent=""),
            dict(invalid="1"),
            dict(revision_usd="NaN"),
            dict(full="1", direct="0"),
            dict(unmetered="2"),
        ):
            rows = sample()
            rows[-1].update(change)
            with self.assertRaises(ValueError):
                analyze(rows, 1)

    def test_study_inputs(self):
        import csv
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from acceptance_stats import study

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def write(name, rows):
                with (folder / (name + ".csv")).open("w") as stream:
                    writer = csv.DictWriter(stream, fieldnames=rows[0])
                    writer.writeheader()
                    writer.writerows(rows)

            rows = sample(20)
            write(
                "countercheck-inputs",
                [dict(task=str(i), patch_sha256="a" * 64) for i in range(20)],
            )
            controls = [
                dict(
                    task=str(i),
                    script="b" * 64,
                    eligible="1",
                    base_rc="1",
                    reference_rc="0",
                )
                for i in range(20)
            ]
            write("acceptance-controls", controls)
            write("acceptance-trials", rows)
            self.assertEqual(study(folder)["initial"]["independent"]["n"], 20)
            for row in rows[:6]:
                row["independent"] = ""
            write("acceptance-trials", rows)
            with self.assertRaises(ValueError):
                study(folder)
            controls[0].update(eligible="0", reference_rc="1")
            write("acceptance-controls", controls)
            self.assertEqual(study(folder)["initial"]["independent"]["n"], 19)
            controls[0].update(script="f" * 64)
            write("acceptance-controls", controls)
            with self.assertRaises(ValueError):
                study(folder)
