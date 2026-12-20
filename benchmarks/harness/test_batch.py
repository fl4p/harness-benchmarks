"""Offline checks for the prompt experiment, including both actual CLI adapters."""

import io
import json
from pathlib import Path
import tempfile
import unittest

import batch_run as batch
import batch_probe as probe
import batch_reads
import batch_resume
import loop_launch as launch
import loop_wire as wire


class BatchTest(unittest.TestCase):
    def test_schedule(self):
        plan = batch.schedule()
        self.assertEqual(len(plan), 72)
        for rep in range(1, 4):
            self.assertEqual(
                sum(r["clients"][0] == "batch" and r["repeat"] == rep for r in plan), 12
            )
        self.assertEqual(len(probe.schedule()), 432)

    def test_partial_pair(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            d = root / "pair-001/base"
            d.mkdir(parents=True)
            (d / "complete.json").touch()
            m = dict(plan=batch.schedule(), included=[])
            self.assertEqual(len(batch_resume.pending(m, root)), 72)
            m["included"] = [1]
            with self.assertRaises(ValueError):
                batch_resume.pending(m, root)
            (d.parent / "batch").mkdir()
            (d.parent / "batch/complete.json").touch()
            self.assertEqual(len(batch_resume.pending(m, root)), 71)

    def test_read_selection(self):
        files = {"sample.py": b""}
        for cmd in [
            "sed -n '5,10p' sample.py",
            "cat sample.py",
            "grep -n 'ok' sample.py",
        ]:
            self.assertIsNotNone(batch_reads.literal_read(cmd, Path("/tmp"), files))
        for cmd in [
            "cat missing",
            "rm sample.py",
            "cat a > sample.py",
            "cat sample.py | cat sample.py",
            "sed -n '1wz' sample.py",
            "grep --help sample.py",
            "sed -n '1,4p;w log' sample.py",
            "cat " + "x" * 30000,
        ]:
            self.assertIsNone(batch_reads.literal_read(cmd, Path("/tmp"), files))

    def test_history_and_frames(self):
        returned = {}

        def fake(raw, project):
            msgs = json.loads(raw)["messages"]
            if len(msgs) > 2:
                returned[client] = msgs[2].get("reasoning_content")
            data = launch.simulated(raw, project).read()
            return io.BytesIO(
                data.replace(
                    b'"role": "assistant", "tool_calls":',
                    b'"role": "assistant", "reasoning_content":"synthetic marker","tool_calls":',
                )
            )

        with (
            tempfile.TemporaryDirectory(dir="/tmp") as t,
            wire.gateway("mock", fake) as server,
        ):
            root = Path(t).resolve()
            frames = probe.templates(root)
            for client in probe.STYLES:
                d = root / client
                (d / "work/.tmp").mkdir(parents=True)
                sess = launch.Session(d, client, server)
                try:
                    sess.turn(probe.MARKER)
                finally:
                    sess.close()
            self.assertEqual(returned, {c: "synthetic marker" for c in probe.STYLES})
            task = next(iter(batch.cases.ISSUES))

            def frame(v):
                return json.loads(
                    probe.request(frames, dict(task=task, variant=v), "sample")
                )

            original = frame("0000")
            for name in probe.EXTRA:
                altered = frame(name)
                self.assertEqual(altered["messages"][1], original["messages"][1])
                self.assertEqual(
                    altered["messages"][0] == original["messages"][0],
                    name == "omit_description",
                )
                self.assertEqual(
                    altered["tools"] == original["tools"], name == "batch_instruction"
                )
            self.assertEqual(original, frame("0000"))


if __name__ == "__main__":
    unittest.main()
