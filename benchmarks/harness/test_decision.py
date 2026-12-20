"""Verify treatment isolation and the randomized crossover design."""

from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import decision_context
import decision_run as exp
import decision_report as report
import prompt_report
import run


class Decisions(unittest.TestCase):
    def test_context_provenance(self):
        with tempfile.TemporaryDirectory() as t:
            data = Path(t)
            path = data / "decision-context.csv"
            manifest = data / "decision-manifest.json"
            manifest.write_text("{}")
            row = dict(pair="1", arm="000", first_input=15, requests=3, inputs=100)
            obs = dict(pair="1", arm="000", peak=60, transcript_edits=0)
            with (
                patch.object(prompt_report, "load", return_value=[row]),
                patch.object(decision_context, "measure", return_value=obs),
                patch("builtins.print"),
            ):
                decision_context.main(data, True)
                decision_context.main(data, False)
                original = path.read_text()
                for bad in (original.replace("60", "61"), original * 1000, ""):
                    path.write_text(bad)
                    with self.assertRaisesRegex(ValueError, "stale context"):
                        decision_context.main(data, False)
                path.write_text(original)
                manifest.write_text('{"data_hash":"other"}')
                with self.assertRaisesRegex(ValueError, "stale context"):
                    decision_context.main(data, False)

    def test_reference_preflight(self):
        m = run.read(report.DATA / "decision-manifest.json")
        with exp.combined():
            report.verify(m, report.DATA)
            for key in ("runtime", "memory_hash", "prompts", "calibration"):
                with self.assertRaises(ValueError):
                    report.verify(dict(m, **{key: None}), report.DATA)

    def test_context_peaks(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            d = root / "pair-001/000"
            session = d / "fh/sessions/one"
            (session / ".state").mkdir(parents=True)
            (session / "config.json").write_text("{}")
            (session / ".state/meta.json").write_text(
                json.dumps(
                    dict(
                        status="done",
                        input_tokens=100,
                        last_context_tokens=25,
                        transcript_edits=1,
                    )
                )
            )
            row = dict(
                pair="1", arm="000", inputs=100, first_input=15, requests=3, missing=0
            )
            for counts in ([15, 60, 25], [], [15, 60], [15, -1, 86], [15, 6000000, 25]):
                (d / "wire-1").write_text(
                    "".join(
                        json.dumps({"usage": {"prompt_tokens": n}}) + "\n"
                        for n in counts
                    )
                )
                if counts == [15, 60, 25]:
                    result = decision_context.measure(root, row)
                    self.assertEqual(
                        (result["peak"], result["transcript_edits"]), (60, 1)
                    )
                    with self.assertRaises(ValueError):
                        decision_context.measure(root, dict(row, missing=1))
                else:
                    with self.assertRaises(ValueError):
                        decision_context.measure(root, row)

    def test_matched_effects(self):
        rows = [
            dict(
                task=task,
                arm=arm,
                missing=int(task == "gutter" and arm == "000"),
                **{k: int(arm[1]) for k in report.MEASURES},
            )
            for task in exp.ISSUES
            for arm in exp.ARMS
        ]
        for i in range(3):
            full = report.matches(rows, i)
            self.assertEqual(list(map(len, full)), [128, 128])
            self.assertEqual(list(map(len, report.matches(rows, i, True))), [127, 127])
            for a, b in zip(*full, strict=True):
                self.assertEqual((a["task"], a["repeat"]), (b["task"], b["repeat"]))
                self.assertEqual(a["arm"][i] + b["arm"][i], "01")
            for e in report.contrasts(full):
                self.assertEqual(e["delta"], int(i == 1))
                self.assertEqual(e["low"], e["high"])
        for bad in ([], rows[:-1], rows * 2):
            with self.assertRaises(ValueError):
                report.matches(bad, 0)

    def test_holm(self):
        self.assertEqual(report.holm([0.02, 0.01, 0.021]), [0.04, 0.03, 0.04])
        self.assertEqual(report.holm([None, 0.01, 0.6]), [None, 0.03, 1.0])
        with self.assertRaises(ValueError):
            report.holm([1.3])

    def test_schedule(self):
        plan = exp.schedule()
        self.assertEqual(len(plan), 128)
        self.assertEqual(len({j["pair"] for j in plan}), 128)
        for task in exp.ISSUES:
            self.assertEqual(
                sorted(a for j in plan if j["task"] == task for a in j["clients"]),
                list(exp.ARMS),
            )
        for r in range(1, 5):
            for position in range(2):
                counts = Counter(
                    j["clients"][position] for j in plan if j["repeat"] == r
                )
                self.assertEqual(counts, dict.fromkeys(exp.ARMS, 4))

    def test_permutation_checks(self):
        with exp.combined():
            good = dict(
                seed=exp.SEED,
                model=exp.wire.MODEL,
                effort="high",
                plan=exp.schedule(),
                issues=exp.ISSUES,
                schema=dict.fromkeys(exp.ARMS, "bash"),
                system={a: a for a in exp.ARMS},
            )
            prompt_report.design(good, exp)
            for bad in (
                dict(system={**good["system"], "010": "000"}),
                dict(plan=good["plan"][:-1]),
                dict(plan=good["plan"] * 1000),
                dict(schema={**good["schema"], "100": "altered"}),
            ):
                with self.assertRaises(ValueError):
                    prompt_report.design(dict(good, **bad), exp)

    def test_independent_edits(self):
        stock = exp.trial.batch.stock()
        for name in (
            "identity",
            "tool",
            "bash",
            "concise",
            "paths",
            "done",
            "transcript",
            "cwd",
        ):
            with patch.object(exp, "SCREEN", name):
                messages = exp.templates(stock)
                self.assertEqual(messages["000"], stock)
                self.assertEqual(len(set(messages.values())), 8)
                for bits, msg in messages.items():
                    self.assertEqual(msg.count(exp.EDIT), int(bits[1]))
                    self.assertEqual(msg.count(exp.GROUP), int(bits[2]))
                    self.assertEqual(
                        msg.split("\n\n" + exp.EDIT)[0].split("\n\n" + exp.GROUP)[0],
                        exp.screened(stock) if bits[0] == "1" else stock,
                    )

    def test_integration(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as t:
            root = Path(t).resolve()
            templates, tools = exp.probe(root, "sample")
            for arm in exp.ARMS:
                d = root / "probe" / arm
                req = list(run.lines(d / "tools.jsonl"))
                self.assertEqual(len(req), 2)
                for row in req:
                    self.assertEqual(row["schema"], exp.trial.fingerprint(tools))
                    self.assertEqual(
                        row["system"], exp.h.digest(exp.expanded(templates, d).encode())
                    )
