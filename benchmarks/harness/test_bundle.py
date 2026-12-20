"""Offline checks for the matched Bash grouping study."""

import csv
import hashlib
from itertools import product
from pathlib import Path
import tempfile
import unittest

import bundle_grade as grade
import bundle_followup as followup
import bundle_report as report
import bundle_run as run


class Design(unittest.TestCase):
    def test_effort_difference_pairs_issues(self):
        panels = {
            e: [
                dict(task=t, arm=a, usd=1 if a == "stock" else price, passed=True)
                for t in ("a", "b")
                for a in ("stock", "multi")
            ]
            for e, price in (("high", 0.90), ("low", 0.75))
        }
        v = report.effort_difference(panels, "multi", 16)
        self.assertAlmostEqual(v["estimate"], -15)
        self.assertAlmostEqual(v["ci"][1], -15)
        panels["low"].pop()
        with self.assertRaises(ValueError):
            report.effort_difference(panels, "multi", 16)

    def test_share_and_pass_denominators(self):
        left = {t: dict(requests=5, multi_turns=1, passed=True) for t in ("a", "b")}
        right = {t: dict(requests=3, multi_turns=1, passed=t == "a") for t in left}
        result = report.rates(left, right, 100)
        self.assertEqual(result["requests_per_pass_ratio"]["estimate"], 1.2)
        self.assertGreater(result["requests_per_pass_ratio"]["undefined"], 0)
        self.assertEqual(result["multi_share_delta_pp"]["estimate"], 25)
        empty = {t: dict(requests=1, multi_turns=0, passed=False) for t in left}
        for r in report.rates(left, empty, 10).values():
            self.assertIsNone(r["estimate"])
            self.assertIsNone(r["ci"])
            self.assertEqual(r["undefined"], 10)

    def test_sweeps(self):
        issues = [str(i) for i in range(52)]
        for effort in run.SEEDS:
            schedule = run.schedule(issues, effort)
            self.assertEqual(schedule, run.schedule(reversed(issues), effort))
            self.assertCountEqual(schedule, [[t, a] for t in issues for a in run.EXTRA])
            for i in (0, 52, 104):
                self.assertCountEqual([t for t, _ in schedule[i : i + 52]], issues)
                for j in range(i, i + 51, 3):
                    self.assertCountEqual(
                        [a for _, a in schedule[j : j + 3]], run.EXTRA
                    )
        with self.assertRaises(ValueError):
            run.schedule(issues + issues, "high")

    def test_conservative_shell_indicator(self):
        self.assertIs(grade.grouped("rg foo | \n head"), False)
        self.assertIs(grade.grouped("rg foo | \n head; cat bar"), True)
        self.assertIsNone(grade.grouped("sed -i s/a/b/ file; cat file"))
        for command in (
            "cat a; cat b",
            "rg foo\nrg bar",
            "grep foo src | head; echo next; sed -n 2p f",
            "cat a && cat b",
        ):
            self.assertIs(grade.grouped(command), True)
        for command in (
            "rg foo | head",
            "cat a |\n head",
            "echo 'cat a; cat b'",
            "ls -la",
        ):
            self.assertIs(grade.grouped(command), False)
        for command in (
            "cat a # note; rg b",
            "cat <<EOF\ncat x\ncat y\nEOF",
            "cat 'broken",
        ):
            self.assertIsNone(grade.grouped(command))


