"""Offline checks for controlled parent decisions, matching and analysis."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from collections import Counter

import paired
import handoff_trial as h
import handoff_clients as clients


class Trial(unittest.TestCase):
    def test_design_balanced(self):
        jobs = h.design()
        self.assertEqual(len(jobs), 30)
        self.assertEqual({name for name, _, _ in jobs}, set(paired.CASES))
        self.assertEqual(
            Counter(client for _, client, _ in jobs), dict.fromkeys(h.CLIENTS, 10)
        )
        self.assertEqual(
            Counter(Counter(order for _, _, order in jobs).values()), {5: 6}
        )
        self.assertTrue(all(set(order) == set(h.ARMS) for _, _, order in jobs))

    def test_no_hidden_or_reference_in_shared_prompt(self):
        case = dict(
            paired.CASES["iso-week"], hidden="sensitive", gold={"code.py": "secret"}
        )
        prompt = h.transcript(case)
        self.assertNotIn("sensitive", prompt)
        self.assertNotIn("secret", prompt)
        self.assertIn("test_public.py", prompt)

    def test_invalid_proposal_and_paths(self):
        c = paired.CASES["iso-week"]
        for obj in (
            {},
            {"files": {"test_public.py": "pass"}},
            {"files": {"../other.py": "bad"}},
            {"files": {"reports.py": 1}},
        ):
            self.assertIsNone(h.apply(c, c["files"], obj))
        self.assertEqual(h.decode('OK\n{"accept":true}'), {})
        self.assertEqual(h.decode('```json\n{"accept":true}\n```'), {"accept": True})

    def test_native_meters(self):
        ev = [
            dict(type="item.completed", item={"type": "agent_message", "text": "ok"}),
            dict(
                type="turn.completed",
                usage=dict(input_tokens=30, cached_input_tokens=20, output_tokens=5),
            ),
        ]
        self.assertEqual(clients.parse("codex", ev)[1]["usd"], "0.0002880000")
        with self.assertRaises(ValueError):
            clients.parse("codex", ev[:1])
        with self.assertRaises(ValueError):
            clients.parse("pi", [])
        with self.assertRaises(ValueError):
            clients.parse("claude", [dict(type="result", is_error=True)])

    def test_common_verification(self):
        c = paired.CASES["iso-week"]
        calls = []

        def ask(client, prompt):
            calls.append(prompt)
            return json.dumps(
                {"accept": True}
                if "Independently verify" in prompt
                else {"files": c["gold"], "indices": [], "tip": "check"}
            ), dict(inputs=100, cached=0, cache_write=0, output=5, usd="0.001")

        def child(*args):
            return (
                dict(input=50, cached=0, output=2, estimated_usd=0.00001, requests=1),
                [],
                {**c["files"], **c["gold"]},
            )

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(h, "decision", side_effect=ask),
            patch.object(h, "launch", side_effect=child),
        ):
            root = Path(tmp).resolve()
            for position, arm in enumerate(h.ARMS):
                d = root / c["name"] / arm
                tree = h.setup(d / "work", c)
                (d / "tree").write_text(tree)
                (d / "approved.json").write_text(
                    json.dumps(
                        dict(
                            root=str(d / "work"),
                            role="worker",
                            provider="fireworks",
                            notes=h.NOTES,
                        )
                    )
                )
                result = h.attempt(root, c["name"], "codex", arm, position)
                self.assertEqual(result["grade"], "pass")
                self.assertEqual(result["parent_calls"], 1 if arm == "auto" else 2)
            verify = [s for s in calls if "Independently verify" in s]
            self.assertEqual(len(verify), 3)
            self.assertEqual(len(set(verify)), 1)
            self.assertTrue(all(s.startswith(h.transcript(c)) for s in calls))


class FrozenTrial(unittest.TestCase):
    def test_pilot_cannot_resume_after_error(self):
        job = h.design()[0]
        name, client, order = job
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i, arm in enumerate(order):
                d = root / name / arm
                d.mkdir(parents=True)
                (d / "row.json").write_text(
                    json.dumps(
                        dict(
                            task=name,
                            client=client,
                            position=i,
                            arm=arm,
                            error="TimeoutError" if i == 2 else "",
                            grade="pass",
                            parent_usd="1",
                            child_usd="0",
                        )
                    )
                )
            with self.assertRaises(RuntimeError):
                h.require_pilot(root, job)
            with self.assertRaises(RuntimeError):
                h.run_task(root, job)

    def test_saved_meters_and_design(self):
        import csv
        from decimal import Decimal
        from price import price
        from parent_history import ROOT

        folder = ROOT / "docs/harness-samples"
        plan = json.loads((folder / "parent-handoff-plan.json").read_text())
        self.assertEqual(plan["fixtures"], h.digest(paired.SUITE))
        self.assertEqual(plan["order"], json.loads(json.dumps(h.design())))
        with (folder / "parent-handoff.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 90)
        for task, client, order in plan["order"]:
            c = paired.CASES[task]
            prefix = (
                plan["prefix_intro"]
                + json.dumps(dict(task=c["prompt"], files=c["files"]), sort_keys=True)
                + "\n"
            )
            triad = [r for r in rows if r["task"] == task]
            self.assertEqual([r["arm"] for r in triad], order)
            self.assertEqual(len({r["tree"] for r in triad}), 1)
            for r in triad:
                self.assertEqual(r["client"], client)
                self.assertEqual(r["prefix"], h.digest(prefix))
                total = Decimal(0)
                tokens = 0
                for phase in ("prepare", "draft", "verify"):
                    if r[phase + "_usd"]:
                        counts = {
                            k: r[phase + "_" + k]
                            for k in ("inputs", "output", "cached", "cache_write")
                        }
                        amount = price(dict(counts, model=clients.CARD[client]))["usd"]
                        self.assertEqual(amount, r[phase + "_usd"])
                        total += Decimal(amount)
                        tokens += int(counts["inputs"]) + int(counts["output"])
                self.assertEqual(total, Decimal(r["parent_usd"]))
                self.assertEqual(tokens, int(r["parent_tokens"]))
                if r["arm"] != "solo":
                    child = price(
                        dict(
                            inputs=r["child_input"],
                            output=r["child_output"],
                            cached=r["child_cached"],
                            cache_write=0,
                            model="direct",
                        )
                    )
                    self.assertEqual(Decimal(child["usd"]), Decimal(r["child_usd"]))
                    self.assertEqual(
                        int(r["child_tokens"]),
                        int(r["child_input"]) + int(r["child_output"]),
                    )
        summary = h.summarize(rows, draws=100)
        self.assertEqual(summary["common_metered_tasks"], 30)
        self.assertEqual(
            {a: x["passed"] for a, x in summary["by_arm"].items()},
            dict(auto=30, manual=28, solo=30),
        )
