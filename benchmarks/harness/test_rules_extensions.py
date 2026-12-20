"""Offline controls for the additional repositories and the factorial comparison."""

import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import rules_factor as factor
import rules_factor_effects as effects
import rules_wide as wide


class Extensions(unittest.TestCase):
    def test_schedule(self):
        plan = list(factor.schedule(range(36)))
        self.assertEqual(len(plan), 432)
        self.assertEqual(len(set(map(tuple, plan))), 432)
        for i in range(0, len(plan), 4):
            self.assertEqual(set(x[2] for x in plan[i : i + 4]), set(factor.ARMS))

    def test_factorial(self):
        cost = dict(plain=8, edit=4, group=6, both=3)
        rows = [
            dict(
                rep=r,
                task=t,
                arm=a,
                passed="1",
                requests=5,
                metered=5,
                tools=5,
                observed_usd=cost[a],
            )
            for r, t, a in factor.schedule(range(36))
        ]
        out = effects.summarize(rows, 100)["effects"]
        self.assertEqual(out["edit"]["cost_pct"]["interval"], [-50, -50])
        self.assertEqual(out["group"]["cost_pct"]["interval"], [-25, -25])
        self.assertEqual(out["interaction"]["cost_pct"]["estimate"], 0)
        for bad in [
            rows[:-1],
            rows * 2,
            rows * 1000,
            [dict(r, observed_usd="nan") for r in rows],
        ]:
            with self.assertRaises(ValueError):
                effects.summarize(bad, 5)

    def test_invalid_meters(self):
        import rules_mix

        for n in (-1, -1000):
            with self.assertRaises(ValueError):
                rules_mix._uint(n, "tokens")
        for n in (0, 1, 1000):
            with self.assertRaisesRegex(ValueError, "Invalid meter"):
                effects.clusters(
                    [
                        dict(
                            rep=1,
                            task="x",
                            arm="both",
                            passed="1",
                            observed_usd=1,
                            metered=n,
                            requests=2,
                        )
                    ]
                )

    def test_wide(self):
        data = wide.load(wide.exp.run.swe.DEFAULT_PARQUET)
        self.assertEqual(len(data), 20)
        self.assertEqual({x["repo"] for x in data.values()}, wide.REPOS)
        with wide.SCREEN.open() as stream:
            rows = [r for r in csv.DictReader(stream) if r["verified"] == "True"]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "screen.csv"
            with patch.object(wide, "SCREEN", path):
                for bad in (
                    rows * 1000,
                    rows[:-1],
                    [dict(rows[0], gold_rc="1")] + rows[1:],
                ):
                    with path.open("w") as stream:
                        w = csv.DictWriter(stream, fieldnames=list(rows[0]))
                        w.writeheader()
                        w.writerows(bad)
                    with self.assertRaises(ValueError):
                        wide.load(wide.exp.run.swe.DEFAULT_PARQUET)

    def test_paths(self):
        for name in (
            "../tests/test.py",
            "-f.py",
            "/tmp/test.py",
            "a | x.py",
            "conftest.py",
        ):
            with self.assertRaises(ValueError):
                wide.command(dict(test_files=[name]))

    def test_baseline(self):
        from rules_correct import subtract

        def addition(name):
            return (
                f"diff --git a/{name} b/{name}\nnew file mode 100644\n"
                f"--- /dev/null\n+++ b/{name}\n@@ -0,0 +1 @@\n+content\n"
            ).encode()

        first = addition("sklearn/_a.pxd")
        second = addition("sklearn/b.pyx")
        real = addition("sklearn/c.py")
        baseline = first + second
        self.assertEqual(subtract(first + real + second, baseline), real)
        for bad in (first, baseline * 1000, baseline.replace(b"content", b"new")):
            with self.assertRaises(ValueError):
                subtract(bad, baseline)
        with self.assertRaises(ValueError):
            subtract(real, real)

    def test_supplements_are_distinct(self):
        import rules_factor_wide
        import rules_original
        import rules_pytest
        import rules_sklearn

        data = wide.exp.run.swe.DEFAULT_PARQUET
        groups = [
            module.load(data)
            for module in (
                factor,
                rules_factor_wide,
                rules_pytest,
                rules_sklearn,
                rules_original,
            )
        ]
        self.assertEqual(list(map(len, groups)), [36, 29, 4, 1, 21])
        self.assertEqual(len(set().union(*groups)), 91)
        self.assertTrue(
            all(x["repo"] != "django/django" for g in groups for x in g.values())
        )

    def test_write_turns(self):
        from rules_behavior import measure

        def command(text):
            return dict(type="tool_start", args={"command": text})

        call = dict(type="model_call")
        prefix = [call, command("sed -n '1,10p' a.py")]
        self.assertIsNone(measure(prefix)["before"])
        result = measure(
            prefix
            + [
                call,
                command("sed -i 's/a/b/' a.py"),
                command("p.write_text(s)"),
                call,
                command("pytest"),
                call,
            ]
        )
        self.assertEqual(result["before"], 1)
        self.assertEqual(result["after"], 2)
        self.assertEqual(result["write_turns"], 1)
        self.assertEqual(result["write_calls"], 2)

    def test_direct_report(self):
        import rules_direct_report as direct

        with direct.CONTROLS.open() as stream:
            tasks = [r["instance_id"] for r in csv.DictReader(stream)]
        rows = [
            dict(
                task=t,
                arm=a,
                rep=str(i),
                requests="1",
                metered="1",
                tools="1",
                passed="1",
                observed_usd="1" if a == "edit" else "2",
                worker_s="1",
            )
            for i in range(1, 4)
            for t in tasks
            for a in ("edit", "both")
        ]
        for invalid in (
            rows[:42],
            rows * 1000,
            rows[:-1],
            [dict(rows[0], metered="0")] + rows[1:],
            [dict(r, task="other") if r["task"] == tasks[0] else r for r in rows],
        ):
            with self.assertRaises(ValueError):
                direct.summarize(invalid)
        self.assertEqual(direct.summarize(rows)["cost_swap_p"], 2**-20)
