"""Offline checks for paired blinding, quality aggregation and snapshots."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import parent_quality


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class BlindTests(unittest.TestCase):
    def setUp(self):
        self.answers = {"delegated": "delegated answer", "solo": "solo answer"}

    def test_round_trip_and_content_binding(self):
        packet, key = parent_quality.blind(self.answers)
        self.assertEqual(set(packet), set(key))
        self.assertEqual(set(key.values()), {"delegated", "solo"})
        self.assertEqual(set(packet.values()), set(self.answers.values()))
        for label, arm in key.items():
            self.assertIsInstance(label, str)
            self.assertNotIn(arm, label)
            self.assertNotIn("delegated", label.split("-")[0])
            self.assertNotIn("solo", label.split("-")[0])
            self.assertEqual(packet[label], self.answers[arm])
            self.assertTrue(label.endswith(digest(self.answers[arm])))
        self.assertEqual(packet, json.loads(json.dumps(packet)))
        self.assertEqual(key, json.loads(json.dumps(key)))

        grades = {
            label: ("unknown" if arm == "delegated" else "fail")
            for label, arm in key.items()
        }
        self.assertEqual(
            parent_quality.unblind(packet, key, grades),
            {"delegated": "unknown", "solo": "fail"},
        )

    def test_labels_are_fresh_and_randomized(self):
        answers = {"delegated": "same", "solo": "same"}
        packet, key = parent_quality.blind(answers)
        other_packet, other_key = parent_quality.blind(answers)
        self.assertTrue(all(label.endswith(digest("same")) for label in packet))
        self.assertTrue(set(packet).isdisjoint(other_packet))
        self.assertTrue(set(key).isdisjoint(other_key))
        self.assertEqual(set(packet.values()), {"same"})
        self.assertEqual(set(key.values()), {"delegated", "solo"})

    def test_input_validation(self):
        for bad in (
            None,
            [],
            {"delegated": "x"},
            {"solo": "x"},
            {"delegated": "x", "solo": "y", "extra": "z"},
            {"delegated": 1, "solo": "y"},
            {"delegated": "x", "solo": None},
        ):
            with self.subTest(answers=bad), self.assertRaises(ValueError):
                parent_quality.blind(bad)

    def test_tampering_detected(self):
        packet, key = parent_quality.blind(self.answers)
        label = next(iter(packet))
        grades = {name: "pass" for name in packet}
        tampered = []
        bad = dict(packet)
        bad[label] += " tampered"
        tampered.append((bad, key))
        bad = dict(packet)
        bad["extra"] = "answer"
        tampered.append((bad, key))
        bad = dict(packet)
        del bad[label]
        tampered.append((bad, key))
        bad = dict(key)
        bad[label] = "invalid-arm"
        tampered.append((packet, bad))
        bad = dict(key)
        del bad[label]
        tampered.append((packet, bad))
        bad = dict(key)
        bad["extra"] = "delegated"
        tampered.append((packet, bad))
        bad = dict(packet)
        new_label = label + "0"
        bad[new_label] = bad.pop(label)
        tampered.append((bad, dict(key, **{new_label: key[label]})))

        for bad_packet, bad_key in tampered:
            with self.subTest(packet=bad_packet, key=bad_key):
                with self.assertRaises(ValueError):
                    parent_quality.unblind(bad_packet, bad_key, grades)
        with self.assertRaises(ValueError):
            parent_quality.unblind([], key, grades)
        with self.assertRaises(ValueError):
            parent_quality.unblind(packet, [], grades)

    def test_malformed_grades_rejected(self):
        packet, key = parent_quality.blind(self.answers)
        first, second = list(packet)
        for bad in (
            None,
            [],
            "pass",
            {first: "pass"},
            {first: "pass", second: "pass", "extra": "pass"},
            {first: "pass", second: "maybe"},
            {first: "pass", second: "PASS"},
            {first: "pass", second: None},
            {first: "pass", second: {}},
            {first: "pass", second: {"criterion": "bad"}},
            {first: "pass", second: {"": "pass"}},
        ):
            with self.subTest(grades=bad), self.assertRaises(ValueError):
                parent_quality.unblind(packet, key, bad)
        per_criterion = {name: {"correctness": "pass"} for name in packet}
        self.assertEqual(
            parent_quality.unblind(packet, key, per_criterion),
            {"delegated": {"correctness": "pass"}, "solo": {"correctness": "pass"}},
        )


class ScoreTests(unittest.TestCase):
    def test_precedence_and_independence(self):
        evidence = {
            "delegated": {
                "correctness": "pass",
                "clarity": "unknown",
                "safety": "pass",
            },
            "solo": {
                "correctness": "pass",
                "clarity": "pass",
                "safety": "fail",
            },
        }
        self.assertEqual(
            parent_quality.score(evidence),
            {"delegated": "unknown", "solo": "fail"},
        )
        evidence["delegated"]["safety"] = "fail"
        self.assertEqual(
            parent_quality.score(evidence),
            {"delegated": "fail", "solo": "fail"},
        )
        self.assertEqual(
            parent_quality.score(
                {
                    "delegated": {"a": "pass", "b": "pass"},
                    "solo": {"a": "unknown", "b": "pass"},
                }
            ),
            {"delegated": "pass", "solo": "unknown"},
        )

    def test_identical_nonempty_criteria_required(self):
        for bad in (
            None,
            [],
            {"delegated": {"a": "pass"}},
            {"solo": {"a": "pass"}},
            {"delegated": {"a": "pass"}, "solo": {"a": "pass"}, "extra": {}},
            {"delegated": {}, "solo": {}},
            {"delegated": {"a": "pass"}, "solo": {}},
            {"delegated": {"a": "pass"}, "solo": {"b": "pass"}},
            {"delegated": {"a": "pass", "b": "pass"}, "solo": {"a": "pass"}},
            {"delegated": {"a": "bad"}, "solo": {"a": "bad"}},
            {"delegated": {"a": None}, "solo": {"a": None}},
            {"delegated": {"": "pass"}, "solo": {"": "pass"}},
            {"delegated": {1: "pass"}, "solo": {1: "pass"}},
            {"delegated": ["pass"], "solo": ["pass"]},
        ):
            with self.subTest(evidence=bad), self.assertRaises(ValueError):
                parent_quality.score(bad)


class RegressionTests(unittest.TestCase):
    def py(self, code):
        return [sys.executable, "-c", code]

    def test_exit_status_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                parent_quality.regression(self.py("raise SystemExit(0)"), tmp), "pass"
            )
            self.assertEqual(
                parent_quality.regression(self.py("raise SystemExit(1)"), tmp), "fail"
            )
            for code in (2, 3, 127, 255):
                with self.subTest(code=code):
                    self.assertEqual(
                        parent_quality.regression(
                            self.py(f"raise SystemExit({code})"), tmp
                        ),
                        "unknown",
                    )

    def test_timeout_missing_command_and_bad_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                parent_quality.regression(
                    self.py("import time; time.sleep(5)"), tmp, timeout=0.2
                ),
                "unknown",
            )
            self.assertEqual(
                parent_quality.regression(["/definitely/not/a/command"], tmp),
                "unknown",
            )
            self.assertEqual(
                parent_quality.regression(["./missing-script"], tmp), "unknown"
            )
            for command in (
                "echo hi",
                [],
                ("",),
                ["echo", 1],
                [None],
                ["echo hi"],
            ):
                with self.subTest(command=command):
                    self.assertEqual(parent_quality.regression(command, tmp), "unknown")
            self.assertEqual(
                parent_quality.regression(["echo"], tmp, timeout=0), "unknown"
            )
            self.assertEqual(
                parent_quality.regression(["echo"], tmp, timeout=-1), "unknown"
            )
            self.assertEqual(
                parent_quality.regression(["echo"], Path(tmp) / "missing"), "unknown"
            )
            self.assertEqual(parent_quality.regression(["echo"], None), "unknown")

    def test_disposable_snapshot_and_no_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            source.mkdir()
            (source / "data.txt").write_text("original")
            code = (
                "from pathlib import Path; "
                "p = Path('data.txt'); "
                "assert p.read_text() == 'original'; "
                "p.write_text('changed'); "
                "Path('created.txt').write_text('new')"
            )
            self.assertEqual(parent_quality.regression(self.py(code), source), "pass")
            self.assertEqual((source / "data.txt").read_text(), "original")
            self.assertFalse((source / "created.txt").exists())

            marker = Path(tmp) / "shell-marker"
            self.assertEqual(
                parent_quality.regression([f"touch {marker}"], source), "unknown"
            )
            self.assertFalse(marker.exists())

            script = source / "check.py"
            script.write_text("import pathlib; print(pathlib.Path.cwd().name)\n")
            self.assertEqual(
                parent_quality.regression([sys.executable, script.name], source),
                "pass",
            )


if __name__ == "__main__":
    unittest.main()
