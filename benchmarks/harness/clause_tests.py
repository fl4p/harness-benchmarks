"""Offline checks for both first-turn experiments. Run python3 -B clause_tests.py."""

from collections import Counter
import itertools
from pathlib import Path
import tempfile
import unittest

import clause_report as first
import clause_run as screen
import clause_split as split
import clause_split_report as report


def synthetic(plan, bit):
    rows = []
    for i, job in enumerate(plan):
        v = job["variant"]
        multi = int(v[bit] == "0" if v.isdigit() else v == "adapted")
        rows.append(
            dict(
                index=i,
                **job,
                multi=multi,
                calls=1 + multi,
                output=50,
                reasoning=15,
                input=100,
                cached=80,
                uncached=20,
            )
        )
    return rows


class TestScreen(unittest.TestCase):
    def test_schedule(self):
        plan = screen.schedule()
        self.assertEqual(len(plan), 576)
        self.assertEqual(len(set(j["task"] for j in plan)), 32)
        for task in screen.ISSUES:
            variants = [j["variant"] for j in plan if j["task"] == task]
            self.assertEqual(len(set(variants)), 18)
            for cols in itertools.combinations(range(8), 3):
                counts = Counter(
                    tuple(v[i] for i in cols) for v in variants if v.isdigit()
                )
                self.assertEqual(sorted(counts.values()), [2] * 8)

    def test_first_signal(self):
        rows = synthetic(screen.schedule(), 6)
        for row in first.summarize(rows):
            if row["metric"] == "multi" and row["factor"] != "controls":
                self.assertEqual(
                    row["delta"], -1 if row["factor"] == "transcript" else 0
                )

    def test_split_schedule(self):
        plan = split.schedule()
        self.assertEqual(len(plan), 384)
        self.assertEqual(
            Counter(
                tuple(j["variant"] for j in plan[i : i + 4])
                for i in range(0, len(plan), 4)
            ),
            Counter({v: 4 for v in itertools.permutations(split.ARMS)}),
        )
        for repeat in range(1, 4):
            self.assertEqual(
                Counter(
                    (j["task"], j["variant"]) for j in plan if j["repeat"] == repeat
                ),
                Counter(itertools.product(screen.ISSUES, split.ARMS)),
            )

    def test_split_endpoints(self):
        stock = screen.exp.trial.batch.stock()
        versions = split.systems(stock)
        self.assertEqual(versions["11"], stock)
        self.assertEqual(versions["00"], split.decision_run.templates(stock)["100"])
        for bits, text in versions.items():
            self.assertEqual("Good context management" in text, bits[0] == "1")
            self.assertEqual("To view an image" in text, bits[1] == "1")
        with self.assertRaises(ValueError):
            split.systems(stock.replace("To view an image", "Image"))

    def test_signal(self):
        for bit, expected in enumerate(("remove_transcript", "remove_image")):
            rows = synthetic(split.schedule(), bit)
            for row in report.summarize(rows):
                if row["metric"] == "multi":
                    signal = row["contrast"] in ("remove_both", expected)
                    self.assertEqual(row["delta"], int(signal))
                    self.assertEqual(row["p_sign_flip"] < 0.05, signal)
        self.assertEqual(first.sign_flip([0] * 32), 1)
        self.assertEqual(first.sign_flip([1] * 32), 2 / 2**32)

    def test_malformed(self):
        for schedule, summarize in (
            (screen.schedule, first.summarize),
            (split.schedule, report.summarize),
        ):
            rows = synthetic(schedule(), 0)
            for bad in (
                [],
                rows[:-1],
                rows + [rows[0]],
                [rows[1], *rows[1:]],
                [dict(rows[0], calls=-50), *rows[1:]],
            ):
                with self.assertRaises(ValueError):
                    summarize(bad)

    def test_capture(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            root = Path(tmp).resolve()
            frame = screen.capture(root)
            mem = screen.launch.memory()
            m, payloads = split.design(root, frame, mem)
            audited = {}
            for j, b in zip(m["plan"], payloads, strict=True):
                request = screen.json.loads(b)
                system = request["messages"][0].pop("content")
                self.assertEqual(
                    system, split.systems(frame["messages"][0]["content"])[j["variant"]]
                )
                self.assertEqual(request, audited.setdefault(j["task"], request))
            for bad in (dict(frame, tools=[]), dict(frame, reasoning_effort="low")):
                with self.assertRaises(ValueError):
                    split.design(root, bad, mem)
            with self.assertRaises(ValueError):
                split.design(root, frame, mem + "x")


if __name__ == "__main__":
    unittest.main()
