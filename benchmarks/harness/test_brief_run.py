"""Offline checks for trial design and strict repair scoring."""

import unittest
from unittest.mock import patch
from types import SimpleNamespace
import brief_run as run
import brief_audit as audit
from brief_uncertainty import measures


class TestBrief(unittest.TestCase):
    def test_schedule(self):
        for repo in run.REPOS:
            jobs = list(run.jobs(repo))
            self.assertEqual(len(jobs), 60)
            self.assertEqual(len(set(jobs)), 60)
            self.assertEqual(jobs, list(run.jobs(repo)))
            for rnd in range(3):
                starts = jobs[20 * rnd : 20 * (rnd + 1) : 2]
                self.assertEqual(sum(a == "stock" for _, _, a in starts), 5)
                for k, i, a in starts:
                    self.assertEqual(i, rnd + 1)
                    self.assertIn((k, i, "stock" if a == "brief" else "brief"), jobs)
            if repo != "dsdig":
                for spec in run.cases.specs(repo).values():
                    self.assertEqual(len(spec["examples"]), 2)
                    self.assertTrue(spec["hidden"])
                    self.assertFalse(set(spec["examples"]) & set(spec["hidden"]))

    def test_only_one_instruction_changes(self):
        f = SimpleNamespace(issue="Improve conversion.", prefix="src/")
        a = run.prompt(f, "brief")
        b = run.prompt(f, "stock")
        self.assertIn(run.EXTRA, a)
        self.assertEqual(b, a.replace(" " + run.EXTRA, ""))

    def test_scope_and_replay(self):
        f = SimpleNamespace(
            starter={"src/a.py": b"1", "tests/test_public.py": b"assert False"},
            prefix="src/",
        )
        new = {**f.starter, "src/a.py": b"2"}
        self.assertEqual(audit.classify(f, new), (new, True))
        self.assertFalse(audit.classify(f, f.starter)[1])
        for extra in (
            {"src/test.pyc": b"x"},
            {"tests/test_public.py": b"pass"},
            {"run": b"bad"},
        ):
            self.assertEqual(audit.classify(f, {**new, **extra}), (new, False))

    def test_bad_calibration(self):
        a, b = (
            dict(count=2, suite="id", failure="bug"),
            dict(count=2, suite="id", failure=None),
        )
        meta = dict(
            starter_tests={"public": a, "hidden": a},
            reference_tests={"public": b, "hidden": b},
        )
        with patch.object(run.cases, "identity", return_value={}):
            audit.check_calibration(None, meta)
            for x in [a, dict(b, count=0), dict(b, suite="changed")]:
                with self.assertRaises(ValueError):
                    audit.check_calibration(
                        None, dict(meta, reference_tests={"public": b, "hidden": x})
                    )

    def test_ratios(self):
        row = dict(estimated_usd=1, seconds=1, output=5, tools=1, strict=True)
        a = [row] * 3
        b = [dict(row, estimated_usd=2, strict=False)] * 3
        self.assertEqual(measures([dict(stock=a, brief=b)]), [100, None, 0, 0, 0, 0])

    def test_trial_binding(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            out = base / "repo/t1/1/brief"
            out.mkdir(parents=True)
            rank = ("repo", "t1", 1, "brief")
            info = dict(start=9.0)
            event = dict(at=10.0, elapsed=1.0)
            stats = dict(seconds=1.0, tools=1)
            ledger = base / "repo.live"
            ledger.write_text("repo t1 1 brief 1.0 1\nrepo t1 1 stock 1.1 3\n")
            self.assertEqual(
                audit.bind_result(out, rank, info, stats, event, {}), "ledger"
            )
            for bad_stats in [dict(seconds=1.1, tools=3), dict(seconds=1e8, tools=100)]:
                with self.assertRaises(ValueError):
                    audit.bind_result(out, rank, info, bad_stats, event, {})
            with self.assertRaises(ValueError):
                audit.bind_result(out, rank, info, stats, dict(event, at=20), {})
            info["trial"] = list(rank)
            run.r.save(out / "launch", info)
            record = dict(launch=run.r.h.digest((out / "launch").read_bytes()))
            self.assertEqual(
                audit.bind_result(out, rank, info, stats, event, record), "digest"
            )
            with self.assertRaises(ValueError):
                audit.bind_result(out, rank, info, stats, event, dict(launch="swapped"))
            with self.assertRaises(ValueError):
                audit.bind_result(
                    out, (*rank[:-1], "stock"), info, stats, event, record
                )
