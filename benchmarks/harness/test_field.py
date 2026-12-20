import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import field_effects as effects
import field_run as field
from field_run import wire


class FieldTest(unittest.TestCase):
    def test_schedule(self):
        plan = list(field.schedule(range(36)))
        self.assertEqual(len(plan), 324)
        self.assertEqual(len(set(map(tuple, plan))), 324)
        for i in range(0, 324, 3):
            self.assertEqual({a for _, _, a in plan[i : i + 3]}, set(field.ARMS))

    def test_schema(self):
        for arm in field.ARMS:
            tools = field.schema(arm)
            params = tools[0]["function"]["parameters"]
            self.assertEqual("description" in params["required"], arm == "required")
            self.assertEqual("description" in params["properties"], arm != "absent")
            if arm != "absent":
                label = params["properties"].pop("description")
                self.assertTrue(label["description"].startswith(arm.title() + ":"))
            params["required"] = ["command"]
            self.assertEqual(tools, field.schemas["absent"])

    def test_wire(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "task.txt").write_text("repair")
            system = wire.PROMPTS["pi"]
            tools = field.schemas["required"]
            messages = [
                dict(role="system", content=system),
                dict(role="user", content="repair"),
            ]
            first = wire.digest(
                wire.encode(dict(**wire.OPTIONS, tools=tools, messages=messages))
            )
            row = dict(
                system=wire.digest(system),
                task=wire.digest("repair"),
                messages=2,
                tools=wire.digest(wire.encode(tools)),
                request=first,
            )
            log = folder / "wire.jsonl"
            log.write_text(json.dumps(row) + "\n")
            field.audit(folder, "required", dict(requests=1))
            with self.assertRaises(ValueError):
                field.audit(folder, "optional", dict(requests=1))
            for n in (1, 1000):
                log.write_text(
                    json.dumps(row)
                    + "\n"
                    + (json.dumps(dict(row, tools="wrong")) + "\n") * n
                )
                with self.assertRaises(ValueError):
                    field.audit(folder, "required", dict(requests=n + 1))

    def test_paired(self):
        rows = [
            dict(
                task=t,
                rep=r,
                arm=a,
                passed=int(r == 1),
                observed_usd=i,
                requests=i,
                tools=i,
                worker_s=i,
            )
            for t in ("a", "b")
            for r in (1, 2)
            for i, a in enumerate(field.ARMS, 1)
        ]
        out = effects.summarize(rows, 100)
        self.assertEqual(out["raw_totals"]["required"]["observed_usd_per_pass"], 2)
        self.assertEqual(
            out["comparisons"]["absent_vs_required"]["observed_usd_per_pass"][
                "pct_change_ci95"
            ],
            [200, 200],
        )
        for bad in (
            rows[:-1],
            rows + rows,
            rows + [dict(rows[0], task="z", requests="nan")],
        ):
            with self.assertRaises(ValueError):
                effects.summarize(bad, 10)
        out = effects.summarize([dict(r, passed=0) for r in rows], 10)
        self.assertIsNone(
            out["comparisons"]["absent_vs_required"]["observed_usd_per_pass"][
                "pct_change"
            ]
        )

    def test_followup(self):
        import field_compare
        import field_short

        plan = list(field_short.schedule(range(36)))
        self.assertEqual(len(set(map(tuple, plan))), 72)
        self.assertEqual(sum(a == "short" for _, _, a in plan[::2]), 18)
        rows = [
            dict(
                rep=r,
                task=str(t),
                arm=a,
                passed=1,
                requests=1,
                tools=1,
                observed_usd=1,
                worker_s=1,
            )
            for r, t, a in plan
        ]
        result = field_compare.summarize(rows)
        self.assertEqual(
            result["comparisons"]["short_vs_required"]["requests"]["pct_change"], 0
        )

    def test_batching(self):
        import cross_batching

        rows = [
            dict(
                task=t,
                rep=i,
                arm=a,
                requests=2,
                tools=2,
                extra=1,
                tool_turns=1,
                multi=1,
            )
            for t in range(36)
            for i in (1, 2, 3)
            for a in ("pi-pi", "pi-compact", "fh-pi", "fh-compact")
        ]
        for bad in (rows[:-1], rows[:-1] + rows[:1], rows * 1000):
            with self.assertRaises(ValueError):
                cross_batching.decompose(bad, 5)
        self.assertEqual(cross_batching.decompose(rows, 5)["requests"]["estimate"], 0)

    def test_study_inputs(self):
        import field_studies
        from unittest.mock import patch

        with TemporaryDirectory() as d, patch.object(field_studies, "DATA", Path(d)):
            p = Path(d) / "schema.csv"
            p.write_text("task,repeat,arm\nt,1,base\n")
            with self.assertRaises(ValueError):
                field_studies.clusters("schema.csv")

    def test_turn_markers(self):
        import field_report
        from unittest.mock import patch

        with (
            TemporaryDirectory() as d,
            patch.object(
                field.run.rt.telemetry, "transcript_dir", return_value=Path(d)
            ),
        ):
            p = Path(d)
            (p / "trace").mkdir()
            usage = dict(
                input_tokens=10,
                input_tokens_details=dict(cached_tokens=0),
                output_tokens=2,
            )
            (p / "trace/requests.jsonl").write_text(
                json.dumps(dict(n=1, kind="response", usage=usage)) + "\n"
            )
            stats = dict(
                run_id="sample",
                requests=1,
                metered=1,
                tools=1,
                input=10,
                cached=0,
                output=2,
                estimated_usd=0.0000027,
            )
            marker = json.dumps(dict(type="model_call")) + "\n"
            tool = json.dumps(dict(type="tool_start", args={})) + "\n"
            events = p / "events.jsonl"
            events.write_text(marker + tool)
            self.assertEqual(field_report.trace(stats)["opening_calls"], 1)
            for bad in (tool, tool + marker, marker * 1000 + tool):
                events.write_text(bad)
                with self.assertRaisesRegex(ValueError, "turn markers"):
                    field_report.trace(stats)

    def test_replay_mismatch(self):
        from field_replay import reconcile
        from hashlib import sha256

        with TemporaryDirectory() as d:
            root = Path(d)
            trial = root / "1/task/arm"
            trial.mkdir(parents=True)
            (root / "manifest.json").write_text(
                json.dumps(dict(plan=[[1, "task", "arm"]]))
            )
            patch = b"sample"
            digest = sha256(patch).hexdigest()
            (trial / "model.patch").write_bytes(patch)
            row = dict(
                rep=1,
                task="task",
                arm="arm",
                status="completed",
                tests_modified=False,
                passed=True,
                patch_sha256=digest,
            )
            (trial / "result.json").write_text(json.dumps(row))
            evidence = root / ("task-" + digest + ".json")
            with self.assertRaises(FileNotFoundError):
                list(reconcile(root, {"test": root}))
            evidence.write_text(
                json.dumps(dict(passed=False, infrastructure_error=False))
            )
            with self.assertRaisesRegex(ValueError, "Replay mismatch"):
                list(reconcile(root, {"test": root}))

    def test_exact_sign_flips(self):
        from field_randomization import probability, analyze
        from itertools import product

        for v in (
            [0, 0],
            [1, -1],
            [0, 2, 2, -1],
            [5, 4, 3, 2, 1],
            [-1, -1, -1, -1],
            list(range(-4, 7)),
        ):
            tail = sum(
                abs(sum(x * y for x, y in zip(v, s))) >= abs(sum(v))
                for s in product((-1, 1), repeat=len(v))
            )
            self.assertEqual(probability(v), tail / 2 ** len(v))
        with self.assertRaises(ValueError):
            analyze([])
