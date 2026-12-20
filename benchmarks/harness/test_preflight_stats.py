"""Focused tests for the offline preflight statistics module."""

import copy
import json
import math
import unittest

from preflight_stats import summarize


def make_row(
    task,
    repo,
    round_value,
    *,
    low=True,
    high_pass=False,
    chosen_pass=False,
    high_usd=1.0,
    chosen_usd=1.0,
    high_s=1.0,
    chosen_s=1.0,
    high_tools=1.0,
    chosen_tools=1.0,
):
    return {
        "task": task,
        "repo": repo,
        "round": round_value,
        "high_pass": high_pass,
        "chosen_pass": chosen_pass,
        "high_usd": high_usd,
        "chosen_usd": chosen_usd,
        "high_s": high_s,
        "chosen_s": chosen_s,
        "high_tools": high_tools,
        "chosen_tools": chosen_tools,
        "low": low,
    }


class PreflightStatsTest(unittest.TestCase):
    def test_known_values_schema_and_json(self):
        rows = [
            make_row(
                "A",
                "R1",
                1,
                high_pass=True,
                chosen_pass=True,
                high_usd=2,
                chosen_usd=1,
                high_s=4,
                chosen_s=2,
                high_tools=4,
                chosen_tools=2,
            ),
            make_row(
                "A",
                "R1",
                2,
                high_pass=True,
                chosen_pass=False,
                high_usd=2,
                chosen_usd=1,
                high_s=4,
                chosen_s=3,
                high_tools=4,
                chosen_tools=3,
            ),
            make_row(
                "B",
                "R2",
                1,
                high_pass=False,
                chosen_pass=True,
                high_usd=1,
                chosen_usd=2,
                high_s=1,
                chosen_s=5,
                high_tools=1,
                chosen_tools=6,
            ),
        ]
        out = summarize(rows, draws=200, seed=7)

        self.assertEqual(out["schema"], "freehand.preflight_stats.v1")
        self.assertEqual(
            out["inputs"],
            {"rows": 3, "tasks": 2, "repos": 2, "draws": 200, "seed": 7},
        )

        assigned = out["policies"]["assigned"]
        high = out["policies"]["always_high"]
        self.assertEqual(assigned["total_pass"], 2)
        self.assertAlmostEqual(assigned["pass_pct"], 200.0 / 3.0)
        self.assertEqual(assigned["total_usd"], 4.0)
        self.assertEqual(assigned["total_seconds"], 10.0)
        self.assertEqual(assigned["total_tools"], 11.0)
        self.assertEqual(assigned["verified_successes"], 2)
        self.assertEqual(assigned["usd_per_verified"], 2.0)
        self.assertEqual(assigned["seconds_per_verified"], 5.0)
        self.assertEqual(assigned["usd_per_verified_denominator"], 2)
        self.assertEqual(assigned["seconds_per_verified_denominator"], 2)
        self.assertEqual(assigned["median_task_seconds"], 5.0)

        self.assertEqual(high["total_pass"], 2)
        self.assertAlmostEqual(high["pass_pct"], 200.0 / 3.0)
        self.assertEqual(high["total_usd"], 5.0)
        self.assertEqual(high["total_seconds"], 9.0)
        self.assertEqual(high["total_tools"], 9.0)
        self.assertEqual(high["verified_successes"], 2)
        self.assertEqual(high["usd_per_verified"], 2.5)
        self.assertEqual(high["seconds_per_verified"], 4.5)
        self.assertEqual(high["median_task_seconds"], 4.5)

        comparison = out["comparison"]
        self.assertEqual(comparison["pass_diff_pp"], 0.0)
        self.assertEqual(comparison["usd_per_verified_change_pct"], -20.0)
        self.assertAlmostEqual(
            comparison["seconds_per_verified_change_pct"],
            (5.0 - 4.5) / 4.5 * 100.0,
        )
        self.assertEqual(comparison["alternative_only_wins"], 1)
        self.assertEqual(comparison["high_only_wins"], 1)
        self.assertEqual(comparison["both_pass"], 1)
        self.assertEqual(comparison["both_fail"], 0)
        self.assertEqual(
            comparison["usd_per_verified_change_denominator"],
            {
                "defined": True,
                "reason": "defined",
                "assigned_verified_successes": 2,
                "always_high_verified_successes": 2,
            },
        )
        self.assertTrue(
            comparison["seconds_per_verified_change_denominator"]["defined"]
        )

        task_interval = out["intervals"]["task_cluster"]
        repo_interval = out["intervals"]["repo_cluster_sensitivity"]
        self.assertEqual(task_interval["clusters"], 2)
        self.assertEqual(repo_interval["clusters"], 2)
        self.assertEqual(task_interval["seed"], 7)
        self.assertEqual(repo_interval["seed"], 8)
        for block in (task_interval, repo_interval):
            pass_metric = block["metrics"]["pass_diff_pp"]
            low, high_bound = pass_metric["interval_95"]
            self.assertTrue(math.isfinite(low))
            self.assertTrue(math.isfinite(high_bound))
            self.assertLessEqual(low, high_bound)
            self.assertEqual(pass_metric["defined_draws"], 200)
            self.assertEqual(pass_metric["undefined_draws"], 0)

            for name in (
                "usd_per_verified_change_pct",
                "seconds_per_verified_change_pct",
            ):
                metric = block["metrics"][name]
                self.assertEqual(
                    metric["defined_draws"] + metric["undefined_draws"], 200
                )
                self.assertGreater(metric["defined_draws"], 0)
                low, high_bound = metric["interval_95"]
                self.assertTrue(math.isfinite(low))
                self.assertTrue(math.isfinite(high_bound))
                self.assertLessEqual(low, high_bound)

        json.dumps(out, allow_nan=False)
        self.assertEqual(out, summarize(rows, draws=200, seed=7))

    def test_zero_assigned_success_keeps_denominator_undefined(self):
        rows = [
            make_row(
                "A",
                "R",
                1,
                high_pass=True,
                chosen_pass=False,
                high_usd=2,
                chosen_usd=1,
                high_s=3,
                chosen_s=1,
                high_tools=2,
                chosen_tools=1,
            )
        ]
        out = summarize(rows, draws=50, seed=1)

        assigned = out["policies"]["assigned"]
        self.assertEqual(assigned["total_pass"], 0)
        self.assertIsNone(assigned["usd_per_verified"])
        self.assertIsNone(assigned["seconds_per_verified"])
        self.assertEqual(assigned["usd_per_verified_denominator"], 0)
        self.assertEqual(assigned["seconds_per_verified_denominator"], 0)

        high = out["policies"]["always_high"]
        self.assertEqual(high["total_pass"], 1)
        self.assertEqual(high["usd_per_verified"], 2.0)
        self.assertEqual(high["seconds_per_verified"], 3.0)

        comparison = out["comparison"]
        self.assertEqual(comparison["pass_diff_pp"], -100.0)
        self.assertIsNone(comparison["usd_per_verified_change_pct"])
        self.assertIsNone(comparison["seconds_per_verified_change_pct"])
        self.assertEqual(
            comparison["usd_per_verified_change_denominator"]["reason"],
            "zero_assigned_verified_successes",
        )
        self.assertFalse(
            comparison["usd_per_verified_change_denominator"]["defined"]
        )
        self.assertEqual(
            comparison["seconds_per_verified_change_denominator"]["reason"],
            "zero_assigned_verified_successes",
        )

        task_metrics = out["intervals"]["task_cluster"]["metrics"]
        self.assertEqual(task_metrics["pass_diff_pp"]["interval_95"], [-100.0, -100.0])
        self.assertEqual(
            task_metrics["usd_per_verified_change_pct"]["interval_95"],
            [None, None],
        )
        self.assertEqual(task_metrics["usd_per_verified_change_pct"]["defined_draws"], 0)
        self.assertEqual(task_metrics["usd_per_verified_change_pct"]["undefined_draws"], 50)
        self.assertEqual(
            task_metrics["seconds_per_verified_change_pct"]["interval_95"],
            [None, None],
        )

    def test_zero_successes_both_and_zero_high_cost_denominators(self):
        both_fail = make_row("A", "R", 1, high_pass=False, chosen_pass=False)
        out = summarize([both_fail], draws=10, seed=3)
        comparison = out["comparison"]
        self.assertIsNone(comparison["usd_per_verified_change_pct"])
        self.assertEqual(
            comparison["usd_per_verified_change_denominator"]["reason"],
            "zero_verified_successes_both",
        )
        self.assertIsNone(out["policies"]["assigned"]["usd_per_verified"])
        self.assertIsNone(out["policies"]["always_high"]["usd_per_verified"])

        zero_high_cost = make_row(
            "A",
            "R",
            1,
            high_pass=True,
            chosen_pass=True,
            high_usd=0,
            chosen_usd=1,
            high_s=0,
            chosen_s=2,
        )
        out = summarize([zero_high_cost], draws=10, seed=3)
        comparison = out["comparison"]
        self.assertIsNone(comparison["usd_per_verified_change_pct"])
        self.assertEqual(
            comparison["usd_per_verified_change_denominator"]["reason"],
            "zero_always_high_usd_per_verified",
        )
        self.assertIsNone(comparison["seconds_per_verified_change_pct"])
        self.assertEqual(
            comparison["seconds_per_verified_change_denominator"]["reason"],
            "zero_always_high_seconds_per_verified",
        )
        self.assertEqual(out["policies"]["assigned"]["usd_per_verified"], 1.0)
        self.assertEqual(out["policies"]["always_high"]["usd_per_verified"], 0.0)
        metrics = out["intervals"]["task_cluster"]["metrics"]
        self.assertEqual(metrics["usd_per_verified_change_pct"]["defined_draws"], 0)
        self.assertEqual(metrics["usd_per_verified_change_pct"]["undefined_draws"], 10)

    def test_task_cluster_keeps_all_rounds_together(self):
        rows = [
            make_row("A", "R", 1, high_pass=True, chosen_pass=False),
            make_row("A", "R", 2, high_pass=False, chosen_pass=True),
            make_row("A", "R", 3, high_pass=True, chosen_pass=False),
        ]
        out = summarize(rows, draws=100, seed=11)
        expected_pass_diff = (1 - 2) / 3 * 100.0
        for block in (
            out["intervals"]["task_cluster"],
            out["intervals"]["repo_cluster_sensitivity"],
        ):
            self.assertEqual(block["clusters"], 1)
            metric = block["metrics"]["pass_diff_pp"]
            self.assertAlmostEqual(metric["interval_95"][0], expected_pass_diff)
            self.assertAlmostEqual(metric["interval_95"][1], expected_pass_diff)
            self.assertEqual(metric["defined_draws"], 100)

    def test_repo_cluster_sensitivity_uses_repo_clusters(self):
        rows = [
            make_row(
                "A",
                "R",
                1,
                high_pass=True,
                chosen_pass=True,
                high_usd=1,
                chosen_usd=1,
                high_s=1,
                chosen_s=1,
            ),
            make_row(
                "B",
                "R",
                1,
                high_pass=False,
                chosen_pass=True,
                high_usd=2,
                chosen_usd=1,
                high_s=2,
                chosen_s=1,
            ),
        ]
        out = summarize(rows, draws=100, seed=5)
        task_block = out["intervals"]["task_cluster"]
        repo_block = out["intervals"]["repo_cluster_sensitivity"]
        self.assertEqual(task_block["clusters"], 2)
        self.assertEqual(repo_block["clusters"], 1)

        point_pass_diff = (2 - 1) / 2 * 100.0
        point_usd_change = (1.0 - 3.0) / 3.0 * 100.0
        self.assertEqual(
            repo_block["metrics"]["pass_diff_pp"]["interval_95"],
            [point_pass_diff, point_pass_diff],
        )
        self.assertAlmostEqual(
            repo_block["metrics"]["usd_per_verified_change_pct"]["interval_95"][0],
            point_usd_change,
        )
        self.assertAlmostEqual(
            repo_block["metrics"]["usd_per_verified_change_pct"]["interval_95"][1],
            point_usd_change,
        )
        self.assertEqual(task_block["metrics"]["pass_diff_pp"]["defined_draws"], 100)
        task_usd = task_block["metrics"]["usd_per_verified_change_pct"]
        self.assertEqual(task_usd["defined_draws"] + task_usd["undefined_draws"], 100)
        self.assertGreater(task_usd["defined_draws"], 0)

    def test_forced_high_assignments_must_match_high(self):
        good = make_row(
            "A",
            "R",
            1,
            low=False,
            high_pass=True,
            chosen_pass=True,
            high_usd=2,
            chosen_usd=2,
            high_s=3,
            chosen_s=3,
            high_tools=4,
            chosen_tools=4,
        )
        out = summarize([good], draws=5, seed=1)
        self.assertEqual(out["policies"]["assigned"]["total_pass"], 1)
        self.assertEqual(out["comparison"]["alternative_only_wins"], 0)
        self.assertEqual(out["comparison"]["high_only_wins"], 0)

        mismatches = (
            ("chosen_pass", False),
            ("chosen_usd", 2.5),
            ("chosen_s", 2.9),
            ("chosen_tools", 5),
        )
        for field, value in mismatches:
            with self.subTest(field=field):
                bad = copy.deepcopy(good)
                bad[field] = value
                with self.assertRaises(ValueError):
                    summarize([bad], draws=5, seed=1)

    def test_missing_empty_and_invalid_container_rows(self):
        good = make_row("A", "R", 1)
        for rows in ([], None, "not rows", [None], [["A"]], [copy.deepcopy(good) | {"task": None}]):
            with self.subTest(rows=rows):
                with self.assertRaises(ValueError):
                    summarize(rows, draws=5, seed=1)

        for field in list(good):
            with self.subTest(missing=field):
                bad = copy.deepcopy(good)
                bad.pop(field)
                with self.assertRaises(ValueError):
                    summarize([bad], draws=5, seed=1)

    def test_invalid_types_and_non_finite_metrics(self):
        base = make_row("A", "R", 1)
        for field in ("task", "repo"):
            for value in ("", "   ", 1, None):
                bad = copy.deepcopy(base)
                bad[field] = value
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValueError):
                        summarize([bad], draws=5, seed=1)

        for value in (True, 1.5, "", [], None):
            bad = copy.deepcopy(base)
            bad["round"] = value
            with self.subTest(round=value):
                with self.assertRaises(ValueError):
                    summarize([bad], draws=5, seed=1)

        for field in ("high_pass", "chosen_pass", "low"):
            for value in (0, 1, "true", None):
                bad = copy.deepcopy(base)
                bad[field] = value
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValueError):
                        summarize([bad], draws=5, seed=1)

        metrics = (
            "high_usd",
            "chosen_usd",
            "high_s",
            "chosen_s",
            "high_tools",
            "chosen_tools",
        )
        bad_values = (float("nan"), float("inf"), float("-inf"), -1, True, "1", None)
        for field in metrics:
            for value in bad_values:
                bad = copy.deepcopy(base)
                bad[field] = value
                if field.startswith("chosen_") and bad["low"] is False:
                    bad["low"] = True
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValueError):
                        summarize([bad], draws=5, seed=1)

        huge = copy.deepcopy(base)
        huge["high_usd"] = 10 ** 1000
        with self.assertRaises(ValueError):
            summarize([huge], draws=5, seed=1)

    def test_duplicate_and_conflicting_rows_rejected(self):
        row1 = make_row("A", "R", 1)
        row2 = make_row("A", "R", 2)
        row3 = make_row("A", "R", 1, chosen_pass=True)
        for rows in ([row1, copy.deepcopy(row1)], [row1, row3]):
            with self.subTest(rows=rows):
                with self.assertRaises(ValueError):
                    summarize(rows, draws=5, seed=1)

        conflicting_low = make_row(
            "A",
            "R",
            2,
            low=False,
            high_pass=False,
            chosen_pass=False,
        )
        with self.assertRaises(ValueError):
            summarize([row1, conflicting_low], draws=5, seed=1)

        conflicting_repo = make_row("A", "OTHER", 2)
        with self.assertRaises(ValueError):
            summarize([row1, conflicting_repo], draws=5, seed=1)

        same_round_other_task = make_row("B", "R", 1)
        out = summarize([row1, row2, same_round_other_task], draws=5, seed=1)
        self.assertEqual(out["inputs"]["tasks"], 2)
        self.assertEqual(out["inputs"]["rows"], 3)

    def test_string_rounds_valid_and_invalid_parameters(self):
        rows = [
            make_row("A", "R", "round-1"),
            make_row("A", "R", "round-2"),
        ]
        out = summarize(rows, draws=5, seed=1)
        self.assertEqual(out["inputs"]["rows"], 2)

        good = [make_row("A", "R", 1)]
        for draws in (0, -1, True, 1.5, "100"):
            with self.subTest(draws=draws):
                with self.assertRaises(ValueError):
                    summarize(good, draws=draws, seed=1)
        for seed in (True, 1.5, "1", None):
            with self.subTest(seed=seed):
                with self.assertRaises(ValueError):
                    summarize(good, draws=5, seed=seed)

    def test_400_tasks_small_draws(self):
        rows = []
        for task_index in range(400):
            repo = f"repo-{task_index % 20}"
            for round_index in range(2):
                rows.append(
                    make_row(
                        f"task-{task_index:03d}",
                        repo,
                        round_index + 1,
                        high_pass=(round_index == 0),
                        chosen_pass=(task_index % 3 != 0),
                        high_usd=1.0 + round_index,
                        chosen_usd=0.5 + round_index,
                        high_s=2.0 + round_index,
                        chosen_s=1.0 + round_index,
                        high_tools=3.0 + round_index,
                        chosen_tools=2.0 + round_index,
                    )
                )

        out = summarize(rows, draws=100, seed=201230)
        self.assertEqual(out["inputs"]["tasks"], 400)
        self.assertEqual(out["inputs"]["rows"], 800)
        self.assertEqual(out["inputs"]["repos"], 20)
        self.assertEqual(out["policies"]["assigned"]["total_pass"], 532)
        self.assertEqual(out["policies"]["always_high"]["total_pass"], 400)
        self.assertEqual(out["intervals"]["task_cluster"]["clusters"], 400)
        self.assertEqual(out["intervals"]["repo_cluster_sensitivity"]["clusters"], 20)
        self.assertEqual(
            out["intervals"]["task_cluster"]["metrics"]["pass_diff_pp"]["defined_draws"],
            100,
        )
        json.dumps(out, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
