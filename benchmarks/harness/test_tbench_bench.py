"""Offline unit tests for benchmarks/harness/tbench_bench.py."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

import tbench_bench as tb


class TestTBenchHelpers(unittest.TestCase):
    def test_parse_reward(self):
        self.assertEqual(tb.parse_reward("1\n"), 1.0)
        self.assertEqual(tb.parse_reward("0\n"), 0.0)
        self.assertEqual(tb.parse_reward("0.5\n"), 0.5)
        self.assertIsNone(tb.parse_reward(""))
        self.assertIsNone(tb.parse_reward("not-a-number"))

    def test_resolve_tasks_and_schedule(self):
        s8 = tb.resolve_tasks(["slice8"])
        self.assertEqual(len(s8), 8)
        self.assertEqual(len(set(s8)), 8)
        h6 = tb.resolve_tasks(["hard6"])
        self.assertEqual(len(h6), 6)
        self.assertEqual(len(set(h6)), 6)
        p1 = tb.make_schedule(["a", "b"], ["pi-minimal", "freehand-compact-both", "freehand-stock"], 2, 123)
        p2 = tb.make_schedule(["a", "b"], ["pi-minimal", "freehand-compact-both", "freehand-stock"], 2, 123)
        self.assertEqual(p1, p2)
        self.assertEqual(len(p1), 12)

    def test_estimate_direct_usd(self):
        self.assertAlmostEqual(tb.estimate_direct_usd("astra", 1_000_000, 500_000, 100_000), 8.2, places=4)
        self.assertAlmostEqual(tb.estimate_direct_usd("fireworks/deepseek-1214", 1_000_000, 500_000, 100_000), 0.1365, places=4)
        self.assertIsNone(tb.estimate_direct_usd("astra", None, 0, 10))

    def test_image_for_task(self):
        self.assertEqual(tb.image_for_task("sqlite-db-truncate"), "localhost/tb21-sqlite-db-truncate:latest")

    def test_count_compactions_from_events(self):
        lines = [
            '{"type":"session"}\n',
            '{"type":"compaction_start"}\n',
            '{"type":"compaction","dropped":12}\n',
            '{"type":"compaction_failed","error":"boom"}\n',
            "not json\n",
            '{"type":"compaction_end","result":{"summary":"ok"},"aborted":false}\n',
            '{"type":"compaction_end","aborted":true}\n',
            '{"type":"compaction_end","errorMessage":"failed"}\n',
            '{"type":"compaction_end","result":null}\n',
        ]
        self.assertEqual(tb.count_compactions_from_events(lines), 2)

    def test_save_trial_transcript(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            (src / "fh" / "sessions" / "sess1").mkdir(parents=True)
            (src / "fh" / "trace" / "tr1").mkdir(parents=True)
            (src / "stderr").write_text("warn line\n")
            (src / "fh" / "sessions" / "sess1" / "transcript.json").write_text('{"ok":true}')
            (src / "fh" / "sessions" / "sess1" / "prompt.md").write_text("sys")
            (src / "fh" / "trace" / "tr1" / "requests.jsonl").write_text('{"kind":"request"}\n')
            dst = root / "out" / "transcript"
            tb._save_trial_transcript(dst, src, ['{"type":"tool_start"}\n', '{"type":"result"}'])
            self.assertEqual(
                (dst / "events.jsonl").read_text(),
                '{"type":"tool_start"}\n{"type":"result"}\n',
            )
            self.assertEqual((dst / "child-stderr.txt").read_text(), "warn line\n")
            self.assertEqual((dst / "transcript.json").read_text(), '{"ok":true}')
            self.assertEqual((dst / "prompt.md").read_text(), "sys")
            self.assertEqual((dst / "trace" / "requests.jsonl").read_text(), '{"kind":"request"}\n')
            self.assertEqual(dst.stat().st_mode & 0o777, 0o700)
            self.assertEqual((dst / "events.jsonl").stat().st_mode & 0o777, 0o600)
            # Rerunning into the same destination must clear stale files like events.jsonl
            tb._save_trial_transcript(dst, src, [])
            self.assertFalse((dst / "events.jsonl").exists())
            self.assertEqual((dst / "transcript.json").read_text(), '{"ok":true}')

    def test_drain_stdout_nonblocking(self):
        r, w = os.pipe()
        os.write(w, b"a\nb\nc\n")
        f = os.fdopen(r, "r")
        try:
            lines = [f.readline()]
            tb._drain_stdout(f, lines)
            self.assertEqual(lines, ["a\n", "b\n", "c\n"])
        finally:
            f.close()
            os.close(w)


if __name__ == "__main__":
    unittest.main()
