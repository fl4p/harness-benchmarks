"""Exercise local selection on synthetic records only."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from preflight_coverage import CUTOFF, SCOPE, assignments, coverage, variations
from preflight_report import historical
from preflight_data import DATA


class Selection(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.root = Path(state.name)
        self.seq = 0

    def add(self, text="fix this", folder="/a", scope=SCOPE, **extra):
        self.seq += 1
        event = (
            dict(
                at=CUTOFF - 1,
                run_id=f"{self.seq:024x}",
                event="start",
                role="worker",
                web="offline",
                benchmark=False,
                harness="freehand",
                prompt="compact-both",
            )
            | extra
        )
        with (self.root / "runs.jsonl").open("a") as out:
            print(json.dumps(event), file=out)
        if text is not None:
            dest = self.root / "transcripts" / event["run_id"]
            dest.mkdir(parents=True)
            (dest / "task.md").write_text(
                f"<context>\n<environment>\ncwd: {folder}\n</environment>\n"
                f"ignore this memory\n</context>{scope}{text}"
            )

    def test_select_strip_and_deduplicate(self):
        self.add()
        self.add()
        self.add("line1\nline2")
        self.add(folder="/a/subdir")
        self.add(None)
        self.add(web="docs")
        self.add(scope="")
        self.add(scope=SCOPE * 3)
        self.add("  ")
        for extra in (
            dict(benchmark=True),
            dict(benchmark=None),
            dict(at=CUTOFF),
            dict(role="reviewer"),
            dict(retry_of="old"),
            dict(event="end"),
            dict(harness="pi"),
            dict(prompt="other"),
        ):
            self.add("ignore", **extra)
        stats, tasks = assignments(self.root, "/a")
        self.assertEqual(tasks, ["fix this", "line1\nline2"])
        self.assertEqual(
            stats,
            dict(
                eligible=9,
                matched=3,
                elsewhere=1,
                missing=1,
                unmatched=4,
                unknown_header=0,
            ),
        )

    def test_unavailable_never_means_zero_policy_coverage(self):
        self.add(None)
        self.add(scope=SCOPE * 100)
        with self.assertRaisesRegex(ValueError, "no matching"):
            assignments(self.root, "/a")
        self.add(None, run_id="000000000000000000000001")
        with self.assertRaisesRegex(ValueError, "invalid start"):
            assignments(self.root, "/a")

    def test_unreadable_task_never_leaks_a_run_id(self):
        self.add()
        self.add("unreadable")
        original = Path.open

        def guarded_open(path, *args, **kwargs):
            if path.parent.name == f"{2:024x}":
                raise PermissionError("private path must not escape", str(path))
            return original(path, *args, **kwargs)

        with patch.object(Path, "open", guarded_open):
            counts, texts = assignments(self.root, "/a")
        self.assertEqual((counts["missing"], texts), (1, ["fix this"]))

    def test_boundary_in_environment_is_not_an_assignment(self):
        self.add()
        self.add("bad", scope="")
        path = self.root / "transcripts" / f"{2:024x}" / "task.md"
        path.write_text(path.read_text().replace("ignore this memory", SCOPE + "memory"))
        self.add("also valid", scope="\n\nadditional guidance" + SCOPE)
        counts, texts = assignments(self.root, "/a")
        self.assertEqual((counts["unmatched"], texts), (1, ["fix this", "also valid"]))

    def test_formatting_preserves_words_and_groups(self):
        texts = ["next", "many-words " * 7 + "\n" + "long" * 40]
        for _, v in variations(texts[1]):
            self.assertEqual(v.split(), texts[1].split())
        _, training = historical(DATA)
        counts = coverage(training, texts)
        self.assertEqual([x["n"] for x in counts.values()], [1, 1, 2])
        for rule in ("gain_arm", "difficulty_arm"):
            info = counts["all"][rule]
            for style, r in info.items():
                self.assertEqual(
                    r["low"], info["original"]["low"] + r["to_low"] - r["to_high"]
                )
                self.assertEqual(
                    r["low"],
                    sum(
                        counts[g][rule][style]["low"] for g in ("one_line", "multiline")
                    ),
                )
        self.assertNotIn("many-words", json.dumps(counts))


class Whitespace(unittest.TestCase):
    def test_features_independent_of_line_boundaries(self):
        from preflight_whitespace import features

        for text in (
            "words and tests " * 18,
            "\n\n- a\n- b\n\n",
            "Traceback\n  a.py\n",
            "def\tfoo():\n    pass",
        ):
            for _, version in variations(text):
                self.assertEqual(features(text), features(version))

    def test_labels_and_duplicate_tasks_are_rejected(self):
        import preflight_data as data
        from preflight_whitespace import attach, FEATURES

        _, training = historical(DATA)
        counts = data.read_csv(DATA / FEATURES)
        prior = data.read_csv(DATA / "preflight-prior.csv")
        panel = {
            r["task"]: r for r in data.read_csv(DATA / data.PANEL) if not r["exclude"]
        }
        panel.pop("sympy__sympy-16988")
        _, fresh, field = attach(training, panel, prior, counts)
        self.assertEqual(len(fresh), 236)
        self.assertEqual(len(field), 30)
        for bad in (
            counts[:-1],
            [counts[1], *counts[1:]],
            counts * 3,
            [counts[0] | dict(lines="2"), *counts[1:]],
            [counts[0] | dict(gain="1"), *counts[1:]],
            [counts[0] | dict(words="nan"), *counts[1:]],
        ):
            with self.assertRaises(ValueError):
                attach(training, panel, prior, bad)
