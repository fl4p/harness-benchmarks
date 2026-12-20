"""Offline regression checks for paired generation, routing, reporting and targeted feedback."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import boundary_pi_recovery as recovery
import boundary_report as report
import boundary_revise as revise
import boundary_route as route
import boundary_run as run
from repair_effort import write_json


class Routing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inst = dict(
            instance_id="issue",
            repo="sample",
            problem_statement="The public issue",
            patch="SECRET",
            test_patch="HIDDEN",
        )
        self.folder = self.root / "issue/standard"
        self.folder.mkdir(parents=True)

    def test_schedule(self):
        for fresh, n in [(False, 36), (True, 16)]:
            ids = [str(i) for i in range(n)]
            plan = run.schedule(ids, fresh)
            self.assertEqual(plan, run.schedule(reversed(ids), fresh))
            self.assertCountEqual(
                plan,
                [
                    [i, a]
                    for i in ids
                    for a in ((*run.ARMS, "low") if fresh else run.ARMS)
                ],
            )
            tests = [arm for _, arm in plan if arm != "low"]
            self.assertEqual(tests[:n].count("boundary"), n // 2)
            for i in range(n):
                self.assertNotEqual(tests[i], tests[i + n])

    def test_instructions(self):
        standard = run.brief(self.inst, "standard")
        other = run.brief(self.inst, "boundary")
        self.assertEqual(standard, run.launch.brief(self.inst, True))
        self.assertIn(run.NEW, other)
        self.assertEqual(other.replace(run.NEW, run.OLD), standard)
        self.assertNotIn("SECRET", other)
        self.assertNotIn("HIDDEN", other)
        with self.assertRaises(ValueError):
            run.brief(self.inst, "low")

    def test_supplemental_pi_request(self):
        control = run.launch.brief(self.inst, False)
        prompt = recovery.pi.prompt(self.inst)
        self.assertIn(recovery.pi.NEW, prompt)
        self.assertEqual(prompt.replace(recovery.pi.NEW, recovery.pi.OLD), control)
        self.assertNotIn("SECRET", prompt)

    def test_pi_witness_gate(self):
        good = dict(state="red", repeated="red", seconds=0.1, repeat_s=0.2)
        self.assertEqual(recovery.gated("flag", good), "flag")
        with self.assertRaises(ValueError):
            recovery.gated("flag", good | dict(repeated="green"))
        for state in ("green", "invalid", "unstable", "timeout"):
            self.assertEqual(
                recovery.gated("flag", good | dict(state=state, repeated=state)),
                "unknown",
            )
        for d in ("unknown", "clear"):
            self.assertEqual(recovery.gated(d, None), d)
            with self.assertRaises(ValueError):
                recovery.gated(d, good)

    def test_gate_requires_repeat(self):
        good = dict(state="green", repeated="green", seconds=0.1, repeat_s=0.2)
        route.validate_trial(good)
        for bogus in (
            dict(repeated=None),
            dict(repeated="red"),
            dict(repeat_s=0),
            dict(state="ok"),
        ):
            with self.assertRaises(ValueError):
                route.validate_trial(good | bogus)

    def test_replay_reuse_and_tampering(self):
        trial = dict(state="red", repeated="red", seconds=1, repeat_s=1, tail="error")
        write_json(self.folder / "result.json", {})

        def inspect():
            return route.inspect(
                self.root, self.inst, "standard", {}, self.root, {}, execute=True
            )

        with (
            patch.object(run, "check", return_value=b"assert False") as check,
            patch.object(
                route, "baseline", return_value=(b"candidate", {})
            ) as baseline,
            patch.object(route.replay, "repeat", return_value=trial) as repeat,
        ):
            self.assertEqual(inspect()["decision"], "flag")
            r = inspect()
            self.assertEqual(repeat.call_count, 2)
            check.return_value = b"pass"
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                inspect()
            check.return_value = b"assert False"
            baseline.return_value = (b"wrong", {})
            with self.assertRaisesRegex(ValueError, "inputs changed"):
                inspect()
            baseline.return_value = (b"candidate", {})
            write_json(self.folder / "replay.json", r | dict(decision="clear"))
            with self.assertRaisesRegex(ValueError, "decision changed"):
                inspect()

    def test_count_all_required_trials(self):
        check = {
            "original": dict(seconds=1, repeat_s=3),
            "candidate": dict(seconds=2, repeat_s=4),
        }
        self.assertEqual(report.replay_time(check), 10)
        del check["candidate"]["repeat_s"]
        self.assertEqual(report.replay_time(check), 6)

    def test_feedback(self):
        (self.folder / "check.py").write_text("assert my_example")
        p = self.folder / "replay.json"
        write_json(
            p,
            dict(
                decision="flag",
                candidate=dict(tail="reproducer"),
                original=dict(tail="other"),
            ),
        )
        targeted = revise.feedback(self.root, "issue", "standard")
        control = revise.feedback(self.root, "issue", "self")
        self.assertTrue(targeted.startswith(control))
        for text in ("reproducer", "assert my_example"):
            self.assertIn(text, targeted)
            self.assertNotIn(text, control)
        self.assertNotIn("other", targeted)
        for verdict in ("unknown", "clear"):
            write_json(p, dict(decision=verdict))
            with self.assertRaises(ValueError):
                revise.feedback(self.root, "issue", "standard")

    def test_catalog(self):
        fresh = json.loads(run.CATALOG.read_bytes())
        original = json.loads(run.hs.CATALOG.read_bytes())
        ids = {r["id"] for r in fresh["tasks"]}
        self.assertEqual(len(ids), 16)
        self.assertFalse(ids.intersection(t["id"] for t in original["tasks"]))
        eligible = [r["id"] for r in fresh["screened"] if r["base"] and r["gold"]]
        self.assertEqual(eligible, [r["id"] for r in fresh["tasks"]])


class Accounting(unittest.TestCase):
    def rows(self):
        rows = []
        for i in range(52):

            def values(k, role, amount):
                cost = dict(
                    seconds=amount * 2,
                    estimated_usd=amount,
                    system_sha256="hash",
                    run_id=f"{i}-{role}",
                )
                return report.metrics(k, cost if amount else {})

            for p in report.POLICIES:
                base = p == "baseline"
                flag = not base and i == 0
                rows.append(
                    dict(
                        task=str(i),
                        policy=p,
                        cohort="original" if i < 36 else "fresh",
                        initial=False,
                        passed=flag,
                        decision="none" if base else ("flag" if flag else "clear"),
                        self_passed=False if flag else "",
                        self_patch="fix" if flag else "",
                        replay_s=0 if base else 2,
                        **values("generate", p + "test", 0 if base else 2),
                        **values("repair", p, 1 if base else (3 if flag else 0)),
                        **values("self", "self", 4 if flag else 0),
                    )
                )
        return rows

    def test_shared_baseline_and_control(self):
        rows = self.rows()
        report.verify(rows)
        self.assertEqual(report.incremental(rows)["launches"], 16 + 104 + 2 + 1)
        self.assertEqual(report.incremental(rows)["estimated_usd"], 16 + 208 + 6 + 4)
        regular = report.policies(rows)
        control = report.policies(rows, control=True)
        self.assertEqual([r["usd"] for r in regular[:6]], [1, 6, 6, 1, 3, 3])
        self.assertEqual([r["usd"] for r in control[:3]], [1, 7, 7])
        self.assertEqual([r["seconds"] for r in regular[:3]], [2, 14, 14])
        self.assertTrue(regular[1]["passed"])
        self.assertFalse(control[1]["passed"])

    def test_duplicate_cost_and_missing_launches(self):
        for field, value in (
            ("generate_run_id", ""),
            ("self_seconds", 8.5),
            ("repair_run_id", "0-baseline"),
            ("self_passed", ""),
        ):
            rows = self.rows()
            rows[1][field] = value
            with self.assertRaises(ValueError):
                report.verify(rows)
        for key, value in (("self_patch", "changed"), ("self_passed", True)):
            rows = self.rows()
            rows[1][key] = value
            with self.assertRaisesRegex(ValueError, "inconsistent matched"):
                report.verify(rows)
        with self.assertRaises(ValueError):
            report.verify(self.rows()[:-1])


if __name__ == "__main__":
    unittest.main()
