"""Offline regression controls for memory assignments, grading and accounting."""

from collections import Counter
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import repair_memory_grade as grade
import repair_memory_report as report
import repair_memory_run as run
import repair_memory_select as select
import repair_memory_table as table

h = run.h


class Design(unittest.TestCase):
    def test_schedule(self):
        plan = run.plan()
        self.assertEqual(len(plan), 216)
        self.assertEqual(len({(r["task"], r["arm"], r["repeat"]) for r in plan}), 216)
        for t in run.ISSUES:
            for a in run.ARMS:
                orders = [
                    r["order"] % 3 for r in plan if r["task"] == t and r["arm"] == a
                ]
                self.assertEqual(sorted(orders), [0, 1, 2])
        for r in range(1, 4):
            self.assertEqual(
                set(
                    Counter(
                        (j["arm"], j["order"] % 3) for j in plan if j["repeat"] == r
                    ).values()
                ),
                {8},
            )

    def test_starter_and_submission(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td).resolve()
            src = {"src/a.py": b"pass", "tests/check.py": b"ok"}
            h.write(work, src)
            self.assertEqual(run.snapshot(work, src), {})
            (work / "src/a.py").write_text("raise ValueError")
            delta = run.snapshot(work, src)
            self.assertEqual(set(delta), {"src/a.py"})
            h.write(work / "draft", delta)
            expected = {"patch": h.fingerprint(delta)}
            self.assertEqual(grade.submission(work, expected), delta)
            (work / "draft/src/a.py").write_text("pass")
            with self.assertRaisesRegex(ValueError, "draft changed"):
                grade.submission(work, expected)
            (work / "tests/check.py").write_text("edited")
            self.assertIsNone(run.snapshot(work, src))

    def test_invalid_is_distinct_from_infrastructure_error(self):
        good = [["node", "call", "passed", ""]]
        bad = [["node", "call", "failed", ""]]
        cal = {
            "fixed": dict(public=h.outcomes(good), hidden=h.outcomes(good)),
            "bad": dict(public=h.outcomes(good), hidden=h.outcomes(bad)),
        }
        fixture = ({}, (None, []), cal)
        exc = RuntimeError("broken import")
        with patch.object(h, "execute", side_effect=[exc, good, bad, exc]):
            self.assertEqual(grade.grade(fixture, {"a.py": b"if ("})[0], "invalid")
        with patch.object(h, "execute", side_effect=[exc, exc]):
            with self.assertRaises(RuntimeError):
                grade.grade(fixture, {})
        with patch.object(h, "execute", side_effect=[exc, good, good]):
            with self.assertRaisesRegex(ValueError, "control drift"):
                grade.grade(fixture, {})
        with patch.object(h, "execute", side_effect=[exc, good, bad, good, good]):
            with self.assertRaisesRegex(RuntimeError, "Intermittent"):
                grade.grade(fixture, {})

    def test_selector_rejects_bad_attachments(self):
        self.assertEqual(select.excerpt([]), "")
        k = next(iter(run.NOTES))
        for bad in ([k, k], ["unknown"], list(run.NOTES)):
            with self.assertRaises(ValueError):
                select.excerpt(bad)


