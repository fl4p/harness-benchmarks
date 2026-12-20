"""Offline checks for the transcript-advice crossover."""

from collections import Counter
import unittest

import advice_report as report
import advice_retry
import advice_run as exp
import decision_run
import run


class Advice(unittest.TestCase):
    def test_idle_retry(self):
        stamps = [dict(request="same", schema="bash", system="stock")] * 2
        times = [
            dict(event=e, t=t)
            for e, t in [
                ("send", 1),
                ("first", 2),
                ("done", 303),
                ("send", 304),
                ("first", 305),
                ("done", 308),
            ]
        ]
        log = [dict(type="model_call"), dict(type="retry", layer="stream")]
        done = dict(
            t=304.1,
            request_hash="same",
            duration_s=3.8,
            done=True,
            finish="stop",
            usage={"prompt_tokens": 9},
        )
        late = dict(t=1.1, request_hash="same", duration_s=600, status=504)
        wire, stats = advice_retry.align([done, late], stamps, times, log)
        self.assertEqual(wire[0]["duration_s"], 302)
        self.assertEqual(late["duration_s"], 600)
        self.assertEqual(stats["late_relay_s"], 298.1)
        self.assertEqual(stats["client_retries"], 1)
        for bad in (
            ([done], stamps, times, log),
            ([done, late], stamps, times, [dict(type="model_call")] * 2),
            ([done, late], [dict(stamps[0], schema="other"), stamps[1]], times, log),
            ([], stamps, times, log),
            ([done], stamps, times, log[:1]),
            ([done], stamps, times, [dict(type="model_call")] * 2),
            ([done], stamps, [*times[:2], dict(event="done", t=301), *times[3:]], log),
            ([done], [dict(stamps[0], schema="other"), stamps[1]], times, log),
            ([done, dict(late, usage={})], stamps, times, log),
            ([done, dict(late, request_hash="bad")], stamps, times, log),
            ([done, late] * 1000, stamps, times, log),
        ):
            with self.assertRaises(ValueError):
                advice_retry.align(*bad)

    def test_exact_deletion(self):
        stock = exp.harness.batch.stock()
        messages = exp.templates(stock)
        self.assertEqual(messages["base"], stock)
        deletion = (
            "Your editable context is stored in {transcript_path}. "
            "The framework writes it after every turn. "
            "You can edit it to remove, shorten or reorganize anything; if the file changes, your version is what gets sent next. "
            "Good context management should reduce overhead and remove irrelevant information from the context so you can stay more focused and do better work. "
        )
        self.assertEqual(stock.count(deletion), 1)
        self.assertEqual(messages["trim"], stock.replace(deletion, ""))
        self.assertIn(
            "To view an image, add it as {image_part} to {transcript_path}",
            messages["trim"],
        )
        self.assertNotEqual(messages["trim"], decision_run.screened(stock))

    def test_balanced_pairs(self):
        plan = exp.schedule()
        self.assertEqual([j["pair"] for j in plan], list(range(1, 65)))
        for task in exp.ISSUES:
            js = [j for j in plan if j["task"] == task]
            self.assertEqual([j["repeat"] for j in js], [1, 2])
            self.assertEqual(js[0]["clients"], js[1]["clients"][::-1])
        for r in (1, 2):
            self.assertEqual(
                Counter(j["clients"][0] for j in plan if j["repeat"] == r),
                dict.fromkeys(exp.ARMS, 16),
            )

    def test_reject_drift(self):
        ref = run.read(exp.DATA / "decision-manifest.json")
        hashes = {
            k: exp.h.digest(v.encode())
            for k, v in exp.templates(exp.harness.batch.stock()).items()
        }
        m = dict(
            ref,
            system=hashes,
            plan=exp.schedule(),
            seed=exp.SEED,
            schema=dict.fromkeys(exp.ARMS, ref["schema"]["000"]),
            preregistration=exp.PREREG,
        )
        exp.verify(m)
        for override in (
            dict(plan=m["plan"][:-1]),
            dict(plan=m["plan"] * 100),
            dict(system=dict(hashes, trim=ref["system"]["100"])),
            dict(memory_hash=None),
            dict(preregistration={}),
            dict(schema=dict(m["schema"], trim="different")),
        ):
            with self.assertRaises(ValueError):
                exp.verify({**m, **override})

    def test_missing_pairs(self):
        rows = [
            dict(
                arm=a,
                pair=j["pair"],
                task=j["task"],
                repeat=str(j["repeat"]),
                missing=int(j["pair"] == 1 and a == "trim"),
            )
            for j in exp.schedule()
            for a in j["clients"]
        ]
        samples = dict(report.samples(rows))
        self.assertEqual([len(g) for g in report.groups(samples["all"])], [64, 64])
        self.assertEqual(
            [len(g) for g in report.groups(samples["metered_pairs"])], [63, 63]
        )
        for bad in ([], rows[1:], rows * 1000):
            with self.assertRaises(ValueError):
                report.groups(bad)
        with self.assertRaises(ValueError):
            list(report.samples([dict(r, missing=1) for r in rows]))

    def test_bad_usage(self):
        good = dict(
            {k: 1 for k in report.measures.MEASURES},
            requests=2,
            turns=1,
            opening=1,
            missing=0,
        )
        report.prepare([good])
        for override in (
            dict(wall_s="nan"),
            dict(requests=3),
            dict(reasoning=2),
            dict(reasoning=10**9),
            dict(missing=-1),
        ):
            with self.assertRaises(ValueError):
                report.prepare([{**good, **override}])
