"""Public replay and corruption checks, without launching a worker."""

import csv
import json
from pathlib import Path
import tempfile
import unittest

import location_report as report
from boundary_report import digest, read


class LocationReport(unittest.TestCase):
    def test_interrupted_receipts(self):
        rows, _ = report.load(report.DATA)
        receipts = read(report.DATA.with_name("location-interruptions.json"))
        result = report.retry_accounting(rows, receipts)
        self.assertAlmostEqual(result["known_usd"], 4.763333694)
        self.assertEqual((result["metered"], result["missing"]), (39, 2))
        self.assertAlmostEqual(result["high"]["known_cost_ratio"], 1.1766465)
        self.assertAlmostEqual(result["low"]["time_ratio"], 1.3972861)
        for key, value in (
            ("metered", 0),
            ("metered_usd", 1),
            ("metered_cached", 10**12),
            ("prompt_sha256", "x"),
            ("patch_passed", False),
            ("run_id", rows[0]["run_id"]),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                report.retry_accounting(rows, [receipts[0] | {key: value}, receipts[1]])
        with self.assertRaises(ValueError):
            report.retry_accounting(rows, receipts[:1])

    def test_complete_table(self):
        rows, counts = report.load(report.DATA)
        self.assertEqual(len(rows), 312)
        self.assertEqual(counts["tasks"], 52)
        self.assertEqual(counts["any"], 35)
        self.assertEqual(sum(r["passed"] for r in rows), 253)
        self.assertTrue(all(r["client"] <= r["seconds"] <= r["cold"] for r in rows))
        x = report.summary(rows, counts, draws=25)
        self.assertEqual(x["high"]["stock"]["passed"], 44)
        self.assertEqual(x["high"]["contrasts"]["stock_paths"]["losses"], 3)
        self.assertAlmostEqual(x["spend"], 4.741100694)
        self.assertEqual(x["low"]["lines"]["target_in_three"], 46)

    def test_inconsistent_rows_with_recomputed_hash(self):
        with report.DATA.open() as fp:
            rows = list(csv.DictReader(fp))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "location.csv"
            meta = read(report.DATA.with_suffix(".json"))

            def altered(**fields):
                with path.open("w", newline="") as fp:
                    writer = csv.DictWriter(fp, fieldnames=rows[0])
                    writer.writeheader()
                    writer.writerows([rows[0] | fields, *rows[1:]])
                path.with_suffix(".json").write_text(
                    json.dumps(meta | dict(csv=digest(path)))
                )
                with self.assertRaises(ValueError):
                    report.load(path)

            for key, value in (
                ("run_id", rows[1]["run_id"]),
                ("first_target", int(rows[0]["tools"]) + 1),
                ("first_suggestion", 10**9),
                ("prompt", "0" * 64),
                ("prefix", "0" * 64),
                ("started", "nan"),
                ("metered", 0),
                ("estimated_usd", 0),
            ):
                with self.subTest(key=key):
                    altered(**{key: value})
            rows.pop()
            altered()

    def test_wrong_manifest(self):
        for key in ("wire", "grader", "turns", "trace", "base_grader"):
            meta = read(report.DATA.with_suffix(".json"))
            meta[key] = "0" * 64
            with self.assertRaises(ValueError):
                report.validated_plan(meta)
        meta = read(report.DATA.with_suffix(".json"))
        loc = next(iter(meta["plan"]["locations"].values()))
        loc["anchors"] = []
        with self.assertRaises(ValueError):
            report.validated_plan(meta)
