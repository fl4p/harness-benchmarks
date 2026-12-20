"""Offline negative controls for the reviewer instruction comparison."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import reviewer_instructions as experiment


class ReviewInstructions(unittest.TestCase):
    def test_effort_blocks(self):
        jobs = experiment.schedule(True)
        self.assertEqual(len(set(map(tuple, jobs))), 72)
        self.assertEqual(len(jobs), 72)
        for i in range(0, len(jobs), 6):
            block = jobs[i : i + 6]
            self.assertEqual(len({k for k, _ in block}), 1)
            self.assertEqual({a for _, a in block}, set(experiment.EFFORT_ARMS))
        for i in range(6):
            self.assertEqual(
                sorted(a for _, a in jobs[i::6]),
                sorted(list(experiment.EFFORT_ARMS) * 2),
            )

    def test_fresh_pairs(self):
        challenger = "pi-extra-low"
        jobs = experiment.schedule(fresh=challenger)
        self.assertEqual(len(jobs), 40)
        self.assertEqual(len(set(map(tuple, jobs))), 40)
        self.assertEqual(sum(a == challenger for _, a in jobs[::2]), 10)
        for (one, a), (two, b) in zip(jobs[::2], jobs[1::2]):
            self.assertEqual(one, two)
            self.assertEqual({a, b}, {"pi-high", challenger})
            prompt = experiment.task(one, challenger)
            self.assertNotIn("Python source tree", prompt)
            self.assertNotIn("Follow\ncall sites", prompt)
            self.assertEqual(
                prompt, experiment.task(one.split("-")[0] + "-1", challenger)
            )
        for arm in ["pi-high", "fh", "pi-extra-outlier"]:
            with self.assertRaisesRegex(ValueError, "invalid challenger"):
                experiment.schedule(fresh=arm)
        supplement = experiment.schedule(fresh="low-only")
        self.assertEqual(len(supplement), 20)
        self.assertEqual({a for _, a in supplement}, {"pi-low"})
        self.assertEqual({k for k, _ in supplement}, {k for k, _ in jobs})

    def test_schedule(self):
        jobs = experiment.schedule()
        self.assertEqual(len(jobs), 48)
        self.assertEqual(len(set(map(tuple, jobs))), 48)
        self.assertEqual(len(set(experiment.EXPECTED.values())), 4)

    def test_metrics(self):
        stats = dict(
            requested_effort="high",
            seconds=1.2,
            tools=15,
            requests=3,
            metered=3,
            input=1000,
            cached=600,
            output=20,
            reasoning=15,
            reported_model=experiment.routing.STANDARD,
            system_sha256=experiment.EXPECTED["pi"],
        )
        stats["estimated_usd"] = experiment.telemetry.estimate(
            dict(provider="fireworks", model=experiment.routing.STANDARD), stats
        )
        self.assertEqual(experiment.verified_metrics(stats, "pi")["tools"], 15)
        old = stats.copy()
        del old["requested_effort"]
        experiment.verified_metrics(old, "pi", legacy=True)
        with self.assertRaisesRegex(ValueError, "wrong requested effort"):
            experiment.verified_metrics(old, "pi")
        with self.assertRaisesRegex(ValueError, "wrong requested effort"):
            experiment.verified_metrics(
                dict(stats, requested_effort="low"), "pi", legacy=True
            )
        self.assertEqual(
            experiment.verified_metrics(
                dict(stats, requested_effort="medium"), "pi-medium"
            )["tools"],
            15,
        )
        for value in (None, "high", "off", 10**8):
            with self.assertRaisesRegex(ValueError, "wrong requested effort"):
                experiment.verified_metrics(
                    dict(stats, requested_effort=value), "pi-medium"
                )
        for override in [
            dict(system_sha256=experiment.EXPECTED["pi-extra"]),
            dict(reported_model="unknown"),
            dict(output=None),
            dict(seconds=float("nan")),
            dict(reasoning=21),
            dict(reasoning=10**8),
            dict(tools=-1),
            dict(metered=2),
            dict(estimated_usd=0.0),
        ]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                experiment.verified_metrics(dict(stats, **override), "pi")

    def test_broken_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            plan = dict(
                jobs=experiment.schedule(),
                cases={},
                task=experiment.TASK,
                extra=experiment.EXTRA,
            )
            for key, _ in plan["jobs"]:
                plan["cases"][key] = {"sha256": "stale"}
            (d / "plan.json").write_text(json.dumps(plan))
            with self.assertRaisesRegex(ValueError, "changed fixture"):
                experiment.check_plan(d)
            plan["jobs"].pop()
            (d / "plan.json").write_text(json.dumps(plan))
            with self.assertRaisesRegex(ValueError, "design changed"):
                experiment.check_plan(d)

    def test_isolation(self):
        experiment.private_root(Path("/private/tmp/local-review"))
        experiment.private_root(Path.home() / "local-review")
        with self.assertRaisesRegex(ValueError, "private directory"):
            experiment.private_root(Path("/opt/sibling-readable"))
        with self.assertRaisesRegex(ValueError, "private directory"):
            experiment.private_root(Path.home() / ".local/share/uv/tools/bench")

    def test_blind_join_and_zero_tool_verdict(self):
        jobs = [["ownership-1", "pi"], ["origin-0", "fh"]]
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(experiment, "check_plan", return_value={"jobs": jobs}),
        ):
            d = Path(tmp)
            for k, arm in jobs:
                p = d / "runs" / (k + "-" + arm)
                p.mkdir(parents=True)
                (p / "answer").write_text("CLEAN")
                stats = dict(
                    seconds=1,
                    tools=0,
                    requests=1,
                    metered=1,
                    input=100,
                    cached=0,
                    output=5,
                    reasoning=1,
                    reported_model=experiment.routing.STANDARD,
                    system_sha256=experiment.EXPECTED[arm],
                )
                stats["estimated_usd"] = experiment.telemetry.estimate(
                    dict(provider="fireworks", model=experiment.routing.STANDARD), stats
                )
                (p / "stats").write_text(json.dumps(stats))
            experiment.blind(d, jobs)
            records = json.loads((d / "blind.json").read_text())
            grades = {r["id"]: [[], 0] for r in records}
            rows = list(experiment.score(d, grades))
            self.assertEqual(
                [(r["case"], r["arm"], r["tools"]) for r in rows],
                [("ownership", "pi", 0), ("origin", "fh", 0)],
            )
            with self.assertRaisesRegex(ValueError, "incomplete scorecard"):
                list(experiment.score(d, {}))
            (d / "blind.json").write_text(json.dumps(records * 2))
            with self.assertRaisesRegex(ValueError, "duplicate ID"):
                list(experiment.score(d, grades))
