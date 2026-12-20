"""Offline checks for pass routing, matched treatment and accounting."""

from collections import Counter
import unittest
from unittest.mock import patch

import loop_audit
import loop_report
import loop_run as loop
import loop_wire as wire


class Review(unittest.TestCase):
    def test_assignment(self):
        plan = loop.schedule(loop.SEED)
        self.assertEqual(len(plan), 72)
        for rep in [1, 2, 3]:
            rows = [r for r in plan if r["repeat"] == rep]
            self.assertEqual({r["task"] for r in rows}, set(loop.cases.ISSUES))
            self.assertEqual(
                Counter(r["clients"][0] for r in rows), {"freehand": 12, "pi": 12}
            )
            for r in rows:
                self.assertEqual(set(r["clients"]), set(loop.CLIENTS))

    def test_routing(self):
        rec = dict(verdict="approve", public="pass", content="APPROVE")
        self.assertIsNone(loop.feedback(rec))
        for public in ("fail", "unchanged", "unverified"):
            self.assertTrue(loop.feedback(dict(rec, public=public)))
        self.assertEqual(loop.parse("APPROVE\n"), "approve")
        self.assertEqual(loop.parse("REVISE\nWrong sign"), "revise")
        for content in (
            "",
            "APPROVE?",
            "REVISE",
            "REVISE\n  ",
            "APPROVE\nbut " + "wrong " * 1000,
        ):
            self.assertEqual(loop.parse(content), "unverified")
            self.assertTrue(
                loop.feedback(dict(rec, verdict=loop.parse(content), content=content))
            )

    def test_dropped_review(self):
        with patch.object(wire, "forward", side_effect=ConnectionError()):
            rec = loop.review("issue", "diff", "pass", "project")
        self.assertEqual(rec["verdict"], "unverified")
        self.assertIsNone(rec["usage"])
        self.assertTrue(loop.feedback(dict(rec, public="pass")))

    def test_wire(self):
        body = dict(
            model=wire.MODEL,
            reasoning_effort="high",
            stream=True,
            messages=[
                dict(role="user", content="first"),
                dict(role="user", content="second"),
            ],
            tools=[dict(function=dict(name="bash"))],
        )
        prompts = ["first", "second"]
        self.assertEqual(len(wire.verify(body, prompts)), 2)
        cutoff = dict(role="user", content=wire.CUTOFF)
        retry = dict(body, messages=body["messages"] + [cutoff])
        self.assertEqual(wire.verify(retry, prompts, 1), wire.verify(body, prompts))
        with self.assertRaises(ValueError):
            wire.verify(retry, prompts)
        with self.assertRaises(ValueError):
            wire.verify(dict(body, messages=retry["messages"] + [cutoff]), prompts, 1)
        for changes in (
            dict(model="other"),
            dict(reasoning_effort="low"),
            dict(thinking={"type": "disabled"}),
            dict(tools=[]),
            dict(messages=body["messages"][1:]),
            dict(messages=body["messages"] * 5),
        ):
            with self.assertRaises(ValueError):
                wire.verify(dict(body, **changes), prompts)

    def test_usage(self):
        u = dict(
            prompt_tokens=21,
            completion_tokens=10,
            total_tokens=31,
            prompt_tokens_details=dict(cached_tokens=4),
            completion_tokens_details=dict(reasoning_tokens=7),
        )
        self.assertEqual(loop_audit.metered([u, u])["output"], 20)
        for v in (22, 10000000):
            with self.assertRaises(ValueError):
                loop_audit.metered(
                    [dict(u, prompt_tokens_details=dict(cached_tokens=v))]
                )
        with self.assertRaises(KeyError):
            loop_audit.metered([dict(u, completion_tokens_details={})])

    def test_failures_count(self):
        rows = [
            dict(
                client="pi",
                draft=v,
                draft_s=20,
                initial_usd=".01",
                initial_inputs=100,
                initial_cached=20,
                initial_output=11,
                initial_reasoning=3,
                initial_tools=5,
                initial_requests=6,
            )
            for v in ("pass", "fail")
        ]
        result = loop_report.summary(rows, "pi", "draft")
        self.assertEqual(result["seconds_per_pass"], 40)
        self.assertEqual(float(result["usd_per_pass"]), 0.02)
        self.assertEqual(result["tools"], 10)
        self.assertIsNone(loop_report.summary(rows[1:], "pi", "draft")["usd_per_pass"])

    def test_interruption(self):
        req = dict(
            model=wire.MODEL,
            returned_model=wire.MODEL,
            effort="high",
            prompts=["x"],
            first_s=0.1,
            duration_s=1,
        )
        done = dict(req, done=True, finish="stop")
        self.assertEqual(loop_audit.streams([req, done], ["x"]), [done])
        with self.assertRaises(ValueError):
            loop_audit.streams([done, req], ["x"])
        row = dict(verdict="approve", final="pass", total_s="10", pair="1")
        rows = [
            row,
            dict(row, revision_missing="1"),
            dict(row, pair="2"),
            dict(row, pair="2"),
        ]
        self.assertEqual(loop_report.clean_pairs(rows), rows[2:])
        rows[-1]["verdict"] = "unverified"
        self.assertEqual(loop_report.clean_pairs(rows), [])


if __name__ == "__main__":
    unittest.main()
