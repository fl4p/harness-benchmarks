"""Offline balance, intervention, request matching and cost controls."""

from collections import Counter
import copy
from pathlib import Path
import tempfile
import unittest

import schema_run as exp
import schema_report as report


class BashSchema(unittest.TestCase):
    def test_schedule(self):
        plan = exp.schedule()
        self.assertEqual(len(plan), 72)
        for rep in [1, 2, 3]:
            rows = [j for j in plan if j["repeat"] == rep]
            self.assertEqual(
                Counter(j["clients"][0] for j in rows), {"base": 12, "lean": 12}
            )
            self.assertEqual({j["task"] for j in rows}, set(exp.cases.ISSUES))
            self.assertTrue(all(set(j["clients"]) == set(exp.ARMS) for j in rows))

    def test_contrast(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as t:
            schemas = exp.probe(Path(t).resolve(), "sample")
        exp.compare(schemas)
        for arm in exp.ARMS:
            wrong = copy.deepcopy(schemas)
            wrong[arm][0]["function"]["parameters"]["properties"]["timeout_s"][
                "type"
            ] = "string"
            with self.assertRaises(ValueError):
                exp.compare(wrong)
        with self.assertRaises(ValueError):
            exp.compare(dict(schemas, lean=schemas["base"]))

    def test_request_match(self):
        wire = [dict(request_hash="a"), dict(request_hash="b")]
        tools = [
            dict(request="a", schema="matched"),
            dict(request="b", schema="matched"),
        ]
        report.verified_requests(wire, tools, "matched")
        for bad in (
            [],
            tools[:1],
            tools[::-1],
            tools * 1000,
            [tools[0], dict(tools[1], schema="wrong")],
        ):
            with self.assertRaises(ValueError):
                report.verified_requests(wire, bad, "matched")
        with self.assertRaises(ValueError):
            report.verified_requests([], [], "matched")

    def test_denominators(self):
        rows = [
            dict(
                arm=arm,
                task="one",
                passed=int(i == 1 or arm == "base"),
                usd=1,
                wall_s=3,
            )
            for i in [1, 2]
            for arm in exp.ARMS
        ]
        self.assertEqual([x["delta"] for x in report.ratios(rows)], [2, 2])
        for r in rows:
            r["passed"] = 0
        self.assertTrue(
            all(x["delta"] is None and x["low"] is None for x in report.ratios(rows))
        )


if __name__ == "__main__":
    unittest.main()
