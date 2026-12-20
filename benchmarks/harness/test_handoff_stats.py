"""Focused offline tests for handoff_stats."""

import csv
import io
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from handoff_stats import ARMS, CLIENTS, summarize


def make_row(
    task,
    arm,
    group="g1",
    client="codex",
    grade="pass",
    parent_usd="0.10",
    child_usd="0.10",
    parent_tokens="100",
    child_tokens="50",
    seconds="10",
    parent_calls="2",
):
    return {
        "task": task,
        "group": group,
        "client": client,
        "arm": arm,
        "grade": grade,
        "parent_usd": parent_usd,
        "child_usd": child_usd,
        "parent_tokens": parent_tokens,
        "child_tokens": child_tokens,
        "seconds": seconds,
        "parent_calls": parent_calls,
    }


def known_rows():
    specs = {
        ("t1", "solo"): dict(
            grade="pass",
            parent_usd="0.10",
            child_usd="0.10",
            parent_tokens="100",
            child_tokens="50",
            seconds="10",
            parent_calls="2",
        ),
        ("t1", "manual"): dict(
            grade="pass",
            parent_usd="0.30",
            child_usd="0.10",
            parent_tokens="150",
            child_tokens="50",
            seconds="15",
            parent_calls="3",
        ),
        ("t1", "auto"): dict(
            grade="fail",
            parent_usd="0.20",
            child_usd="0.10",
            parent_tokens="120",
            child_tokens="50",
            seconds="12",
            parent_calls="2",
        ),
        ("t2", "solo"): dict(
            grade="fail",
            parent_usd="0.20",
            child_usd="0.20",
            parent_tokens="200",
            child_tokens="100",
            seconds="20",
            parent_calls="4",
        ),
        ("t2", "manual"): dict(
            grade="pass",
            parent_usd="0.10",
            child_usd="0.20",
            parent_tokens="140",
            child_tokens="100",
            seconds="14",
            parent_calls="3",
        ),
        ("t2", "auto"): dict(
            grade="pass",
            parent_usd="0.50",
            child_usd="0.10",
            parent_tokens="180",
            child_tokens="100",
            seconds="25",
            parent_calls="5",
        ),
    }
    rows = []
    for (task, arm), extra in specs.items():
        meta = dict(task=task, arm=arm, group="g1", client="codex")
        if task == "t2":
            meta.update(group="g2", client="claude")
        rows.append(make_row(**meta, **extra))
    return rows


