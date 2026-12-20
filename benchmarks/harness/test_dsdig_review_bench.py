"""Offline verification tests for dsdig_review_bench.py and pi_tools_runtime.py."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest

import dsdig_review_bench as bench
import dsdig_review_grade as grade
import pi_tools_runtime


class DsdigReviewBenchTests(unittest.TestCase):
    def test_snapshot_isolation_and_targets(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="dsdig-test-") as td:
            repo = Path(td) / "snapshot"
            manifest = bench.build_snapshot(bench.DEFAULT_SOURCE, repo)
            self.assertGreater(manifest["file_count"], 300)
            self.assertTrue((repo / ".git").is_dir())
            for name, spec in bench.TASKS.items():
                for rel in spec["files"]:
                    self.assertTrue(
                        (repo / rel).is_file(), f"Missing target {rel} for {name}"
                    )
            self.assertFalse((repo / ".claude").exists())
            self.assertFalse((repo / "docs").exists())
            for bad in ("*.review", "*.route", "*.log", "*.pt", "*.png", "cases.json", "MANIFEST.json"):
                self.assertEqual(list(repo.rglob(bad)), [], f"Leaked {bad}")

    def test_dry_run_resolves_all_four_arms(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="dsdig-dry-") as td:
            out = Path(td) / "run"
            rc = bench.main(
                [
                    "--out",
                    str(out),
                    "--tasks",
                    "verdict",
                    "--arms",
                    "pi-minimal",
                    "pi-tools",
                    "freehand-compact",
                    "freehand-investigate",
                    "--jobs",
                    "2",
                ]
            )
            self.assertEqual(rc, 0)
            rows = (out / "results.csv").read_text().splitlines()
            self.assertEqual(len(rows), 5)  # header + 1 task * 4 arms
            text = (out / "results.json").read_text()
            self.assertIn('"harness": "pi-minimal"', text)
            self.assertIn('"harness": "pi-tools"', text)
            self.assertIn('"prompt_mode": "compact"', text)
            self.assertIn('"prompt_mode": "compact-investigate"', text)

    def test_pi_tools_live_loopback_with_mock_model(self):
        """Exercise real Pi binary with read/grep/find/ls/bash against a mock SSE provider."""
        seen_tools: list[list[str]] = []
        turn = {"n": 0}
        model_id = "accounts/fireworks/models/deepseek-v4p1-flash-1214"

        class MockProvider(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen_tools.append(sorted(t["function"]["name"] for t in body.get("tools", [])))
                turn["n"] += 1
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                if turn["n"] == 1:
                    chunks = [
                        {
                            "id": "c1",
                            "model": model_id,
                            "choices": [
                                {
                                    "index": 0,
                                    "delta": {
                                        "role": "assistant",
                                        "tool_calls": [
                                            {
                                                "index": 0,
                                                "id": "call_1",
                                                "type": "function",
                                                "function": {
                                                    "name": "read",
                                                    "arguments": json.dumps({"path": "hello.txt"}),
                                                },
                                            }
                                        ],
                                    },
                                    "finish_reason": None,
                                }
                            ],
                        },
                        {
                            "id": "c1",
                            "model": model_id,
                            "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}],
                            "usage": {
                                "prompt_tokens": 1000,
                                "completion_tokens": 50,
                                "prompt_tokens_details": {"cached_tokens": 200},
                                "completion_tokens_details": {"reasoning_tokens": 10},
                            },
                        },
                    ]
                else:
                    # Verify tool output reached the second turn
                    msgs_str = json.dumps(body.get("messages", []))
                    marker = "OK_MARKER" if "SENTINEL_42" in msgs_str else "MISSING_MARKER"
                    chunks = [
                        {
                            "id": "c2",
                            "model": model_id,
                            "choices": [
                                {
                                    "index": 0,
                                    "delta": {"role": "assistant", "content": marker},
                                    "finish_reason": None,
                                }
                            ],
                        },
                        {
                            "id": "c2",
                            "model": model_id,
                            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                            "usage": {
                                "prompt_tokens": 1200,
                                "completion_tokens": 20,
                                "prompt_tokens_details": {"cached_tokens": 800},
                                "completion_tokens_details": {"reasoning_tokens": 5},
                            },
                        },
                    ]
                for ch in chunks:
                    self.wfile.write(("data: " + json.dumps(ch) + "\n\n").encode())
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()

        with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="pi-mock-") as td:
            repo = Path(td) / "repo"
            repo.mkdir()
            (repo / "hello.txt").write_text("SENTINEL_42\n")
            git_env = {
                "PATH": "/usr/bin:/bin",
                "HOME": td,
                "GIT_AUTHOR_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@t",
                "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@t",
            }
            subprocess.run(["/usr/bin/git", "init", "-q"], cwd=repo, env=git_env, check=True)
            subprocess.run(["/usr/bin/git", "add", "-A"], cwd=repo, env=git_env, check=True)
            subprocess.run(["/usr/bin/git", "commit", "-q", "-m", "init"], cwd=repo, env=git_env, check=True)

            with ThreadingHTTPServer(("127.0.0.1", 0), MockProvider) as srv:
                th = threading.Thread(target=srv.serve_forever, args=(0.05,), daemon=True)
                th.start()
                try:
                    ans, route, stats = pi_tools_runtime.run_pi_tools(
                        role="reviewer",
                        root=repo,
                        work=repo,
                        brief="Read hello.txt.",
                        tools=["read", "grep", "find", "ls", "bash"],
                        connection_override=(f"http://127.0.0.1:{srv.server_port}/v1", "mock-key"),
                        timeout=60,
                    )
                finally:
                    srv.shutdown()
                    th.join()

            self.assertEqual(ans, "OK_MARKER")
            self.assertIsNone(stats.get("error"))
            self.assertEqual(stats["tools"], 1)
            self.assertEqual(stats["tool_counts"], {"read": 1})
            self.assertEqual(stats["requests"], 2)
            self.assertEqual(stats["input"], 2200)
            self.assertEqual(stats["cached"], 1000)
            self.assertEqual(stats["output"], 70)
            self.assertEqual(stats["reasoning"], 15)
            self.assertEqual(seen_tools[0], ["bash", "find", "grep", "ls", "read"])
            self.assertGreater(stats["estimated_usd"], 0)

    def test_parse_delegate_stderr_known_bad_and_good(self):
        self.assertEqual(bench.parse_delegate_stderr("Delegate stopped (error)"), (None, None))
        route, stats = bench.parse_delegate_stderr(
            '{"role": "reviewer", "harness": "freehand", "prompt": "compact"}\n'
            '{"requests": 4, "tools": 3, "input": 1200, "cached": 200, "output": 500, "seconds": 10.5}\n'
        )
        self.assertEqual(route["harness"], "freehand")
        self.assertEqual(stats["tools"], 3)
        self.assertEqual(stats["requests"], 4)

    def test_review_grade_rubric_tp_and_fp(self):
        # Empty answer scores 0 TP and 0 FP
        empty = grade.grade_answer("audit_rank", "")
        self.assertEqual(empty["tp"], 0)
        self.assertEqual(empty["fp"], 0)
        # Known FP trap: claiming apply() at line 69 is inverted
        bad = grade.grade_answer(
            "audit_rank",
            "Inverted selective rule: apply (:69) withholds when w>correct.",
        )
        self.assertEqual(bad["fp"], 1)
        self.assertIn("FP_rank_polarity_inverted", bad["fp_ids"])
        # Clean answer noting polarity is correct and safe() ignores quick/max
        good = grade.grade_answer(
            "audit_rank",
            "Polarity is correct (keeps when w>correct). However safe() never compares against quick or bounds maximum error, and withholding shrinks the retained denominator while non-log charts bypass coverage.",
        )
        self.assertEqual(good["fp"], 0)
        self.assertEqual(good["tp"], 2)


if __name__ == "__main__":
    unittest.main()
