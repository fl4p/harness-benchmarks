"""Offline assignment and wire checks for the decision-rule pair."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import rules_run as exp


class RulesTest(unittest.TestCase):
    def test_schedule(self):
        plan = list(exp.schedule(range(35)))
        self.assertEqual(len(plan), 210)
        self.assertEqual(len(set(map(tuple, plan))), 210)
        self.assertEqual(sum(a == "plain" for _, _, a in plan[::2]), 53)
        for i in range(0, len(plan), 2):
            self.assertEqual(plan[i][:2], plan[i + 1][:2])
            self.assertNotEqual(plan[i][2], plan[i + 1][2])
        for t in range(35):
            order = [a for _, task, a in plan[::2] if task == t]
            self.assertEqual(order[0], order[2])
            self.assertNotEqual(order[0], order[1])

    def test_request(self):
        original = deepcopy(exp.request("both", "repair"))
        original["messages"][1]["content"] = original["messages"][1]["content"].replace(
            "/testbed", "/private/tmp/swe-hostcwd-abc"
        )
        for arm in exp.ARMS:
            self.assertEqual(
                exp.transform(original, arm, "repair"), exp.request(arm, "repair")
            )
        with self.assertRaises(ValueError):
            exp.transform(dict(original, thinking={}), "both", "repair")
        bad = deepcopy(original)
        bad["tools"][0]["function"]["parameters"]["required"].remove("description")
        with self.assertRaises(ValueError):
            exp.transform(bad, "plain", "repair")
        with self.assertRaises(ValueError):
            exp.transform(original, "plain", "different")

    def test_audit(self):
        wire = exp.wire
        frame = exp.request("plain", "repair")
        first = dict(
            messages=2,
            request=wire.digest(wire.encode(frame)),
            tools=wire.digest(wire.encode(frame["tools"])),
            task=wire.digest(frame["messages"][1]["content"]),
            system=wire.digest(exp.PROMPTS["plain"]),
        )
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "task.txt").write_text("repair")
            path = folder / "wire.jsonl"
            path.write_text(json.dumps(first) + "\n")
            exp.audit(folder, "plain", dict(requests=1))
            with self.assertRaises(ValueError):
                exp.audit(folder, "both", dict(requests=1))
            for n in (1, 1000):
                path.write_text(
                    json.dumps(first)
                    + "\n"
                    + (json.dumps(dict(first, tools="wrong")) + "\n") * n
                )
                with self.assertRaises(ValueError):
                    exp.audit(folder, "plain", dict(requests=n + 1))

    def test_summary(self):
        import rules_report

        rows = [
            dict(
                rep=1,
                task=str(t),
                arm=a,
                passed=1,
                worker_s=1,
                observed_usd=i,
                labels=3,
                tools=3,
                tool_turns=2,
                requests=3,
                metered=3,
                multi=1,
            )
            for t in range(4)
            for i, a in enumerate(exp.ARMS, 1)
        ]
        out = rules_report.summarize(rows)
        self.assertEqual(out["cost_swap_p"], 0.125)
        self.assertEqual(out["raw_totals"]["both"]["extra"], 4)
        self.assertEqual(
            out["comparisons"]["both_vs_plain"]["observed_usd_per_pass"]["pct_change"],
            100,
        )
