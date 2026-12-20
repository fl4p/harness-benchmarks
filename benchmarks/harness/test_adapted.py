"""Verify isolation, assignment and regression setup without provider requests."""

import ast
from pathlib import Path
import tempfile
import unittest

import adapted_holdout as extra
import adapted_report
import adapted_run as exp
import history_fixtures as h
import prompt_run
import run


class AdaptedTrial(unittest.TestCase):
    def test_isolation(self):
        baseline = prompt_run.schedule()
        self.assertEqual(len(exp.schedule()), 72)
        with extra.holdout():
            plan = exp.schedule()
            self.assertEqual(len(plan), 24)
            self.assertIn("adapted_holdout.py", exp.hashes())
            for rep in range(1, 4):
                group = [j for j in plan if j["repeat"] == rep]
                self.assertEqual(sorted(j["task"] for j in group), sorted(extra.ISSUES))
                self.assertEqual(sum(j["clients"][0] == "base" for j in group), 4)
        self.assertEqual(prompt_run.schedule(), baseline)
        self.assertEqual(exp.SEED, 9129)
        self.assertEqual(prompt_run.ARMS, ("base", "pi_prompt"))

    def test_local_probe(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as t:
            root = Path(t).resolve()
            templates, tools = exp.probe(root, "sample")
            self.assertEqual(templates["base"], exp.trial.batch.stock())
            self.assertIn("FreeHand", templates["adapted"])
            self.assertNotIn("pi", templates["adapted"].lower().split())
            for arm in exp.ARMS:
                d = root / "probe" / arm
                stamps = list(run.lines(d / "tools.jsonl"))
                self.assertEqual(len(stamps), 2)
                for stamp in stamps:
                    self.assertEqual(
                        stamp["system"], h.digest(exp.expanded(templates, d).encode())
                    )
                    self.assertEqual(stamp["schema"], exp.fingerprint(tools))

    def test_tampering(self):
        ref = dict(
            runtime={},
            model=exp.wire.MODEL,
            effort="high",
            memory_hash="memory",
            system={"base": "stock"},
            schema={"base": "bash"},
            calibration=[],
            prompts={},
            issues=exp.cases.ISSUES,
        )
        manifest = dict(
            ref,
            seed=exp.SEED,
            plan=exp.schedule(),
            jobs=24,
            system=dict(base="stock", adapted=h.digest(exp.ADAPTED.encode())),
            schema=dict(base="bash", adapted="bash"),
        )
        adapted_report.verify(manifest, ref, False)
        for change in (
            dict(system=dict(base="stock", adapted="changed")),
            dict(memory_hash="other"),
            dict(plan=manifest["plan"][:-1]),
            dict(plan=manifest["plan"] * 1000),
            dict(schema=dict(base="other", adapted="other")),
            dict(prompts={"extra": "unexpected"}),
        ):
            with self.assertRaises(ValueError):
                adapted_report.verify(dict(manifest, **change), ref, False)

    def test_hidden_method_bodies(self):
        def bodies(files, names):
            return {
                f.name: [
                    ast.dump(stmt)
                    for stmt in f.body
                    if not isinstance(stmt, ast.ImportFrom)
                ]
                for content in files.values()
                for f in ast.walk(ast.parse(content))
                if isinstance(f, ast.FunctionDef) and f.name in names
            }

        for _, rev, selection in extra.CASES:
            original, names = h.tests(rev, selection)
            deferred, after = extra.regression(rev, selection)
            self.assertEqual(after, names)
            self.assertTrue(names)
            self.assertEqual(bodies(original, names), bodies(deferred, names))
