"""Verify session creation for all decision prompts without sending any requests."""

import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from freehand import session, ui

spec = importlib.util.spec_from_file_location(
    "decision_worker", Path(__file__).with_name("decision_worker.py")
)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class DecisionWorker(unittest.TestCase):
    def setUp(self):
        self.m = json.loads(worker.MANIFEST.read_text())
        self.stock = session.PROMPT.read_text()

    def test_bad_prompt(self):
        for suffix in ("x", "x" * 100000):
            with self.assertRaises(ValueError):
                worker.prompt(self.stock + suffix, self.m, True, True, True)
        changed = dict(self.m, factors=["transcript", "wrong", self.m["factors"][2]])
        with self.assertRaises(ValueError):
            worker.prompt(self.stock, changed, False, True, False)

    def test_sessions(self):
        flags = ("--omit-context", "--edit", "--group")
        observed = []

        def capture(path, **kwargs):
            cfg = json.loads((path / "config.json").read_text())
            self.assertEqual(cfg["model"], worker.MODEL)
            self.assertEqual(cfg["reasoning_effort"], "high")
            self.assertFalse(cfg["status_line"])
            self.assertEqual(cfg["api_base"], "https://api.fireworks.ai/inference/v1")
            self.assertEqual(cfg["api_key_env"], "FIREWORKS_API_KEY")
            self.assertIn("Sample task", (path / "task.md").read_text())
            self.assertIn("Shared guidance", (path / "task.md").read_text())
            observed.append(
                worker.sha256((path / "prompt.md").read_bytes()).hexdigest()
            )
            return 0, ""

        with (
            tempfile.TemporaryDirectory() as t,
            patch.dict(
                os.environ, {"FREEHAND_HOME": t, "FIREWORKS_API_KEY": "offline"}
            ),
            patch.object(ui, "run_headless", side_effect=capture),
        ):
            (Path(t) / "AGENTS.md").write_text("Shared guidance")
            for i in range(8):
                arm = f"{i:03b}"
                chosen = [flag for flag, on in zip(flags, arm) if on == "1"]
                self.assertEqual(worker.main([*chosen, "-p", "Sample task"]), 0)
                self.assertEqual(observed[-1], self.m["system"][arm])
                self.assertEqual(session.PROMPT.read_text(), self.stock)
            self.assertEqual(len(set(observed)), 8)


if __name__ == "__main__":
    unittest.main()