class Exports(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cohort = {
            f"repo{i % 4}__{i}": "original" if i < 36 else "fresh" for i in range(52)
        }

    def panel(self, effort, change=None):
        path = self.root / f"{effort}.csv"
        plan = dict(
            panel=effort,
            effort=effort,
            seed=run.SEEDS[effort],
            schedule=run.schedule(self.cohort, effort),
            cohorts=self.cohort,
            extra=run.EXTRA,
            controls={},
            hashes={"bundle_run.py": run.RUNNER},
            timeout=900,
            model=run.base.run.repair.REPORTED,
            prompt=run.base.run.repair.PROMPT,
        )
        rows = [
            dict(
                task=t,
                arm=a,
                effort=effort,
                cohort=self.cohort[t],
                run_id=effort + str(i),
                prompt=t + a,
                system_sha256=report.SYSTEM,
                prefix="prefix",
                grade="grade",
                patch="patch",
                schema="schema",
                frame=effort,
                tools=3,
                requests=3,
                metered=3,
                web_calls=0,
                input=100,
                cached=0,
                output=100,
                reasoning=50,
                seconds=1,
                model_s=0.8,
                gap_s=0.1,
                estimated_usd=0.000075,
                passed=True,
                test_edits=False,
                first_input=10,
                prefix_changes=0,
                peak_input=60,
                zero_reads="[[2,30],[3,60]]",
                first_three_bytes=1,
                tool_bytes=1,
                large_results=0,
                repeated_bytes=0,
                single_turns=1,
                multi_turns=1,
                opening_calls=2,
                max_calls=2,
                extra_calls=1,
                grouped_calls=1,
                unclassified=0,
            )
            for i, (t, a) in enumerate(plan["schedule"])
        ]
        if change:
            change(rows)
        with path.open("w", newline="") as fp:
            w = csv.DictWriter(fp, fieldnames=rows[0])
            w.writeheader()
            w.writerows(rows)
        run.write_json(
            path.with_suffix(".json"),
            dict(
                plan=plan,
                csv=report.digest(path),
                frozen="0" * 64,
                grader=grade.GRADER,
                base_grader=grade.focus_grade.GRADER,
                trace=report.digest(Path(grade.focus_trace.__file__)),
                turns=report.digest(Path(grade.bundle_turns.__file__)),
            ),
        )
        return path

    def test_small_turn_summaries_match_enumeration(self):
        # Compare the arithmetic checks with every realizable short sequence.
        with self.panel("high").open() as fp:
            row = next(csv.DictReader(fp))
        row.update(zero_reads="[]", grouped_calls=0, first_three_bytes=0, tool_bytes=0)
        for turns in range(5):
            possible = {
                (
                    sum(n > 1 for n in calls),
                    calls[0] if calls else 0,
                    max(calls, default=0),
                    sum(calls),
                )
                for calls in product(range(1, 5), repeat=turns)
            }
            for counts in product(
                range(turns + 1), range(5), range(5), range(turns, 4 * turns + 1)
            ):
                multi, opening, peak, tools = counts
                candidate = dict(
                    row,
                    requests=turns + 1,
                    metered=turns + 1,
                    tools=tools,
                    single_turns=turns - multi,
                    multi_turns=multi,
                    opening_calls=opening,
                    max_calls=peak,
                    extra_calls=tools - turns,
                )
                if counts in possible:
                    report.validate(candidate)
                else:
                    with self.assertRaisesRegex(
                        ValueError, "inconsistent turns", msg=(turns, counts)
                    ):
                        report.validate(candidate)

    def test_replay(self):
        d = report.report([self.panel(e) for e in run.SEEDS], draws=8)
        for panel in d.values():
            self.assertEqual(panel["totals"]["multi"]["multi_share"], 0.5)
            self.assertEqual(panel["totals"]["multi"]["later_multi_share"], 0)
            self.assertEqual(panel["totals"]["multi"]["opening_calls"], 104)
            self.assertEqual(panel["totals"]["multi"]["requests_per_pass"], 3)
            self.assertEqual(panel["totals"]["shell"]["calls_per_turn"], 1.5)
            self.assertEqual(panel["multi_vs_stock"]["ratios"]["requests"]["ratio"], 1)
            self.assertEqual(panel["multi_vs_stock"]["changed"], {})
            self.assertEqual(
                panel["multi_vs_stock"]["leave_one_out"]["requests"], [1, 1]
            )
            self.assertEqual(
                panel["multi_vs_stock"]["omit_three_costliest"]["cost_per_pass"], 1
            )
            self.assertEqual(panel["shell_vs_stock"]["n"], 52)

    def test_followup_is_distinct_and_matched(self):
        low = self.panel("low")
        meta = report.read(low.with_suffix(".json"))
        meta["frozen"] = "1" * 64
        meta["followup"] = report.digest(Path(followup.__file__))
        meta["plan"]["hashes"]["bundle_repeat.py"] = report.digest(
            Path(__file__).with_name("bundle_repeat.py")
        )
        with low.open() as fp:
            old = {(r["task"], r["arm"]): r for r in csv.DictReader(fp)}
        ids = [t for t, c in self.cohort.items() if c == "fresh"]
        rows = [
            old[t, ("stock", "shell")[(i + sweep) % 2]].copy()
            for sweep in (0, 1)
            for i, t in enumerate(ids)
        ]
        for r in rows:
            r["run_id"] = "new-" + r["run_id"]
        meta["plan"].update(
            panel="repeat",
            seed=212007,
            cohorts=dict.fromkeys(ids, "fresh"),
            schedule=[[r["task"], r["arm"]] for r in rows],
        )
        path = self.root / "repeat.csv"

        def replay():
            with path.open("w", newline="") as fp:
                w = csv.DictWriter(fp, fieldnames=rows[0])
                w.writeheader()
                w.writerows(rows)
            meta["csv"] = report.digest(path)
            run.write_json(path.with_suffix(".json"), meta)
            return followup.analyze(path, low, draws=4)

        self.assertEqual(replay()["repeat"]["shell_vs_stock"]["n"], 16)
        for obj, key in (
            (meta, "frozen"),
            (meta, "followup"),
            (meta["plan"]["hashes"], "bundle_repeat.py"),
        ):
            saved = obj.pop(key)
            with self.assertRaisesRegex(ValueError, "inconsistent repeat metadata"):
                replay()
            obj[key] = saved
        for corrupt in (
            dict(prompt="bad"),
            dict(run_id=rows[1]["run_id"]),
            dict(run_id="low3"),
        ):
            saved = rows[0]
            rows[0] = saved | corrupt
            with self.assertRaisesRegex(ValueError, "reused run"):
                replay()
            rows[0] = saved

    def test_opening_and_peak_must_coexist(self):
        def mutate(rows):
            rows[0].update(
                single_turns=0,
                multi_turns=2,
                opening_calls=3,
                max_calls=4,
                tools=6,
                extra_calls=4,
            )

        with self.assertRaisesRegex(ValueError, "inconsistent turns"):
            report.load(self.panel("low", mutate))

    def test_incomplete_or_repeated(self):
        for fn in (
            lambda rows: rows.pop(),
            lambda rows: rows.append(rows[1]),
            lambda rows: rows[1].update(prompt=rows[0]["prompt"]),
            lambda rows: rows[1].update(run_id=rows[0]["run_id"]),
        ):
            with self.assertRaises(ValueError):
                report.load(self.panel("low", fn))
        path = self.panel("high")
        path.write_text(path.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "stale CSV"):
            report.load(path)

    def test_invalid_with_new_csv_digest(self):
        for field, value in (
            ("metered", 2),
            ("patch", hashlib.sha256(b"").hexdigest()),
            ("extra_calls", 0),
            ("max_calls", 3),
            ("max_calls", 10**6),
            ("opening_calls", 0),
            ("grouped_calls", 4),
            ("prefix_changes", 1),
            ("passed", "?"),
            ("test_edits", True),
            ("estimated_usd", 0.5),
            ("seconds", "nan"),
            ("zero_reads", "[[2,61]]"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                report.load(
                    self.panel("low", lambda rows: rows[0].update({field: value}))
                )

    def test_panel_identity(self):
        high = self.panel("high")
        low = self.panel("low", lambda rows: rows[0].update(prompt="wrong"))
        with self.assertRaisesRegex(ValueError, "mismatched panels"):
            report.report([high, low], draws=2)
        meta = report.read(high.with_suffix(".json"))
        meta["plan"]["extra"]["multi"] = ""
        run.write_json(high.with_suffix(".json"), meta)
        with self.assertRaisesRegex(ValueError, "changed treatments"):
            report.load(high)
