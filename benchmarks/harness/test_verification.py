"""Offline regression tests for the repair verification experiment."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import verification_replay as replay
import verification_report as report
import verification_run as launch


class Verification(unittest.TestCase):
    def test_schedule_and_blinding(self):
        plan = launch.plan(["a", "b"])
        self.assertEqual(plan, launch.plan(["b", "a"]))
        self.assertCountEqual(
            plan, [(t, s) for t in "ab" for s in ("test", "low", "high")]
        )
        inst = dict(
            repo="example",
            problem_statement="some symptom",
            patch="SECRET",
            test_patch="SECRET",
            passed="SECRET",
        )
        for test in (False, True):
            prompt = launch.brief(inst, test)
            self.assertIn("some symptom", prompt)
            self.assertNotIn("SECRET", prompt)

    def test_review_first_line(self):
        self.assertEqual(launch.decision("**FLAG**\nA counterexample."), "flag")
        self.assertEqual(launch.decision("CLEAR\nNo problems."), "clear")
        for answer in ("", "FLAG", "FLAG\n ", "UNKNOWN", "No result\nCLEAR", "CLEAR?"):
            self.assertEqual(launch.decision(answer), "unknown")

    def test_unknown_stays_unknown(self):
        self.assertEqual(replay.verdict("red", "red"), "flag")
        self.assertEqual(replay.verdict("red", "green"), "clear")
        for state in ("timeout", "unstable", "invalid", "anything", None):
            self.assertEqual(replay.verdict(state, "green"), "unknown")
            self.assertEqual(replay.verdict("red", state), "unknown")
        self.assertEqual(replay.verdict("green", "green"), "unknown")

    def test_invalid_is_never_run(self):
        with patch.object(replay.public, "run") as run:
            for source in (b"", b"# comment", b"return", b"(", b"0" * 100001):
                self.assertEqual(replay.repeat({}, b"", source)["state"], "invalid")
            run.assert_not_called()

    def test_guest_semantics(self):
        # Only these literal test inputs ever execute here.
        for source, expected in (
            (b"import __main__\nx=1\nassert __main__.x == x", "green"),
            (b"raise SystemExit(2)", "invalid"),
            (b"assert False", "red"),
            (b"raise SystemExit(0)", "green"),
        ):

            def run(inst, patch, wrapper):
                proc = subprocess.run(
                    ["python3", "-B", "-"],
                    input=wrapper,
                    text=True,
                    capture_output=True,
                    timeout=5,
                )
                return dict(passed=proc.returncode == 0, seconds=0.1, tail=proc.stderr)

            with patch.object(replay.public, "run", run):
                self.assertEqual(replay.execute({}, b"", source)["state"], expected)

    def test_repeat_and_infrastructure(self):
        with patch.object(
            replay.public,
            "run",
            side_effect=[
                dict(passed=True, seconds=1, tail=""),
                dict(passed=False, seconds=1, tail=""),
                subprocess.TimeoutExpired("guest", 120),
                RuntimeError("no container"),
                dict(rejected=True),
            ],
        ):
            self.assertEqual(replay.repeat({}, b"", b"pass")["state"], "unstable")
            self.assertEqual(replay.repeat({}, b"", b"pass")["state"], "timeout")
            with self.assertRaises(RuntimeError):
                replay.repeat({}, b"", b"pass")
            with self.assertRaises(ValueError):
                replay.repeat({}, b"", b"pass")

    def test_replay_precedes_launch_and_rejects_stale_inputs(self):
        with (
            tempfile.TemporaryDirectory() as work,
            patch.object(replay, "sources", return_value=b"assert False"),
            patch.object(replay, "repeat", return_value={"state": "red"}) as repeat,
        ):
            root = Path(work)
            patches = {("abc", k): b"fix" for k in replay.STAGES}

            def run():
                replay.test_replay(root, {"instance_id": "abc"}, patches, "public", {})

            run()
            run()
            self.assertEqual(repeat.call_count, 3)
            patches["abc", "high"] = b"changed"
            with self.assertRaisesRegex(ValueError, "stale"):
                run()

    def test_shared_usage(self):
        rows = [
            dict(
                task="abc",
                sample=s,
                decision="flag",
                failed=True,
                seconds=3,
                run_id="unique",
                usd=0.02,
                **dict.fromkeys(report.USAGE, 2),
            )
            for s in replay.STAGES
        ]
        result = report.usage_summary(rows)
        self.assertEqual(result["tp"], 2)
        self.assertEqual(result["usd"], 0.02)
        self.assertEqual(result["requests"], 2)
        self.assertEqual(result["usd_per_hit"], 0.01)
        self.assertEqual(report.usage_summary(rows[:1])["usd_per_hit"], 0.02)

    def test_binding_and_accounting(self):
        records = []
        for i in range(36):
            for sample in replay.STAGES:
                for arm in report.ARMS:
                    gen = arm == "generated"
                    records.append(
                        dict(
                            arm=arm,
                            task=str(i),
                            sample=sample,
                            failed=False,
                            patch=str(i),
                            run_id=(f"test{i}" if gen else f"{sample}{i}")
                            if arm != "public"
                            else "",
                            usd=0,
                            client_s=2,
                            seconds=3,
                            decision="clear",
                            script="x",
                            system="y",
                            **dict.fromkeys(report.USAGE, 1),
                        )
                    )
        report.validate(records)
        for index, key, value in (
            (1, "sample", "high"),
            (1, "failed", True),
            (2, "patch", "z"),
            (1, "input", 2),
            (2, "run_id", "test0"),
        ):
            before = records[index][key]
            records[index][key] = value
            with self.assertRaises(ValueError):
                report.validate(records)
            records[index][key] = before


if __name__ == "__main__":
    unittest.main()
