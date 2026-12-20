"""Offline branch, lineage and mutation checks for the recovery runner."""

from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import worker_recovery as w
from worker_replay import h, save


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.f = SimpleNamespace(key="toy", starter={"a": b"original"}, brief="Fix a.")
        root = self.d / "runs" / "toy"
        files = {"a": b"attempt"}
        self.work = root / "high" / "work"
        h.write(self.work, files)
        for stage in ("low", "high", "review"):
            folder = root / stage
            folder.mkdir(exist_ok=True)
            save(folder / "stats", dict(run_id=stage))
            save(folder / "verdict", dict(source=h.fingerprint(files), passed=False))
        (root / "review" / "answer").write_text("Inspect line 2.")
        save(
            self.d / "symptoms.json",
            {"toy": dict(source=h.fingerprint(files), message="Wrong total")},
        )

    def test_patch_and_fresh(self):
        for stage, parent in (
            ("blind-low", "low"),
            ("blind-high", "low"),
            ("repeat", "high"),
        ):
            files, prompt, meta = w.inputs(self.d, self.f, stage)
            self.assertEqual(
                (files, prompt, meta["parent"]),
                (self.f.starter, w.r.prompt(self.f), parent),
            )
        contexts = [w.inputs(self.d, self.f, s) for s in w.PATCH]
        for files, prompt, meta in contexts:
            self.assertEqual(files, {"a": b"attempt"})
            self.assertIn("Wrong total", prompt)
            self.assertEqual(meta["parent"], "high")
        self.assertTrue(contexts[2][1].startswith(contexts[0][1]))
        self.assertIn("Inspect line 2.", contexts[2][1])
        self.assertEqual(contexts[1][2]["route"]["role"], "reviewer")
        self.assertEqual(contexts[2][2]["review"], "review")
        self.assertNotIn("Inspect line 2.", contexts[0][1])

    def test_changed_parent(self):
        for text in (b"attempt!", b"", b"x" * 100000):
            (self.work / "a").write_bytes(text)
            with self.assertRaisesRegex(ValueError, "patch changed"):
                w.inputs(self.d, self.f, "feedback")

    def test_no_retry_after_success(self):
        save(self.work.parent / "verdict", dict(passed=True))
        self.assertCountEqual(
            list(w.schedule(self.d, ["toy"], "retry")),
            [("toy", "blind-low"), ("toy", "blind-high")],
        )
        with self.assertRaises(ValueError):
            w.inputs(self.d, self.f, "repeat")
