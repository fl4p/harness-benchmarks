"""Offline native record fixtures and end-to-end replay, with no paid clients."""

import csv
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from parent_history import ROOT, MODELS, discover, historical, requests
from parent_quality import paired_regression
from parent_fork import git, prefix, read_result, execute
from parent_replay import report, run

RUN = "a" * 24
MODEL = MODELS["codex"][1]
USAGE = dict(input_tokens=250, cached_input_tokens=200, output_tokens=25)
METER = dict(
    type="token_usage_record", payload=dict(response_id="one", model=MODEL, usage=USAGE)
)
TEXT = dict(
    type="response_item",
    payload=dict(type="message", role="assistant", content=[dict(text="done")]),
)
DONE = dict(type="turn.completed", usage=USAGE)
CHILD = dict(
    parent="codex",
    at=2,
    benchmark=False,
    status="completed",
    role="worker",
    estimated_usd=0.1,
    requests=1,
    metered=1,
    input=99,
    cached=13,
    output=8,
    provider="fireworks",
    model="accounts/fireworks/models/deepseek-v4p1-flash-1214",
)


class Replay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "parent.jsonl"
        self.original = [
            dict(
                type="session_meta",
                payload=dict(model_provider="openai", id="original"),
            ),
            dict(type="turn_context", payload=dict(effort="medium")),
            dict(
                type="response_item",
                payload=dict(
                    type="message",
                    content="keep\n<!-- delegate:begin -->secret instructions<!-- delegate:end -->",
                ),
            ),
            METER,
            dict(
                type="response_item",
                payload=dict(type="function_call_output", output=dict(run_id=RUN)),
            ),
            dict(type="response_item", payload=dict(type="message", content="future")),
        ]
        self.source.write_text("".join(json.dumps(r) + "\n" for r in self.original))
        self.case = dict(
            client="codex",
            cut=3,
            end=5,
            case="abc",
            phases={"3": "launch"},
            runs=[RUN],
            transcript=str(self.source),
            brief="Add a file.",
            edit=True,
            sources=[dict(repo=str(self.root), rev="HEAD", files=["code"])],
        )
        self.runs = {RUN: CHILD}

    def test_seeded_discovery_excludes_benchmarks_and_copied_results(self):
        def sample():
            return list(discover(self.runs, 1, "abc", 5, {"codex": self.root}))

        self.assertEqual(sample()[0]["result"], 4)
        self.runs[RUN] = dict(CHILD, benchmark=True)
        self.assertEqual(sample(), [])
        self.runs[RUN] = CHILD
        (self.root / "duplicate.jsonl").write_text(self.source.read_text())
        self.assertEqual(sample(), [])

    def test_snapshot_and_capture(self):
        git(self.root, "init", "-q")
        (self.root / "code").write_text("original")
        git(self.root, "add", "code")
        git(
            self.root,
            "-c",
            "user.name=A",
            "-c",
            "user.email=a@example.com",
            "commit",
            "-qm",
            "fixture",
        )
        (self.root / "code").write_text("unsaved")
        old = self.source.read_bytes()

        def fake(args, env, work, timeout):
            self.assertNotIn("GIT_DIR", env)
            self.assertEqual((work / "code").read_text(), "original")
            path = next((Path(env["CODEX_HOME"]) / "sessions").rglob("*.jsonl"))
            self.assertNotRegex(
                path.read_text(), "secret instructions|future|run_id|delegate"
            )
            self.assertIn("keep", path.read_text())
            self.assertIn("resume", args)
            with path.open("a") as f:
                for r in [METER, TEXT]:
                    print(json.dumps(r), file=f)
            (work / "new").write_text("added")
            self.work = work
            return [DONE]

        out = self.root / "output"
        with (
            patch("parent_replay.telemetry", return_value=self.runs),
            patch("parent_fork.execute", side_effect=fake) as client,
            patch.dict(
                os.environ,
                GIT_DIR=str(self.root / ".git"),
                GIT_WORK_TREE=str(self.root),
            ),
        ):
            run(self.case, None, False)
            client.assert_not_called()
            self.assertTrue(run(self.case, out, True)["complete"])
        self.assertFalse(self.work.exists())
        self.assertEqual(self.source.read_bytes(), old)
        self.assertEqual((self.root / "code").read_text(), "unsaved")
        self.assertEqual(git(self.root, "diff", "--cached"), b"")
        self.assertIn("new file", (out / "solo.diff").read_text())
        self.assertEqual((out / "solo.txt").read_text(), "done")

    def test_retry_partial_and_unmetered(self):
        other = dict(
            CHILD,
            retry_of=RUN,
            status="incomplete",
            estimated_usd=None,
            partial_usage=dict(requests=1, input=33, cached=3, output=1),
        )
        for with_meter in [True, False]:
            if not with_meter:
                other.pop("partial_usage")
            rows, missing = historical(
                self.case, self.original, dict(self.runs, b=other)
            )
            self.assertEqual(len(rows), 2 + int(with_meter))
            self.assertEqual(missing, [1])
            if with_meter:
                self.assertEqual(rows[-1]["arm"], "partial")

    def test_reinjection_and_meter_drift(self):
        clean = dict(
            TEXT,
            payload=dict(TEXT["payload"], note="Avoid delegating work to the user"),
        )
        read_result("codex", [DONE], [METER, clean])
        for bad in ["~/.local/bin/delegate worker", "x" * 50000 + "\nname: delegate"]:
            with self.assertRaises(ValueError):
                read_result(
                    "codex", [DONE], [METER, TEXT, dict(debug=bad, type="debug")]
                )
        with self.assertRaises(ValueError):
            read_result(
                "codex",
                [dict(DONE, usage=dict(USAGE, cached_input_tokens=0))],
                [METER, TEXT],
            )

    def test_timeout_does_not_log_prompt(self):
        with self.assertRaises(TimeoutError) as err:
            execute(
                [sys.executable, "-c", "import time;time.sleep(5)", "private"],
                os.environ,
                self.root,
                0.05,
            )
        self.assertNotIn("private", str(err.exception))

    def test_claude_blocks_and_aggregate(self):
        usage = dict(
            input_tokens=5,
            output_tokens=12,
            cache_creation_input_tokens=99,
            cache_read_input_tokens=42,
        )
        response = dict(
            type="assistant",
            message=dict(
                id="id", role="assistant", model=MODELS["claude"][1], usage=usage
            ),
        )
        self.assertEqual(len(requests("claude", [response, response])), 1)
        end = dict(
            type="result",
            result="ok",
            is_error=False,
            usage=usage,
            modelUsage={MODELS["claude"][1]: {}},
        )
        _, meters = read_result("claude", [response, response, end], [])
        self.assertEqual(meters[0][1]["inputs"], 146)
        self.assertEqual(meters[0][1]["requests"], 1)
        self.assertEqual(meters[0][1]["first_write"], 99)

    def test_pi_branch_and_cache(self):
        rows = [dict(type="session", id="header")]
        for i, parent in enumerate([None, "0", "0"]):
            rows.append(
                dict(
                    type="message",
                    id=str(i),
                    parentId=parent,
                    message=dict(role="user", content=str(i)),
                )
            )
        filtered = prefix(dict(client="pi", cut=4), rows, "fresh", self.root)
        self.assertEqual([r["id"] for r in filtered], ["fresh", "0", "2"])
        m = dict(
            provider="fireworks",
            responseId="r",
            model=MODELS["pi"][1],
            stopReason="stop",
            content=[dict(type="text", text="ok")],
            usage=dict(input=2, output=1, cacheRead=7, cacheWrite=0, totalTokens=10),
        )
        event = dict(type="turn_end", message=m)
        self.assertEqual(read_result("pi", [event], [])[1][0][1]["inputs"], 9)
        with self.assertRaises(ValueError):
            read_result("pi", [event, event], [])

    def test_calibrated_regression(self):
        bad = self.root / "bad"
        bad.mkdir()
        cmd = [
            sys.executable,
            "-c",
            "from pathlib import Path;raise SystemExit(int(not Path('parent.jsonl').exists()))",
        ]
        self.assertEqual(
            paired_regression(cmd, bad, bad, self.root),
            dict(baseline="fail", delegated="fail", solo="pass"),
        )
        self.assertEqual(
            paired_regression(cmd, self.root, bad, self.root)["solo"], "unknown"
        )

    def test_frozen_report(self):
        def read(name):
            with (ROOT / "docs/harness-samples" / name).open() as f:
                return list(csv.DictReader(f))

        data = read("parent-replay.csv")
        grades = read("parent-quality.csv")
        result = report(data, quality=grades)
        self.assertEqual(result["complete"], 4)
        self.assertFalse(result["cases"]["books"]["complete"])
        self.assertEqual(result["by_known_quality"]["delegated"]["known"], 3)
        self.assertEqual(result["by_known_quality"]["solo"]["passed"], 3)
        self.assertAlmostEqual(
            sum(r["delegated_usd"] for r in result["cases"].values() if r["complete"]),
            0.844071718,
        )
        with self.assertRaises(ValueError):
            report(data, quality=grades + grades)
