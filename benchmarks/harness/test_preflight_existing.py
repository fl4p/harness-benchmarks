"""Synthetic gate and public-ledger examples. Never starts a container."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import preflight_existing as existing
from preflight_existing_report import reference_panel, references, tally


def output(lines, code=0):
    return dict(
        output=f"{existing.hs.READY}\n{existing.hs.MARKER}\n{lines}", returncode=code
    )


class Existing(unittest.TestCase):
    def test_reference_recheck_keeps_disagreements(self):
        bases = [
            dict(task="A", arm="base", status="green", receipt="original", passed="4")
        ]
        first = dict(
            task="A",
            base="original",
            parser="full",
            receipt="a" * 64,
            status="red",
            failed="1",
            passed="3",
            missing="1",
            code="1",
            seconds="1.1",
        )
        second = first | dict(
            receipt="b" * 64,
            status="green",
            failed="0",
            passed="4",
            missing="0",
            code="0",
        )
        result = reference_panel(bases, [first], [second], [], set())
        self.assertEqual(result["changed_repeat"], 1)
        for bad in (
            dict(base="other"),
            dict(parser="outer"),
            dict(receipt="a" * 64),
            dict(status="green", failed="1"),
            dict(missing="1000000"),
        ):
            with self.assertRaises(ValueError):
                reference_panel(bases, [first], [second | bad], [], set())
        with self.assertRaises(ValueError):
            reference_panel(bases, [first], [], [], set())

    def test_outer_summary_ignores_nested_runner(self):
        from preflight_outer import outer

        summary = "========= short test summary info =========\n"
        nested = summary + "FAILED inner.py::test_X\n" + summary
        rec = output(nested + "PASSED outer.py::test_y")
        repo = "pytest-dev/pytest"
        self.assertEqual(existing.evaluate(repo, rec)[0], "unavailable")
        self.assertEqual(
            existing.evaluate(repo, outer(rec)), ("green", {"outer.py::test_y"}, 0)
        )
        missing = output("PASSED outer.py::test_y")
        self.assertEqual(existing.evaluate(repo, outer(missing))[0], "unavailable")

    def test_reference_charged_once_for_two_failures(self):
        panel = [dict(task="A", low_state="pass", high_state="pass")]
        rows = [
            dict(task="A", arm=a, status="red", failed="2") for a in ("low", "high")
        ]
        refs = [
            dict(
                task="A",
                arm=r["arm"],
                worker_failed="2",
                hidden="pass",
                reference="red",
                reference_failed="2",
                shared="2",
                reference_s="1.2",
                receipt="a" * 64,
            )
            for r in rows
        ]
        result = references(panel, rows, refs)
        self.assertEqual(result["overlap"]["pass"]["all"], 2)
        self.assertAlmostEqual(result["seconds"], 1.2)
        for bad in (
            dict(shared="3"),
            dict(shared="1000000"),
            dict(reference_s="1.4"),
            dict(hidden="fail"),
        ):
            with self.assertRaises(ValueError):
                references(panel, rows, [refs[0], refs[1] | bad])
        with self.assertRaises(ValueError):
            references(panel, rows, refs[:1])

    def test_exact_identifiers_for_reference_conflicts(self):
        from preflight_conflicts import failures

        summary = "========= short test summary info =========\n"
        one = output(
            summary + "FAILED a.py::test_a - AssertionError\nFAILED a.py::test_b", 1
        )
        other = output(summary + "FAILED a.py::test_b\nFAILED a.py::test_aa", 1)
        repo = "pytest-dev/pytest"
        self.assertEqual(failures(repo, one) & failures(repo, other), {"a.py::test_b"})
        with self.assertRaises(ValueError):
            failures(repo, output("FAILED a.py::test_a", 124))
        captured = summary + "FAILED inner.py::test_X\n" + summary
        self.assertEqual(
            failures(repo, output(captured + "FAILED outer.py::test_b", 1)),
            {"outer.py::test_b"},
        )
        self.assertIsNone(failures(repo, output("FAILED inner.py::test_X", 1)))

    def test_only_complete_success_can_go_green(self):
        def state(r, expected=None):
            return existing.evaluate("pytest-dev/pytest", r, expected)[0]

        good = "PASSED tests/a.py::test_a\n"
        fail = "FAILED tests/a.py::test_a - AssertionError\n"
        self.assertEqual(state(output(good)), "green")
        self.assertEqual(state(output(fail, 1)), "red")
        self.assertEqual(state(output(good), {"tests/b.py::test_b"}), "missing")
        for r in (
            output(""),
            output(good, 1),
            output(good, 124),
            output(good * 2),
            output(good * 1000),
            output(fail),
            dict(output=good, returncode=0),
            output("SKIPPED test_x"),
        ):
            self.assertEqual(state(r), "unavailable")

    def test_omit_hidden_tests_and_bind_receipt(self):
        item = dict(test_patch="hidden", test_command="command")
        link = dict(task="task", arm="low", patch="before")
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(existing.hs, "execute", return_value=(0, "result")) as execute,
        ):
            root = Path(tmp)
            with self.assertRaises((ValueError, FileNotFoundError)):
                existing.exercise(root, item, "patch", link, False, None)
            with patch.object(existing.time, "monotonic", side_effect=[0, 1]):
                actual = existing.exercise(root, item, "patch", link, True, None)
            execute.assert_called_once_with(item | dict(test_patch=""), "patch", 300)
            self.assertEqual(
                actual, existing.exercise(root, item, "patch", link, False, None)
            )
            with self.assertRaisesRegex(ValueError, "stale"):
                existing.exercise(
                    root, item, "other", link | dict(patch="new"), True, None
                )
            self.assertEqual(execute.call_count, 1)
            self.assertEqual(item["test_patch"], "hidden")

    def test_public_counts(self):
        panel = [dict(task="a", low_state="fail", high_state="pass")]
        rows = [
            dict(
                task="a",
                arm=a,
                status="green",
                passed=3,
                failed=0,
                missing=0,
                code=0,
                seconds=1,
                receipt=str(i) * 64,
            )
            for i, a in enumerate(("base", "low", "high"))
        ]
        self.assertEqual(tally(panel, rows)["counts"]["only_high_fail"], {"green": 1})
        for change in (
            dict(seconds="nan"),
            dict(missing=1),
            dict(passed=1),
            dict(passed=0),
            dict(code=1),
            dict(status="no_base"),
            dict(receipt=rows[0]["receipt"]),
        ):
            with self.assertRaises(ValueError):
                tally(panel, [rows[0], rows[1] | change, rows[2]])
        for bad in (rows[:-1], rows + rows):
            with self.assertRaises(ValueError):
                tally(panel, bad)
        for change in (
            dict(code=1, failed=1, status="unavailable"),
            dict(status="missing", missing=4),
            dict(status="missing", missing=10**9),
            dict(status="missing", passed=1, missing=1),
        ):
            with self.assertRaises(ValueError):
                tally(panel, [rows[0], rows[1] | change, rows[2]])
