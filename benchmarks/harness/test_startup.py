"""Offline checks for guide measurements and task grading."""

import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

from startup_capture import MARKER, CLIENTS, measure
from startup_report import exact, read
from startup_run import CASES, grade, PY

DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples/startup"


class Capture(unittest.TestCase):
    def test_split(self):
        r = measure(
            "worker",
            {
                "instructions": None,
                "system": {"text": "abc"},
                "messages": [
                    {"content": None},
                    {"content": [{"text": "x" + MARKER + "end"}, {"text": "tail"}]},
                ],
                "tools": [{"name": "a"}],
            },
            len,
        )
        self.assertEqual(r["text"], 5)
        self.assertEqual(r["after"], 8)
        self.assertEqual(r["prefix"], 5 + len('[{"name":"a"}]'))
        self.assertEqual(r["overhead"], r["prefix"] + 8)
        self.assertEqual(measure("worker", {"input": MARKER}, len)["overhead"], 0)

    def test_bad_marker(self):
        for text in ("", "noise", MARKER * 2, MARKER * 100):
            with self.assertRaises(ValueError):
                measure("worker", {"input": text}, len)

    def test_clients(self):
        for name in ("before", "after"):
            rows = [
                json.loads(line)
                for line in (DATA / (name + ".jsonl")).read_text().splitlines()
            ]
            self.assertEqual([r["client"] for r in rows], CLIENTS)
            for row in rows:
                self.assertEqual(
                    row["overhead"], row["text"] + row["tools"] + row["after"]
                )
                self.assertEqual(row["prefix"], row["text"] + row["tools"])
                self.assertTrue(row["inline_tools"] or row["tool_count"] > 0)


class Report(unittest.TestCase):
    def test_completeness(self):
        for reverse, name in enumerate(("forward", "reverse")):
            rows = read(DATA / (name + ".csv"), bool(reverse))
            self.assertEqual(len(rows), 48)
        self.assertEqual(exact([1] * 8), 2 / 256)
        self.assertEqual(exact([0] * 8), 1)

    def test_bad_trials(self):
        with (DATA / "forward.csv").open() as f:
            rows = list(csv.DictReader(f))
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.csv"
            for bad in (
                rows[:-1],
                rows + rows[:1],
                *[
                    [dict(rows[0], **{key: value}), *rows[1:]]
                    for key, value in (
                        ("metered", 0),
                        ("seconds", "nan"),
                        ("usd", 0),
                        ("cached", 10**12),
                        ("task_sha256", "x"),
                        ("passed", "unverified"),
                        ("first_input", 0),
                        ("guide_sha256", "x"),
                        ("reported_model", "other"),
                        ("index", 1),
                    )
                ],
            ):
                with p.open("w") as f:
                    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                    writer.writeheader()
                    writer.writerows(bad)
                with self.assertRaises(ValueError):
                    read(p, False)


@unittest.skipUnless(
    sys.platform == "darwin" and Path(PY).exists(), "macOS isolated grader"
)
class Grader(unittest.TestCase):
    def test_starters(self):
        for name, (starter, _, examples) in CASES.items():
            self.assertFalse(grade(name, starter.encode()), name)
            self.assertTrue(
                grade(
                    name,
                    (
                        "expected="
                        + repr([e[1] for e in examples])
                        + "\ndef solve(value): return expected.pop(0)"
                    ).encode(),
                ),
                name,
            )

    def test_order_and_identity(self):
        self.assertTrue(
            grade(
                "rank_scores",
                b"def solve(value):\n value.sort(key=lambda i:(-i[1],i[0]))\n return [i[0] for i in value]",
            )
        )
        starter = CASES["dedupe_events"][0].replace("> chosen", ">= chosen")
        self.assertTrue(grade("dedupe_events", starter.encode()))
        self.assertFalse(
            grade(
                "dedupe_events",
                starter.replace("dict(chosen[key])", "chosen[key]").encode(),
            )
        )

    def test_unicode(self):
        source = rb"""import re
def solve(value):
    m=re.fullmatch(r'(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?',value)
    if m and value: return sum(int(a or 0)*b for a,b in zip(m.groups(),[86400,3600,60,1]))
"""
        self.assertFalse(grade("parse_duration", source))
        self.assertTrue(grade("parse_duration", source.replace(rb"\d", b"[0-9]")))
