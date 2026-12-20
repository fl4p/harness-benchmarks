"""Small exact checks for prompt isolation and the paired comparisons."""

from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import tempfile
import unittest

import prompt_run
import prompt_report
import run
import trial_consistency as trials


class SystemPrompt(unittest.TestCase):
    def test_consistency(self):
        def arm(name, costs):
            return [
                dict(
                    arm=name,
                    task=idx // 3,
                    repeat=str(1 + idx % 3),
                    pair=idx,
                    passed=1,
                    usd=cost,
                    wall_s=cost,
                    missing=0,
                )
                for idx, cost in enumerate(costs)
            ]

        rows = arm("left", [1, 2, 1, 2, 2, 2]) + arm("right", [2, 3, 2, 1, 3, 1])
        totals, tests = [], []
        trials.analyze("test", ("left", "right"), rows, totals, tests)
        for r in tests:
            self.assertEqual((r["lower_pairs_left"], r["lower_pairs_right"]), (4, 2))
            self.assertEqual(
                (r["lower_all_three_left"], r["lower_all_three_right"]), (1, 0)
            )
            self.assertAlmostEqual(r["omit_one_min"], 5 / 6)
            self.assertAlmostEqual(r["omit_one_max"], 7 / 4)
        for bad in (rows[:-1], rows * 2, [dict(r, repeat="1") for r in rows]):
            with self.assertRaises(ValueError):
                trials.analyze("test", ("left", "right"), bad, [], [])

    def test_exact_tail(self):
        blocks = [
            ((3, 73), (3, 80)),
            ((2, 54), (1, 20)),
            ((0, 35), (2, 40)),
            ((2, 25), (2, 20)),
            ((2, 50), (3, 37)),
        ]

        def statistic(group):
            (a, b), (c, d) = [tuple(map(sum, zip(*g))) for g in zip(*group)]
            return max(Fraction(b * c, a * d), Fraction(a * d, b * c))

        for n in range(1, len(blocks) + 1):
            values = blocks[:n]
            expected = (
                sum(
                    statistic(g) >= statistic(values)
                    for g in product(*[(x, x[::-1]) for x in values])
                )
                / 2**n
            )
            self.assertEqual(trials.swap_p(values), expected)
            self.assertEqual(trials.swap_p([x[::-1] for x in values]), expected)
        self.assertIsNone(trials.swap_p([((0, 50), (1, 20))]))
        self.assertEqual(trials.swap_p([((1, 20), (1, 20))]), 1)
        self.assertEqual(trials.swap_p([((1, 1), (1, 10000000))] * 12), 2 / 4096)

    def test_design(self):
        m = dict(
            plan=prompt_run.schedule(),
            seed=prompt_run.SEED,
            model=prompt_run.wire.MODEL,
            effort="high",
            issues=prompt_run.cases.ISSUES,
            schema=dict(base="bash", pi_prompt="bash"),
            system=dict(base="a", pi_prompt="b"),
        )
        prompt_report.design(m)
        for changes in (
            dict(plan=m["plan"][:-1]),
            dict(schema=dict(base="bash", pi_prompt="other")),
            dict(system=dict(base="a", pi_prompt="a")),
        ):
            with self.assertRaises(ValueError):
                prompt_report.design(dict(m, **changes))

    def test_mock(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as t:
            root = Path(t).resolve()
            templates, tools = prompt_run.probe(root, "sample")
            self.assertEqual(templates["base"], prompt_run.batch.stock())
            self.assertIn(prompt_run.CWD, templates["pi_prompt"])
            self.assertIn("description", tools[0]["function"]["parameters"]["required"])
            for arm in prompt_run.ARMS:
                d = root / "probe" / arm
                stamps = list(run.lines(d / "tools.jsonl"))
                self.assertEqual(len(stamps), 2)
                for stamp in stamps:
                    self.assertEqual(
                        stamp["system"],
                        prompt_run.h.digest(prompt_run.expanded(templates, d).encode()),
                    )
                    self.assertEqual(stamp["schema"], prompt_run.fingerprint(tools))
                (d / "tools.jsonl").write_text(
                    "".join(json.dumps(dict(s, system="wrong")) + "\n" for s in stamps)
                )
                with self.assertRaisesRegex(ValueError, "wire system mismatch"):
                    prompt_report.inspect(d, {}, {}, templates, None)


if __name__ == "__main__":
    unittest.main()