class HandoffStatsTests(unittest.TestCase):
    def test_known_costs_tokens_seconds_calls_and_quality(self):
        result = summarize(known_rows(), draws=500, seed=11)
        data = json.loads(json.dumps(result))
        self.assertEqual(data["tasks"], 2)
        self.assertEqual(data["common_metered_tasks"], 2)
        self.assertEqual(data["excluded"]["tasks"], 0)
        self.assertEqual(data["unverified"]["total"], 0)

        solo = data["by_arm"]["solo"]
        self.assertEqual(solo["passed"], 1)
        self.assertEqual(solo["failed"], 1)
        self.assertEqual(solo["cost_usd"], 0.6)
        self.assertEqual(solo["cost_per_pass_usd"], 0.6)
        self.assertEqual(solo["parent_tokens"], 300)
        self.assertEqual(solo["child_tokens"], 150)
        self.assertEqual(solo["total_tokens"], 450)
        self.assertEqual(solo["parent_calls"], 6)
        self.assertEqual(solo["wall_seconds"], 30.0)

        manual = data["by_arm"]["manual"]
        self.assertEqual(manual["passed"], 2)
        self.assertEqual(manual["cost_usd"], 0.7)
        self.assertEqual(manual["cost_per_pass_usd"], 0.35)
        self.assertEqual(manual["parent_calls"], 6)
        self.assertEqual(manual["wall_seconds"], 29.0)
        self.assertEqual(manual["seconds_per_pass"], 14.5)

        auto = data["by_arm"]["auto"]
        self.assertEqual(auto["passed"], 1)
        self.assertEqual(auto["cost_usd"], 0.9)
        self.assertEqual(auto["cost_per_pass_usd"], 0.9)
        self.assertEqual(auto["parent_calls"], 7)
        self.assertEqual(auto["wall_seconds"], 37.0)
        self.assertEqual(auto["parent_tokens"], 300)
        self.assertEqual(auto["total_tokens"], 450)

        self.assertEqual(data["by_client"]["codex"]["tasks"], 1)
        self.assertEqual(data["by_client"]["codex"]["rows"], 3)
        self.assertEqual(data["by_client"]["codex"]["passed"], 2)
        self.assertEqual(data["by_client"]["codex"]["cost_usd"], 0.9)
        self.assertEqual(data["by_client"]["claude"]["tasks"], 1)
        self.assertEqual(data["by_client"]["claude"]["cost_usd"], 1.3)
        self.assertEqual(data["by_client"]["pi"]["tasks"], 0)
        self.assertEqual(data["by_client"]["pi"]["cost_usd"], 0.0)

        ms = data["comparisons"]["manual_vs_solo"]
        self.assertEqual(ms["cost_a_usd"], 0.7)
        self.assertEqual(ms["cost_b_usd"], 0.6)
        self.assertAlmostEqual(ms["cost_difference_pct"], 16.666667, places=6)
        self.assertEqual((ms["wins"], ms["losses"], ms["ties"]), (1, 0, 1))
        self.assertEqual(ms["quality_tasks"], 2)
        self.assertEqual(ms["bootstrap"]["draws"], 500)
        self.assertEqual(ms["bootstrap"]["seed"], 11)
        self.assertEqual(ms["bootstrap"]["undefined_draws"], 0)
        self.assertLessEqual(ms["ci95_pct"][0], ms["ci95_pct"][1])

        asolo = data["comparisons"]["auto_vs_solo"]
        self.assertAlmostEqual(asolo["cost_difference_pct"], 50.0, places=6)
        self.assertEqual((asolo["wins"], asolo["losses"], asolo["ties"]), (1, 1, 0))

        am = data["comparisons"]["auto_vs_manual"]
        self.assertAlmostEqual(am["cost_difference_pct"], 28.571429, places=6)
        self.assertEqual((am["wins"], am["losses"], am["ties"]), (0, 1, 1))

    def test_dictreader_mixed_missing_meters_and_unverified(self):
        header = (
            "task,group,client,arm,grade,parent_usd,child_usd,"
            "parent_tokens,child_tokens,seconds,parent_calls\n"
        )
        body = "\n".join(
            [
                # t1 fully metered; solo is unverified and must not pass.
                "t1,g1,codex,solo,unverified,0.10,0.10,100,50,10,2",
                "t1,g1,codex,manual,fail,0.20,0.10,110,50,11,2",
                "t1,g1,codex,auto,pass,0.30,0.10,120,50,12,3",
                # t2 auto missing parent_usd; excluded from common subset.
                "t2,g2,claude,solo,pass,0.50,0.00,10,0,1,1",
                "t2,g2,claude,manual,pass,0.60,0.00,10,0,1,1",
                "t2,g2,claude,auto,unverified,,0.00,10,0,1,1",
                # t3 manual missing parent_tokens; also excluded.
                "t3,g3,pi,solo,pass,0.10,0.10,10,5,2,1",
                "t3,g3,pi,manual,pass,0.10,0.10,,5,2,1",
                "t3,g3,pi,auto,pass,0.10,0.10,10,5,2,1",
            ]
        )
        rows = csv.DictReader(io.StringIO(header + body + "\n"))
        result = summarize(rows, draws=200, seed=3)
        data = json.loads(json.dumps(result))

        self.assertEqual(data["tasks"], 3)
        self.assertEqual(data["common_metered_tasks"], 1)
        self.assertEqual(data["excluded"]["tasks"], 2)
        self.assertEqual(data["excluded"]["rows"], 6)
        self.assertEqual(data["excluded"]["incomplete_rows"], 2)
        self.assertEqual(data["excluded"]["missing_by_field"]["parent_usd"], 1)
        self.assertEqual(data["excluded"]["missing_by_field"]["parent_tokens"], 1)
        self.assertEqual(data["excluded"]["missing_by_field"]["child_usd"], 0)

        self.assertEqual(data["unverified"]["total"], 2)
        self.assertEqual(data["unverified"]["by_arm"]["solo"], 1)
        self.assertEqual(data["unverified"]["by_arm"]["auto"], 1)
        self.assertEqual(data["unverified"]["by_arm"]["manual"], 0)
        self.assertEqual(data["unverified"]["by_client"]["codex"], 1)
        self.assertEqual(data["unverified"]["by_client"]["claude"], 1)
        self.assertEqual(data["unverified"]["by_client"]["pi"], 0)
        self.assertEqual(data["unverified"]["in_common_subset"], 1)

        solo = data["by_arm"]["solo"]
        self.assertEqual(solo["tasks"], 1)
        self.assertEqual(solo["passed"], 0)
        self.assertEqual(solo["unverified"], 1)
        self.assertEqual(solo["pass_rate"], 0.0)
        self.assertIsNone(solo["cost_per_pass_usd"])
        self.assertEqual(solo["cost_usd"], 0.2)

        manual = data["by_arm"]["manual"]
        self.assertEqual(manual["passed"], 0)
        self.assertEqual(manual["failed"], 1)
        self.assertIsNone(manual["cost_per_pass_usd"])
        self.assertEqual(manual["cost_usd"], 0.3)

        auto = data["by_arm"]["auto"]
        self.assertEqual(auto["passed"], 1)
        self.assertEqual(auto["unverified"], 0)
        self.assertEqual(auto["cost_usd"], 0.4)
        self.assertEqual(auto["cost_per_pass_usd"], 0.4)

        # Missing-meter tasks are not treated as free.
        self.assertEqual(data["by_client"]["claude"]["tasks"], 0)
        self.assertEqual(data["by_client"]["claude"]["cost_usd"], 0.0)
        self.assertEqual(data["by_client"]["pi"]["tasks"], 0)
        self.assertEqual(data["by_client"]["pi"]["cost_usd"], 0.0)

        ms = data["comparisons"]["manual_vs_solo"]
        self.assertEqual(ms["tasks"], 1)
        self.assertAlmostEqual(ms["cost_difference_pct"], 50.0, places=6)
        self.assertEqual(ms["quality_tasks"], 0)
        self.assertEqual(ms["quality_excluded_unverified"], 1)

        self.assertEqual(data["comparisons"]["auto_vs_manual"]["wins"], 1)
        self.assertEqual(data["comparisons"]["auto_vs_manual"]["losses"], 0)
        self.assertEqual(
            data["comparisons"]["auto_vs_manual"]["quality_excluded_unverified"], 0
        )

    def test_deterministic_bootstrap_and_zero_baseline(self):
        rows = []
        for task in ("a", "b", "c"):
            for arm in ARMS:
                rows.append(
                    make_row(
                        task,
                        arm,
                        grade="pass",
                        parent_usd="0.00",
                        child_usd="0.00",
                        seconds="1.5",
                    )
                )
        first = summarize(rows, draws=300, seed=99)
        second = summarize(rows, draws=300, seed=99)
        self.assertEqual(first, second)
        for name in ("manual_vs_solo", "auto_vs_solo", "auto_vs_manual"):
            comp = first["comparisons"][name]
            self.assertIsNone(comp["cost_difference_pct"])
            self.assertIsNone(comp["ci95_pct"])
            self.assertEqual(comp["bootstrap"]["undefined_draws"], 300)
            self.assertEqual((comp["wins"], comp["losses"], comp["ties"]), (0, 0, 3))
        self.assertEqual(first["by_arm"]["solo"]["pass_rate"], 1.0)
        self.assertEqual(first["by_arm"]["solo"]["wall_seconds"], 4.5)
        json.dumps(first)

    def test_list_of_dicts_accepts_numeric_values_and_omitted_meter(self):
        rows = []
        for arm in ARMS:
            r = make_row(
                "t",
                arm,
                parent_usd=0.25,
                child_usd=0.25,
                parent_tokens=10,
                child_tokens=5,
                seconds=2.5,
                parent_calls=1,
            )
            if arm == "auto":
                del r["parent_calls"]
            rows.append(r)
        result = summarize(rows, draws=10, seed=1)
        self.assertEqual(result["common_metered_tasks"], 0)
        self.assertEqual(result["excluded"]["missing_by_field"]["parent_calls"], 1)
        self.assertEqual(result["by_arm"]["solo"]["cost_usd"], 0.0)
        json.dumps(result)

    def test_rejects_malformed_duplicate_missing_arms_and_inconsistent_meta(self):
        base = known_rows()
        cases = {}
        cases["duplicate"] = base + [dict(base[0])]
        bad = [dict(r) for r in base]
        bad[0]["grade"] = "maybe"
        cases["grade"] = bad
        bad = [dict(r) for r in base]
        bad[0]["parent_usd"] = "abc"
        cases["usd"] = bad
        bad = [dict(r) for r in base]
        bad[0]["child_usd"] = "-0.1"
        cases["negative_usd"] = bad
        bad = [dict(r) for r in base]
        bad[0]["parent_tokens"] = "1.5"
        cases["tokens"] = bad
        bad = [dict(r) for r in base]
        bad[0]["seconds"] = "nan"
        cases["seconds"] = bad
        bad = [dict(r) for r in base]
        bad[0]["parent_calls"] = "1.0"
        cases["calls"] = bad
        bad = [dict(r) for r in base]
        bad[0]["client"] = "cursor"
        cases["client"] = bad
        bad = [dict(r) for r in base]
        bad[0]["arm"] = "pair"
        cases["arm"] = bad
        bad = [dict(r) for r in base[1:]]
        cases["missing_arm"] = bad
        bad = [dict(r) for r in base]
        bad[0]["group"] = "other"
        cases["group"] = bad
        bad = [dict(r) for r in base]
        bad[0]["client"] = "pi"
        cases["inconsistent_client"] = bad
        bad = [dict(r) for r in base]
        del bad[0]["task"]
        cases["missing_key"] = bad
        bad = [dict(r) for r in base]
        bad[0] = "not a dict"
        cases["not_dict"] = bad
        cases["empty"] = []
        for name, rows in cases.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    summarize(rows, draws=10)

    def test_missing_prices_do_not_hide_malformed_outputs(self):
        rows = known_rows()
        rows[2].update(grade="invalid", parent_usd="")
        data = summarize(rows, draws=10)
        self.assertEqual(data["all_outcomes"]["auto"], {"pass": 1, "invalid": 1})
        self.assertEqual(
            data["comparisons"]["auto_vs_solo"]["all_task_pass_comparison"],
            {"wins": 1, "losses": 1, "ties": 0},
        )

    def test_design_constants(self):
        self.assertEqual(ARMS, ("solo", "manual", "auto"))
        self.assertEqual(CLIENTS, ("codex", "claude", "pi"))


if __name__ == "__main__":
    unittest.main()
