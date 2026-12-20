"""Offline route and audit regression checks for the 45-task worker suite."""

import json
import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile

import run
import tune
from tune_audit import check_tools


class WorkerRoutes(unittest.TestCase):
    def test_effort(self):
        for model, default in [("glm", "high"), ("luna", "medium")]:
            self.assertEqual(tune.settings(model, "base")["effort"], default)
            self.assertEqual(tune.settings(model, "brief+low")["effort"], "low")
        with self.assertRaises(ValueError):
            tune.settings("ultra", "low")

    def test_command(self):
        for model, expected, provider in [
            ("luna", run.LUNA, "openai-responses"),
            ("glm", run.GLM, "openai-chat"),
        ]:
            with (
                tempfile.TemporaryDirectory() as tmp,
                patch.dict(run.os.environ, FIREWORKS_API_KEY="dummy"),
                patch.object(
                    run,
                    "credentials",
                    return_value=(
                        {"account_id": "offline", "access_token": "dummy"},
                        0,
                    ),
                ),
            ):
                d = Path(tmp)
                cmd = run.freehand(
                    d, "freehand", {"PYTHONPATH": tmp}, "rules", "task", False, model
                )
                self.assertEqual(cmd[cmd.index("--model") + 1], expected)
                self.assertEqual(cmd[cmd.index("--provider") + 1], provider)
                cfg = run.read(d / "fh/config.json")
                self.assertNotIn("dummy", json.dumps(cfg))
                if model == "glm":
                    self.assertEqual(cfg["request_extra"], {"reasoning_effort": "high"})

    def test_launch_or_rejection(self):
        events = [{"event": kind} for kind in ("tool", "endtool")]
        call = dict(type="function_call", name="bash", call_id="one")
        result = dict(type="function_call_output", call_id="one")
        for timeout in (0, -1, 86401, 10**9):
            call["arguments"] = json.dumps({"timeout_s": timeout})
            result["output"] = (
                f"bash: timeout_s must be between 1 and 86400 seconds, got {timeout}; the command was not run"
            )
            self.assertEqual(check_tools(events, [call, result]), 1)
            with self.assertRaises(ValueError):
                check_tools(events, [call, {**result, "output": "unproved"}])
        for timeout in [1, 120, 86400]:
            call["arguments"] = json.dumps({"timeout_s": timeout})
            with self.assertRaises(ValueError):
                check_tools(events, [call, result])
            self.assertEqual(
                check_tools(
                    [events[0], {"event": "sandbox"}, events[1]], [call, result]
                ),
                0,
            )


if __name__ == "__main__":
    unittest.main()
