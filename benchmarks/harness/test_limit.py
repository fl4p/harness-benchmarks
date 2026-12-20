"""Offline checks for the 6,000-character FreeHand comparison."""

import csv
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from boundary_report import digest
import limit_client
import limit_grade
import limit_history
import limit_report
import limit_run


class Rendering(unittest.TestCase):
    def test_outbound_messages_and_credit(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "trace").mkdir()

            def write(name, events):
                (root / name).write_text("".join(json.dumps(e) + "\n" for e in events))

            write("trace/blobs.jsonl", [dict(h="t", v=dict(role="tool", content="ok"))])
            write(
                "trace/requests.jsonl",
                [
                    dict(kind="response", usage=dict(input_tokens=2000)),
                    dict(kind="request", add=["t"]),
                    dict(
                        kind="response",
                        usage=dict(input_tokens_details=dict(cached_tokens=1800)),
                    ),
                ],
            )
            events = [
                dict(type="model_call"),
                dict(type="tool_start", args=dict(command="echo ok")),
                dict(type="tool_end", result="ok"),
                dict(type="model_call"),
            ]
            write("events.jsonl", events)
            write("lengths.jsonl", [dict(chars=2)])
            self.assertEqual(limit_grade.followups(root, root)["cache_shortfall"], 70)
            events[2]["result"] = "changed"
            write("events.jsonl", events)
            with self.assertRaisesRegex(ValueError, "displayed results changed"):
                limit_grade.followups(root, root)

    def test_explicit_ranges(self):
        source = "cd /testbed && sed -n '50,70p' src/x.py"
        for nxt in ["sed -n 25,50p src/x.py", 'sed -n "60,65p" src/x.py']:
            self.assertTrue(limit_grade.overlaps(source, nxt))
        for nxt in [
            "sed -n '71,80p' src/x.py",
            "sed -n 50,70p lib/x.py",
            "cat src/x.py",
        ]:
            self.assertFalse(limit_grade.overlaps(source, nxt))

    def test_receipt_matches_exact_result(self):
        def fake(original, limit, path):
            return (
                original[: limit // 2]
                + f"\n…[{len(original) - limit} chars truncated]…\n"
                + original[-limit // 2 :]
            )

        agent = SimpleNamespace(truncate_middle=fake)
        with tempfile.TemporaryDirectory() as td:
            evidence = Path(td) / "receipts"
            events = Path(td) / "events"
            limit_client.instrument(agent, 6000, evidence)
            shown = agent.truncate_middle(
                "α" * 3000 + "中" * 15 + "ω" * 3000, 40000, "host.log"
            )
            self.assertNotIn("host.log", shown)

            def write(body):
                events.write_text(
                    json.dumps(dict(type="tool_end", result=body + "\n[exit 0, 0.1s]"))
                    + "\n"
                )

            write(shown)
            self.assertEqual(
                limit_run.verify(events, evidence, 6000), dict(clipped=1, removed=15)
            )
            with self.assertRaises(ValueError):
                limit_run.verify(events, evidence, 40000)
            write(shown + "x")
            with self.assertRaises(ValueError):
                limit_run.verify(events, evidence, 6000)
            events.write_text("")
            with self.assertRaises(ValueError):
                limit_run.verify(events, evidence, 6000)

    def test_reference_token_scenario(self):
        a, b = "x" * 6500, "ok"
        metrics = limit_history.token_scenario([a, b], [3, 1], lambda t: t)
        self.assertEqual(metrics["tokens"], 6502)
        self.assertEqual(metrics["tokens_with_replays"], 19502)
        self.assertEqual(metrics["less_6000"], 500 - len("\n…[500 chars truncated]…\n"))
        self.assertEqual(metrics["less_6000_with_replays"], 3 * metrics["less_6000"])
        with self.assertRaises(ValueError):
            limit_history.token_scenario([a], [0], lambda t: t)


class PublicReplay(unittest.TestCase):
    def setUp(self):
        path = limit_report.DATA
        self.meta = json.loads(path.with_suffix(".json").read_text())
        with path.open() as fp:
            self.rows = list(csv.DictReader(fp))

    def replay(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "attempts.csv"
            with path.open("w", newline="") as fp:
                w = csv.DictWriter(fp, fieldnames=self.rows[0])
                w.writeheader()
                w.writerows(self.rows)
            self.meta["csv"] = digest(path)
            path.with_suffix(".json").write_text(json.dumps(self.meta))
            return limit_report.load(path)

    def test_real_panel_and_reused_run(self):
        self.assertEqual(len(self.replay()), 24)
        self.rows[0]["run_id"] = self.rows[1]["run_id"]
        with self.assertRaises(ValueError):
            self.replay()

    def test_bad_counts(self):
        for extra in (1, 10**9):
            self.rows[0]["clipped"] = int(self.rows[0]["tools"]) + extra
            with self.assertRaises(ValueError):
                self.replay()

    def test_mutated_both_prompts(self):
        self.rows[0]["prompt"] = self.rows[12]["prompt"] = "f" * 64
        with self.assertRaises(ValueError):
            self.replay()

    def test_changed_helper(self):
        self.meta["wire"] = "a" * 64
        with self.assertRaises(ValueError):
            self.replay()
