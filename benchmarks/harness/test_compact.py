"""Offline crossover checks, including negative controls for mixed harness audits."""

from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest

import compact_run as exp
import compact_report as report
import run


class Compact(unittest.TestCase):
    def test_pi_timeout(self):
        timeout = dict(
            type="tool_execution_end",
            toolName="bash",
            durationMs=120008,
            isError=True,
            result=dict(
                content=[dict(type="text", text="Command timed out after 120 seconds")]
            ),
        )
        events = report.audit.pi_events
        (row,) = events([timeout], False)
        self.assertEqual(row["result"]["structuredContent"]["exit_code"], -1)
        self.assertNotIn("structuredContent", timeout["result"])
        for bad in (
            dict(result={}),
            dict(durationMs=119999),
            dict(durationMs=-1e9),
            dict(isError=False),
            dict(toolName="unexpected"),
        ):
            with self.assertRaises(ValueError):
                list(events([{**timeout, **bad}], False))

    def test_pi_retries(self):
        begin = dict(type="turn_start")
        fail = dict(type="turn_end", message=dict(stopReason="error"), toolResults=[])
        ok = dict(type="turn_end", message=dict(stopReason="stop"), toolResults=[])
        log = [
            begin,
            fail,
            dict(type="auto_retry_start"),
            begin,
            dict(type="auto_retry_end", success=True),
            ok,
        ]
        wire = [dict(request_hash="a"), dict(request_hash="a", usage={"tokens": 1})]
        check = report.audit.pi_retries
        self.assertEqual(check(log, wire), 1)
        self.assertEqual(check([begin, ok], wire[1:]), 0)
        for bad, requests in (
            (log, wire[:-1]),
            (log[:-1], wire),
            (log * 100, wire),
            ([begin, dict(type="tool_execution_start"), *log[1:]], wire),
            (log, [dict(request_hash="other"), wire[1]]),
            (log, [wire[1]] * 2),
            (log[:2] + log[3:], wire),
        ):
            with self.assertRaises(ValueError):
                check(bad, requests)

    def test_schedule(self):
        plan = exp.schedule()
        self.assertEqual(len(plan), 96)
        self.assertEqual([j["pair"] for j in plan], list(range(1, 97)))
        for j in plan:
            self.assertCountEqual(j["clients"], exp.ARMS)
        for t in exp.ISSUES:
            js = [j for j in plan if j["task"] == t]
            self.assertEqual([j["repeat"] for j in js], [1, 2, 3])
            for a in exp.ARMS:
                self.assertEqual(len({j["clients"].index(a) for j in js}), 3)
        for a in exp.ARMS:
            self.assertCountEqual(
                Counter(j["clients"].index(a) for j in plan).values(), [19] * 4 + [20]
            )

    def test_isolation(self):
        messages = exp.templates("PI")
        self.assertEqual(messages["mini"], exp.adapted_run.ADAPTED)
        self.assertEqual(messages["base"], exp.harness.batch.stock())
        self.assertEqual(messages["edit"], messages["mini"] + "\n\n" + exp.trial.EDIT)
        self.assertEqual(messages["both"], messages["edit"] + "\n\n" + exp.trial.GROUP)
        self.assertEqual(len(set(messages.values())), 5)

    def test_pairs(self):
        rows = [
            dict(
                arm=a,
                task=j["task"],
                repeat=j["repeat"],
                missing=int(a == "pi" and j["pair"] == 3),
            )
            for j in exp.schedule()
            for a in j["clients"]
        ]
        samples = dict(report.match(rows, "pi", "mini"))
        self.assertEqual([len(g) for g in samples["all"]], [96, 96])
        self.assertEqual([len(g) for g in samples["metered_pairs"]], [95, 95])
        for bad in ([], rows[5:], rows * 100, [dict(r, missing=1) for r in rows]):
            with self.assertRaises(ValueError):
                list(report.match(bad, "pi", "mini"))

    def test_real_clients(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            root = Path(tmp).resolve()
            messages, tools = exp.probe(root, "example context")
            self.assertNotEqual(tools["pi"], tools["base"])
            for arm in exp.ARMS:
                d = root / "probe" / arm
                self.assertTrue((d / "work/.tmp/executed").is_file())
                system = (
                    exp.render(messages, d)
                    if arm == "pi"
                    else exp.expanded(messages, d)
                )
                stamps = list(run.lines(d / "tools.jsonl"))
                self.assertEqual(len(stamps), 2)
                for stamp in stamps:
                    self.assertEqual(stamp["system"], exp.h.digest(system.encode()))
                    self.assertEqual(
                        stamp["schema"], exp.harness.fingerprint(tools[arm])
                    )
            pi = root / "probe/pi"
            send = exp.transport(messages, tools, {pi}, lambda raw, p: None)
            body = dict(
                messages=[
                    dict(role="system", content=exp.render(messages, pi)),
                    dict(role="user", content="task"),
                ],
                tools=tools["base"],
            )
            with self.assertRaises(ValueError):
                send(json.dumps(body).encode(), "mock")
            self.assertEqual(len(list(run.lines(pi / "tools.jsonl"))), 2)
