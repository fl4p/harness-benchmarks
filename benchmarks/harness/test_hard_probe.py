"""Offline checks for scratch verification, the matched comparator and routing."""

import csv
import io
from contextlib import redirect_stdout
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import hard_claim_summary as summary
import hard_effort_claims as claims
import hard_escalation as routes
import hard_probe as hp


class HardProbe(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def test_contradiction_contrast(self):
        rows = [
            dict(suite="one", task=k, arm=arm, verdict=v)
            for k in ("a", "b")
            for arm, v in [("native-low", "F"), ("native-high", "R")]
        ]
        f = summary.summarize(rows, "F")[-1]
        self.assertEqual((f["diff"], f["p"]), (1, 0.5))
        self.assertEqual(summary.summarize(rows, "FR")[-1]["diff"], 0)

    def test_shared_task_names(self):
        rows = [
            dict(suite=s, task=k, arm=arm, verdict=v)
            for s in ("one", "two")
            for k in ("a", "b")
            for arm, v in [("native-low", "S"), ("native-high", "F")]
        ]
        self.assertEqual(summary.summarize(rows)[-1]["p"], 0.125)

    def test_clean_cannot_be_graded_as_a_hit(self):
        j = hp.jobs()[0]
        dest = hp.hr.path(self.d, j)
        dest.mkdir(parents=True)
        for flag in ("ROUTINE", "ESCALATE"):
            text = f"CLEAN\n{flag}\n"
            (dest / "answer").write_text(text)
            hp.hr.blind(self.d, [j])
            (key,) = json.loads((self.d / "key.json").read_text())
            grades = self.d / "grades"
            grades.write_text(json.dumps({key: ["power"]}))
            row = dict(**j, answer_sha256=hp.hr.digest(text.encode()))
            with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                hp.hr.export(self.d, [row], grades)

    def test_schedule(self):
        pairs = hp.jobs()
        self.assertEqual(len(pairs), 32)
        for a, b, h in zip(pairs[::2], pairs[1::2], hp.jobs(True), strict=True):
            self.assertEqual({a["mode"], b["mode"]}, {"static", "probe"})
            for low in (a, b):
                self.assertEqual(hp.workspace(self.d, low), hp.workspace(self.d, h))
                self.assertEqual((low["task"], low["fixed"]), (h["task"], h["fixed"]))
                self.assertEqual(
                    hp.prompt(low) == hp.prompt(h), low["mode"] == "static"
                )
                self.assertEqual("$TMPDIR" in hp.prompt(low), low["mode"] == "probe")
                self.assertEqual(hp.hr.setting(low), ("native", "low"))
            self.assertEqual(hp.hr.setting(h), ("native", "high"))

    def test_capture_counts(self):
        j = hp.jobs()[0]
        out = hp.hr.path(self.d, j)
        out.mkdir(parents=True)
        (out / "answer").write_text("CLEAN\n")
        events = [
            json.dumps(
                dict(
                    type="tool_execution_" + name,
                    toolCallId="id",
                    toolName="bash",
                    isError=False,
                    result={},
                )
            )
            for name in ("start", "end")
        ]
        with patch.object(hp.hr, "audit_launch", return_value=({"tools": 1}, "k")):
            (out / "events").write_text("\n".join(events))
            self.assertEqual(hp.audit(self.d, j, {})[0]["decision"], "UNKNOWN")
            for bad in (
                events[:1],
                events * 100,
                events[::-1],
                events[:1] + [events[1].replace('"id"', '"other"')],
            ):
                (out / "events").write_text("\n".join(bad))
                with self.assertRaises(ValueError):
                    hp.audit(self.d, j, {})

    def test_cost_and_alarms(self):
        def row(code, flag="ROUTINE"):
            return dict.fromkeys(routes.FIELDS, "1") | dict(codes=code, decision=flag)

        cases = {
            ("hold", 0): dict(static=row("drain", "ESCALATE"), high=row("")),
            ("hold", 1): dict(static=row(""), high=row("drain")),
            ("gutter", 0): dict(static=row("band", "UNKNOWN"), high=row("frame band")),
            ("gutter", 1): dict(static=row("frame"), high=row("")),
        }
        for policy, union, expected in [
            ("high", False, (4, 2, 1, 2)),
            ("flag/static", False, (6, 2, 1, 1)),
            ("flag/static", True, (6, 3, 1, 2)),
            ("firmware/static", False, (5, 1, 1, 1)),
            ("direct/static", False, (4, 1, 2, 1)),
        ]:
            scores, _ = routes.score(cases, policy, union)
            self.assertEqual(
                tuple(scores[k] for k in ("estimated_usd", "hits", "alarms", "clean")),
                expected,
            )
            self.assertEqual(scores["seconds"], Decimal(expected[0]))

    def test_missing_and_corrupt_rows(self):
        paths = []
        for high in (False, True):
            path = self.d / str(high)
            rows = [
                dict(
                    **j, codes="", decision="ROUTINE", **dict.fromkeys(routes.FIELDS, 1)
                )
                for j in hp.jobs(high)
            ]
            with path.open("w") as out:
                w = csv.DictWriter(out, fieldnames=rows[0])
                w.writeheader()
                w.writerows(rows)
            paths.append(path)
        self.assertEqual(len(routes.load(*paths)), 16)
        raw = path.read_text()
        for bad in (
            raw.splitlines()[0],
            raw.replace("ROUTINE", "???", 1),
            raw.replace("ROUTINE,1", "ROUTINE,NaN", 1),
        ):
            path.write_text(bad)
            with self.assertRaises(ValueError):
                routes.load(*paths)

    def test_frozen_boundaries(self):
        self.assertEqual(
            claims.findings("controls", 15, "- file\n- trigger"), ["- file\n- trigger"]
        )
        self.assertEqual(
            claims.findings(
                "studies", 4, "intro\n### 1. a\ndetail\n### Nonrepresentative"
            ),
            ["### 1. a\ndetail", "### Nonrepresentative"],
        )
        self.assertEqual(
            claims.findings("studies", 9, "1. a\n2. ok\n3. b"), ["1. a", "3. b"]
        )