def dataset():
    docs = {k: dict(file=f"{k}.md", oid=k + "0" * 32) for k in run.NOTES}
    choices = {}
    fixtures = {}
    for i, (task, rev, _) in enumerate(run.CASES):
        fixtures[task] = dict(fix=rev, count=9 if i == 0 else 4)
        for arm in run.ARMS[1:]:
            label = f"{task}-{arm}"
            available = select.candidates(task, arm, docs)
            ids = available[:1]
            stats = dict(
                run_id=label,
                seconds=1.0,
                system_sha256=grade.SELECTOR_HASH,
                reported_model=run.MODEL,
                requests=1,
                metered=1,
                web_calls=0,
                tools=0,
                input=1000,
                output=100,
                reasoning=10,
                cached=0,
                estimated_usd=0.00021,
            )
            choices[label] = dict(
                task=task,
                arm=arm,
                available=available,
                selected=ids,
                memory_hash=h.digest(select.excerpt(ids).encode()),
                stats=stats,
            )
    meta = dict(
        plan=run.plan(),
        issues=run.ISSUES,
        preregistration=run.PREREG,
        model=run.MODEL,
        fixtures=fixtures,
        notes=docs,
        selectors=choices,
    )
    rows = []
    for job in run.plan():
        arm = job["arm"]
        task = job["task"]
        choice = choices.get(f"{task}-{arm}", {})
        ids = choice.get("selected", [])
        fee = 0 if arm == "none" else 0.00021
        delay = 0 if arm == "none" else 1.0
        rows.append(
            dict(
                **job,
                grade="pass",
                passed=True,
                notes=" ".join(ids),
                run_id=str(job["order"]),
                selector_id=choice.get("stats", {}).get("run_id", ""),
                memory_bytes=len(select.excerpt(ids).encode()),
                patch="hash",
                changed=1,
                hidden=fixtures[task]["count"],
                failed_tests=0,
                seconds=delay + 3.0,
                selector_seconds=delay,
                worker_seconds=3.0,
                requests=1,
                metered=1,
                tools=1,
                input=1000,
                cached=0,
                output=100,
                reasoning=10,
                worker_usd=0.00021,
                selector_usd=fee,
                usd=round(0.00021 + fee, 9),
            )
        )
    return rows, meta


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.meta = dataset()

    def test_budget_and_coverage(self):
        report.validate(self.rows, self.meta)
        for mutation in [self.rows[:-72], self.rows[1:], self.rows[::-1]]:
            with self.assertRaises(ValueError):
                report.validate(mutation, self.meta)
        for changes in (
            dict(usd=0),
            dict(worker_usd=10),
            dict(run_id=self.rows[0]["run_id"]),
            dict(notes="leak"),
            dict(passed=False),
            dict(failed_tests=1),
            dict(changed=0),
            dict(seconds=0),
            dict(hidden=0),
            dict(selector_id="wrong"),
        ):
            rows = copy.deepcopy(self.rows)
            rows[1].update(changes)
            with self.assertRaises(ValueError, msg=changes):
                report.validate(rows, self.meta)

    def test_all_selector_decisions_billable_even_if_empty(self):
        rows, meta = copy.deepcopy((self.rows, self.meta))
        task = self.rows[0]["task"]
        decision = meta["selectors"][task + "-parent"]
        decision.update(selected=[], memory_hash=h.digest(b""))
        for r in rows:
            if r["task"] == task and r["arm"] == "parent":
                r.update(notes="", memory_bytes=0)
        report.validate(rows, meta)
        self.assertAlmostEqual(
            report.describe(rows)["parent"]["selector_usd"], 24 * 3 * 0.00021
        )

    def test_partial_metering_does_not_invent_zero_cost_or_tokens(self):
        rows = copy.deepcopy(self.rows)
        rows[0].update(
            usd=None, worker_usd=None, metered=0, input=None, output=None, cached=None
        )
        report.validate(rows, self.meta)
        result = report.summarize(rows, draws=100)
        arm = result["arms"][rows[0]["arm"]]
        self.assertEqual(arm["n"], 72)
        self.assertEqual(arm["successes"], 72)
        self.assertIsNone(arm["mean_input"])
        self.assertIsNone(arm["mean_output"])
        self.assertIsNone(arm["cost_per_verified_fix"])

    def test_interim_requires_whole_labeled_rounds(self):
        for n in (1, 2):
            rows = self.rows[: 72 * n]
            meta = dict(self.meta, checkpoint_rounds=n)
            report.validate(rows, meta)
            for bad in [rows[:-1], self.rows[-len(rows) :], rows + rows[:1]]:
                with self.assertRaises(ValueError):
                    report.validate(bad, meta)
            with self.assertRaises(ValueError):
                report.validate(rows, self.meta)

    def test_roundtrip_and_interim_table(self):
        rows = copy.deepcopy(self.rows[:72])
        rows[0].update(grade="failed", passed=False, failed_tests=1)
        with tempfile.TemporaryDirectory() as path:
            file = Path(path) / "graded.csv"
            grade.write_csv(file, rows)
            self.assertEqual(report.load_rows(file), rows)
        result = report.analysis(rows, dict(self.meta, checkpoint_rounds=1))
        page = table.results_page(rows, result)
        self.assertIn("Interim results through round 1 of 3", page)
        self.assertIn("23/24", page)
        counts = result["overlap"]
        self.assertEqual(
            counts["shared"] + counts["skipped"] + counts["outside_shortlist"], 24
        )
        self.assertEqual(counts["shared"] + counts["new"], 24)
        self.assertEqual(
            counts["outside_shortlist"], sum(map(len, counts["omissions"].values()))
        )
