"""Small synthetic cases. No launcher, private transcript or container required."""

from pathlib import Path
import math
import tempfile
import unittest
from unittest.mock import patch

import preflight_data as data
from preflight_fit import fit, predict
import preflight_grade as grade
import preflight_report as report


def issues():
    return [
        dict(
            task=str(j),
            repo=str(j // 4),
            gain=j % 3 - 1,
            difficulty=j % 2,
            **{k: (j if k == "lines" else 0) for k in data.FEATURE_NAMES},
        )
        for j in range(12)
    ]


def row(t, low=True):
    x = dict(task=t, repo="repo", round=1, gain_arm="low" if low else "high")
    for a in ("low", "high"):
        d = dict(
            run=t + a,
            passed=int(a == "high"),
            usd=0.00015,
            s=3,
            input=1000,
            output=0,
            cached=0,
            reasoning=0,
            tools=1,
            requests=2,
        )
        x.update({a + "_" + k: v for k, v in d.items()})
    return x


class Routing(unittest.TestCase):
    def test_entire_repository_out(self):
        rows = issues()
        original = predict(rows, rows[:1])
        changed = [
            (r | dict(gain=1, difficulty=0, chars=300)) if r["repo"] == "0" else r
            for r in rows
        ]
        self.assertEqual(predict(changed, rows[:1]), original)
        self.assertEqual(predict(rows[4:], rows[:1], False), original)
        self.assertEqual(predict(list(reversed(rows)), rows[:1]), original)

    def test_constant_columns_and_tie(self):
        rows = [x | dict(gain=1, difficulty=1, lines=1) for x in issues()]
        model = fit(rows, "gain")
        self.assertEqual(model.threshold, 1)
        self.assertEqual(model.weights, (0.0,) * 11)
        self.assertEqual(predict(rows, rows[:1])["0"]["gain_arm"], "low")
        with self.assertRaises(ValueError):
            fit(rows + [rows[0]], "gain")
        with self.assertRaises(ValueError):
            model.score(rows[0] | dict(paths=float("inf")))

    def test_ridge_one_feature(self):
        rows = issues()
        model = fit(rows, "gain")
        self.assertAlmostEqual(
            model.weights[2],
            sum(
                (j % 3 - 1) * (math.log1p(j) - model.center[2]) / model.scale[2]
                for j in range(12)
            )
            / 13.2,
        )
        self.assertEqual(model.threshold, sorted(model.score(x) for x in rows)[7])

    def test_decisions_and_price(self):
        rows = [row("a"), row("b", False)]
        pred = {"a": dict(gain_arm="low"), "b": dict(gain_arm="high")}
        report.check_pairs(rows, pred)
        for bad in [
            rows[:1],
            rows + rows[:1],
            [rows[0] | dict(gain_arm="high"), rows[1]],
            [rows[0] | dict(low_usd=1), rows[1]],
            [rows[0] | dict(low_run="bhigh"), rows[1]],
        ]:
            with self.assertRaises(ValueError):
                report.check_pairs(bad, pred)
        self.assertEqual(
            report.compare(rows, "gain", 50)["comparison"]["high_only_wins"], 1
        )

    def test_placebo_constant_assignment(self):
        groups = {t: [row(t, False)] for t in ("a", "b")}
        z = report.placebo(groups, 20)
        self.assertEqual(z["observed"][0], z["mean_pass"])
        self.assertEqual(z["pass_ge"], 1)

    def test_grade_requires_all_results(self):
        i = dict(fail_to_pass=["a"], pass_to_pass=["b"])
        r = dict(
            passed=True,
            returncode=0,
            empty_patch=False,
            apply_ok=True,
            infrastructure_error=False,
            f2p_passed=1,
            f2p_failed=0,
            p2p_passed=1,
            f2p_total=1,
            p2p_total=1,
            missing_f2p=[],
            missing_p2p=[],
            grade_seconds=1,
        )
        from preflight_recheck import classify

        fail = r | dict(returncode=1, passed=False)
        unavailable = fail | dict(returncode=124)
        self.assertEqual(classify(i, False, r, r), "same")
        self.assertEqual(classify(i, False, r, fail), "changed_verdict")
        self.assertEqual(
            classify(i, False, fail, fail | dict(p2p_passed=0)), "changed_details"
        )
        self.assertEqual(classify(i, False, unavailable, unavailable), "unavailable")
        self.assertEqual(classify(i, True, None, None), "invalid")
        with self.assertRaises(ValueError):
            classify(i, False, r, None)
        self.assertEqual(grade.verdict(i, False, r), "pass")
        self.assertEqual(grade.verdict(i, True, None), "invalid")
        self.assertEqual(
            grade.verdict(i, False, r | dict(returncode=124, passed=False)),
            "unavailable",
        )
        for bad in (
            dict(p2p_passed=0),
            dict(f2p_failed=1),
            dict(returncode=125),
            dict(empty_patch=True),
            dict(missing_p2p=["b"]),
            dict(grade_seconds=-1),
        ):
            with self.assertRaises(ValueError):
                grade.verdict(i, False, r | bad)
        with self.assertRaises(ValueError):
            grade.verdict(i, True, r)

    def test_only_cwd_normalized(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = root / "a"
            p.mkdir()
            (p / "prompt.md").write_text("compact")
            with patch.object(grade.launch.audit.focus_trace, "ARCHIVE", root):
                t = p / "task.md"
                a = "cwd: /private/tmp/adaptive-client-abc\n"
                t.write_text(a + "original")
                before = grade.frame_hash("a")
                t.write_text(a.replace("abc", "def") + "original")
                self.assertEqual(before, grade.frame_hash("a"))
                t.write_text(a + "tampered")
                self.assertNotEqual(before, grade.frame_hash("a"))
                for wrong in (
                    "original",
                    a + a + "original",
                    "cwd: /tmp/other\noriginal",
                ):
                    t.write_text(wrong)
                    with self.assertRaises(ValueError):
                        grade.frame_hash("a")


class Recovery(unittest.TestCase):
    def test_terminal_failure_only(self):
        import preflight_interruptions as incidents

        request = dict(kind="request", n=1, ts=1, frame="A")
        failure = dict(
            kind="response",
            n=1,
            ts=2,
            latency_s=1,
            ok=False,
            error_type="HTTPStatusError",
            status=400,
        )
        trace = [request, failure]
        x = incidents.partial(trace)
        self.assertEqual((x["known_usd"], x["metered"], x["missing"]), (0, 0, 1))
        usage = dict(
            input_tokens=4000,
            input_tokens_details=dict(cached_tokens=2000),
            output_tokens=1000,
            output_tokens_details=dict(reasoning_tokens=500),
        )
        complete = failure | dict(ok=True, status="completed", usage=usage)
        good = [request, complete, request | dict(n=2, ts=4), failure | dict(n=2, ts=5)]
        y = incidents.partial(good)
        self.assertEqual(
            (y["known_usd"], y["metered"], y["reasoning"]), (0.000906, 1, 500)
        )
        for bad in (
            [request],
            [request, complete],
            good[:-1],
            good + trace,
            good[:2] + trace,
            [request, failure | dict(status=502)],
            [request, failure | dict(ts=9)],
            [request, failure | dict(usage=usage)],
        ):
            with self.assertRaises(ValueError):
                incidents.partial(bad)

    def test_replacement_does_not_count_as_first_success(self):
        x = row("a", False) | dict(
            opening="abc", system="s", high_started=99, high_grade="PASS"
        )
        incident = dict(
            task="a",
            round=1,
            arm="high",
            run="original",
            started=1,
            s=5,
            known_usd=0,
            opening="abc",
            system="s",
            trace="trace",
            missing=1,
            requests=1,
            input=0,
            cached=0,
            output=0,
            reasoning=0,
            tools=0,
        )
        first, clean = report.first_pass([x, row("b")], [incident])
        self.assertEqual((first[0]["high_passed"], x["high_passed"]), (0, 1))
        self.assertNotIn("high_grade", first[0])
        self.assertEqual(first[0]["low_run"], x["low_run"])
        self.assertEqual(clean, [row("b")])
        self.assertEqual(
            report.total(first, "gain", {"a": 1, "b": 1})["unpriced_requests"], 1
        )
        self.assertFalse(report.compare(first, "gain", 30)["complete_evidence"])
        for bad in [
            dict(task="z"),
            dict(started=95),
            dict(system="no"),
            dict(run=x["low_run"]),
            dict(opening="no"),
        ]:
            with self.assertRaises(ValueError):
                report.first_pass([x], [incident | bad])

    def test_incomplete_costs_do_not_produce_a_ratio(self):
        rows = [
            row(t) | dict(low_missing=1, round=j) for j in (1, 2) for t in ("a", "b")
        ]
        result = report.compare(rows, "gain", 40)
        self.assertFalse(result["complete_evidence"])
        self.assertNotIn("usd_per_verified_change_pct", result["comparison"])
        self.assertNotIn(
            "usd_per_verified_change_pct",
            result["intervals"]["task_cluster"]["metrics"],
        )
        self.assertNotIn("clears_intervals", result)
        self.assertIn("known_usd", result["policies"]["assigned"])
        self.assertIsNone(
            report.placebo({"a": rows[:1], "b": rows[1:2]}, 20)["dominates"]
        )
        self.assertIn("usd_floor", report.total(rows, "gain", {"a": 1, "b": 1}))

    def test_interruption_inventory(self):
        import preflight_interruptions as incidents

        rows = data.read_csv(data.DATA / incidents.LEDGER)
        incidents.check(rows)
        for k, v in (
            ("metered", "0"),
            ("known_usd", "0"),
            ("s", "inf"),
            ("trace", "x"),
        ):
            with self.assertRaises(ValueError):
                incidents.check([rows[0] | {k: v}, *rows[1:]])
        with self.assertRaises(ValueError):
            incidents.check(rows[:-1])

    def test_repetition_balance(self):
        import preflight_rounds as rounds

        def arms(n):
            return {t: (a, b) for t, a, b in rounds.order(n)}

        self.assertEqual(len(arms(1)), 30)
        self.assertEqual(arms(1), arms(3))
        self.assertEqual(arms(1), {t: (b, a) for t, (a, b) in arms(2).items()})
        self.assertNotEqual(list(arms(1)), list(arms(3)))
        with self.assertRaises(ValueError):
            arms(4)

    def test_compaction_links(self):
        import preflight_compaction as cp
        from runtime import FREEHAND_COMPACTION_SYSTEM

        frame = dict(model="M", reasoning_effort="high", tools=["bash"])
        blobs = {
            "f": frame,
            "c": frame | dict(tools=[]),
            "system": dict(role="system"),
            "user": dict(role="user"),
            "summary": dict(role="system", content=FREEHAND_COMPACTION_SYSTEM),
        }
        req = dict(
            kind="request", turn=1, frame="f", keep=0, add=["system", "user"], items=2
        )
        edit = dict(
            kind="edit",
            when="compaction",
            turn=2,
            after=["u"],
            removed=["z"],
            added=["u"],
        )
        tr = [
            req,
            req | dict(turn=2, frame="c", add=["summary", "user"]),
            edit,
            req | dict(turn=3),
        ]
        events = [
            dict(type="model_call"),
            dict(type="compaction_start", tokens_before=50),
            dict(type="compaction", tokens_before=50, new_items=1, old_items=1),
            dict(type="model_call"),
        ]
        receipt = dict(
            reported_model="M",
            attempt_effort="high",
            compactions=1,
            requests=3,
            tools=0,
        )
        self.assertEqual(cp.classify(tr, events, blobs, receipt)[1], 2)
        for bad in [
            tr[:2] + tr[3:],
            tr[:2] + [edit | dict(turn=1), tr[-1]],
            tr[:3] + [req | dict(keep=1)],
        ]:
            with self.assertRaises(ValueError):
                cp.classify(bad, events, blobs, receipt)

    def test_partial_panel_must_follow_planned_order(self):
        plan = [dict(task=t, first="low") for t in ("a", "b", "c")]
        rows = [r | dict(round="1") for r in plan]
        self.assertEqual(report.schedule_check(plan, rows[:2], True), ["c"])
        self.assertEqual(report.schedule_check(plan, rows, False), [])
        for bad in (
            [],
            rows[1:],
            rows[::-1],
            [rows[0], rows[2]],
            [rows[0] | dict(first="high")],
        ):
            with self.assertRaises(ValueError):
                report.schedule_check(plan, bad, True)
        with self.assertRaises(ValueError):
            report.schedule_check(plan, rows[:2], False)

    def test_field_system_binds_all_repetitions(self):
        import preflight_field_export as export

        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            for a in ("low", "high"):
                f = base / a
                f.mkdir()
                work = base / "runs" / "t" / a / "work"
                (f / "prompt.md").write_text(f"<cwd>\n{work}\n</cwd>\nsame")
            with patch.object(export, "ARCHIVE", base):
                x = dict(
                    task="t",
                    round=1,
                    low_run="low",
                    high_run="high",
                    low_opening="x",
                    high_opening="x",
                )
                export.bind([x], base)
                with self.assertRaises(ValueError):
                    export.bind([x | dict(high_opening="other")], base)
                q = base / "high" / "prompt.md"
                q.write_text(q.read_text().replace("same", "different"))
                with self.assertRaises(ValueError):
                    export.bind([x], base)

    def test_equal_task_ranking_and_resource_delta(self):
        positive = row("a") | dict(gain_score=0.8)
        negative = row("b") | dict(gain_score=0.2, low_passed=1, high_passed=0)
        cross = negative | dict(repo="other", task="c", gain_score=1.0)
        s = report.discrimination(
            {"a": [positive] * 3, "b": [negative], "c": [cross]}, "gain"
        )
        self.assertEqual((s["concordance"], s["within_repo_pairs"]), (1.0, 1))
        self.assertIsNone(
            report.discrimination({"a": [positive], "c": [cross]}, "gain")[
                "concordance"
            ]
        )
        a = positive | dict(high_output=500, high_reasoning=100, high_usd=0.00045)
        r = report.resource_change(
            [a] * 3 + [negative, cross | dict(low_missing=1)], "low"
        )
        self.assertEqual((r["tasks"], r["pairs"]), (2, 4))
        self.assertAlmostEqual(r["usd_per_task"]["reasoning"], -0.00003)
        self.assertAlmostEqual(r["mean_delta"]["usd"], -0.00015)

    def test_empty_shortlist_means_no_project_note(self):
        import preflight_empty as empty

        record = dict(ids=[], candidates=["release"], excerpt=data.sha(""), bytes=0)
        header = (
            "<context>\n<environment>\ncwd: /private/tmp/adaptive-client-001\n"
            "os: macOS 15.8.3 (arm64)\nshell: bash (commands run in bash -lc)\n"
            "date: 2026-12-20\n</environment>\n</context>\n\n"
        )
        text = header + empty.INSTRUCTION + "\n\nrepair"
        empty.empty_assignment(record, text, "repair")
        for bad in (
            text.replace("Implement", "note\n\nImplement"),
            text.replace("os:", "note\nos:"),
            text + "extra",
        ):
            with self.assertRaises(ValueError):
                empty.empty_assignment(record, bad, "repair")
        for bad in (dict(ids=["checkout"]), dict(candidates=[]), dict(bytes=3)):
            with self.assertRaises(ValueError):
                empty.empty_assignment(record | bad, text, "repair")

    def test_field_order_cannot_be_removed_to_skip_incidents(self):
        new = data.read_csv(data.DATA / "preflight-field.csv")
        prior = data.read_csv(data.DATA / "preflight-prior.csv")
        for r in new:
            r.pop("first")
        for subset in (new, new[:30], [prior[0] | dict(low_run="changed"), *prior[1:]]):
            with self.assertRaisesRegex(ValueError, "missing field order"):
                report.field(subset, prior, [], 50)

    def test_planning_matches_quality_bound(self):
        from preflight_planning import limit, quality

        for k in (0, 1, 4, 10):
            self.assertAlmostEqual(limit(k, 236, False), report.lower(k, 236))
            self.assertAlmostEqual(limit(k, 236, True), 1 - report.lower(236 - k, 236))
        self.assertAlmostEqual(quality(236, 4 / 236, 4 / 236), 0.30737618)
        self.assertGreater(
            quality(472, 4 / 236, 4 / 236), quality(236, 4 / 236, 4 / 236)
        )
        with self.assertRaises(ValueError):
            quality(236, 0, 0)


class PublishedReplay(unittest.TestCase):
    def test_published_counts_check_both_runs_and_the_original_inventory(self):
        from preflight_counts import COUNTS, summarize

        ledger = data.read_csv(data.DATA / "preflight-recheck.csv")
        controls = {
            r["task"]: r for r in data.read_csv(data.DATA / "preflight-controls.csv")
        }
        rows = data.read_csv(data.DATA / COUNTS)
        self.assertEqual(
            summarize(ledger, rows, controls),
            dict(
                target_only=229,
                target_and_preservation=7,
                other_test_exit=2,
                **{"pass": 230},
            ),
        )
        for change in (
            dict(repeat_returncode="1"),
            dict(repeat_p2p_total="0", original_p2p_total="0"),
            dict(repeat_f2p_total="9999999", original_f2p_total="9999999"),
            dict(repeat_p2p_passed="-1", original_p2p_passed="-1"),
        ):
            with self.assertRaises(ValueError):
                summarize(ledger, [rows[0] | change, *rows[1:]], controls)

    def test_followup_rounds_keep_the_original_group(self):
        from preflight_repeats import transitions

        rows = [
            dict(task=t, round=n, low_passed=lo, high_passed=hi)
            for t, outcomes in [
                ("A", [(1, 0), (0, 1), (0, 0)]),
                ("B", [(0, 1)] * 3),
                ("C", [(1, 1), (0, 0), (1, 0)]),
            ]
            for n, (lo, hi) in enumerate(outcomes, 1)
        ]
        result = transitions(rows[::-1])
        self.assertEqual(result["high"]["same_all_three"], 1)
        self.assertEqual(result["low"]["later"], dict(high=1, tie=1))
        self.assertEqual(result["tie"]["later"], dict(low=1, tie=1))
        for bad in ([], rows[1:], rows * 2, rows + [rows[-1] | dict(round=4)]):
            with self.assertRaises(ValueError):
                transitions(bad)

    def test_patch_recheck_matches_sealed_pair_ledger(self):
        rows = data.read_csv(data.DATA / "preflight-recheck.csv")
        panel = data.read_csv(data.DATA / "preflight-fresh.csv")
        original = {(r["task"], a): r for r in panel for a in ("low", "high")}
        self.assertEqual(len(original), 472)
        self.assertEqual(len({r["receipt"] for r in rows}), 472)
        self.assertEqual(len({r["run"] for r in rows}), 472)
        for r in rows:
            arm = r["effort"]
            first = original.pop((r["task"], arm))
            for k in ("run", "grade", "patch"):
                self.assertEqual(r[k], first[arm + "_" + k])
            self.assertEqual(r["original"], first[arm + "_state"])
            self.assertEqual(r["repeated"], r["original"])
            self.assertRegex(r["receipt"], r"^[0-9a-f]{64}$")
            if r["original"] == "invalid":
                self.assertEqual((r["comparison"], float(r["seconds"])), ("invalid", 0))
            else:
                self.assertIn(r["original"], {"pass", "fail"})
                self.assertEqual(r["comparison"], "same")
                self.assertTrue(0 < float(r["seconds"]) < math.inf)
        self.assertFalse(original)
