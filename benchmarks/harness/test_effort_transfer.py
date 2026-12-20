"""Public numerical replay and known-bad inputs. No launcher dependencies."""

from pathlib import Path
import tempfile
import csv
import json
import unittest

import effort_transfer as effort
from boundary_report import read, digest


class EffortTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blocks, cls.previous = effort.panels(effort.DATA)

    def test_population(self):
        self.assertEqual(list(map(len, self.blocks)), [204] * 3)
        self.assertEqual(len(self.previous), 104)
        result = effort.summary(self.blocks, self.previous, draws=25)
        self.assertEqual(result["rounds"][0]["high"]["passed"], 91)
        self.assertEqual(result["rounds"][0]["low"]["passed"], 86)
        self.assertEqual(result["clustered"]["paired"]["n"], 102)
        self.assertEqual(result["combined_first"]["paired"]["n"], 154)
        for e in effort.EFFORTS:
            self.assertEqual(result["clustered"][e]["n"], 306)
            self.assertEqual(
                result["clustered"][e]["passed"],
                sum(x[e]["passed"] for x in result["rounds"]),
            )

    def test_duplicate_round_does_not_narrow_interval(self):
        a, b = (
            effort.compare([self.blocks[0]], draws=200),
            effort.compare([self.blocks[0]] * 3, draws=200),
        )
        for key in ("usd_per_pass", "seconds_per_pass", "tools"):
            for x, y in zip(
                a["paired"]["ratios"][key]["ci"],
                b["paired"]["ratios"][key]["ci"],
                strict=True,
            ):
                self.assertAlmostEqual(x, y)
        self.assertEqual(a["paired"]["delta_pp_ci"], b["paired"]["delta_pp_ci"])
        self.assertEqual(b["issues"]["low_varies"], 0)

    def test_missing_pair_or_different_issue(self):
        with self.assertRaises(ValueError):
            effort.compare([self.blocks[0], self.blocks[1][:-1]], draws=25)
        before = self.blocks[1][0]["task"]
        other = [
            r | dict(task="different" if r["task"] == before else r["task"])
            for r in self.blocks[1]
        ]
        with self.assertRaises(ValueError):
            effort.compare([self.blocks[0], other], draws=25)

    def test_control_outcome_forgery(self):
        path = effort.DATA / "effort-controls.csv"
        with path.open() as fp:
            rows = list(csv.DictReader(fp))
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / path.name
            for false_count in (int(rows[0]["p2p"]) + 1, 10**9):
                with target.open("w", newline="") as fp:
                    w = csv.DictWriter(fp, fieldnames=rows[0])
                    w.writeheader()
                    w.writerows([rows[0] | dict(gold_preserved=false_count), *rows[1:]])
                meta = read(path.with_suffix(".json")) | dict(csv_sha256=digest(target))
                target.with_suffix(".json").write_text(json.dumps(meta))
                with self.assertRaises(ValueError):
                    effort.controls(target)

    def test_gate_charges_failed_retries(self):
        trial = dict(round=1, task="a", usd=0.1, seconds=10, passed=False)
        pair = [trial | dict(effort="low"), trial | dict(effort="high", seconds=30)]
        result = effort.perfect_gate([pair])
        self.assertEqual(result["seconds"], 40)
        self.assertIsNone(result["usd_per_pass"])
        pair[1]["passed"] = True
        self.assertEqual(effort.perfect_gate([pair])["usd_per_pass"], 0.2)
        pair[0]["passed"] = True
        self.assertEqual(effort.perfect_gate([pair])["retries"], 0)

    def test_regrade_has_calibrated_denominators(self):
        evidence = read(effort.DATA / "effort-artifacts.json")
        x = effort.artifact_sensitivity(self.blocks, evidence, draws=25)
        self.assertEqual(x["corrected"]["high"]["passed"], 273)
        self.assertEqual(x["corrected"]["low"]["passed"], 264)
        for field in ("f2p_total", "p2p_total", "collisions"):
            for amount in (1, 10**9):
                bad = read(effort.DATA / "effort-artifacts.json")
                bad["rows"][0][field] += amount
                with self.assertRaises(ValueError):
                    effort.artifact_sensitivity(self.blocks, bad, draws=10)

    def test_partial_metering(self):
        receipts = read(effort.DATA / "effort-interruptions.json")
        totals = effort.interruptions(self.blocks, receipts)
        self.assertGreater(totals["missing"], 0)
        self.assertEqual(totals["identical_patches"], 2)
        with self.assertRaises(ValueError):
            effort.interruptions(self.blocks, receipts[1:])
        with self.assertRaises(ValueError):
            effort.interruptions(
                self.blocks, [receipts[0] | dict(patch_passed=False), *receipts[1:]]
            )
        self.assertGreater(
            totals["known_usd"], sum(r["usd"] for block in self.blocks for r in block)
        )
        for bad in [
            {"metered_usd": 0},
            {"prompt_sha256": "x"},
            {"metered": 10**8},
            {"run_id": self.blocks[0][0]["run_id"]},
        ]:
            with self.assertRaises(ValueError):
                effort.interruptions(self.blocks, [receipts[0] | bad, *receipts[1:]])
