"""Offline regression tests for historical repairs. No Podman, model, or dataset required."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import historical_suite as hs
import swebench_bench as swe
import swebench_container_runtime as runtime


class HistoricalTests(unittest.TestCase):
    def setUp(self):
        self.x = dict(
            instance_id="sample",
            repo="pytest-dev/pytest",
            historical=True,
            fail_to_pass=["tests/a.py::test_fix"],
            pass_to_pass=["tests/a.py::test_old"],
            base_commit="a" * 40,
            patch="change",
            test_patch="tests",
            test_command="pytest",
            image="b" * 64,
        )
        self.start = hs.READY + "\n" + hs.MARKER + "\n"
        self.preserved = "PASSED tests/a.py::test_old\n"
        self.red = "FAILED tests/a.py::test_fix\n"
        self.green = "PASSED tests/a.py::test_fix\n"

    def replay(self, rc, output, change="change"):
        with patch.object(hs, "execute", return_value=(rc, output)):
            return swe.grade_patch(self.x, change, allow_empty=True)

    def test_explicit_red_and_green(self):
        red = self.replay(1, self.start + self.red + self.preserved, "")
        self.assertTrue(red["base_ok"])
        self.assertFalse(red["passed"])
        self.assertTrue(
            self.replay(0, self.start + self.green + self.preserved)["passed"]
        )
        for output in (
            self.start + self.preserved,
            self.start + self.red,
            self.start + self.green + self.preserved,
            self.start + self.red + self.preserved + self.red,
            "dependency error",
        ):
            self.assertFalse(self.replay(1, output, "")["base_ok"])

    def test_no_pass_on_partial_duplicate_or_failed_execution(self):
        ok = self.start + self.green + self.preserved
        for rc, output in [
            (0, self.green + self.preserved),
            (0, self.start + self.green),
            (0, ok + self.red),
            (0, self.start + self.preserved),
            (1, ok),
            (124, ok),
            (125, ""),
        ]:
            with self.subTest(rc=rc, output=output):
                self.assertFalse(self.replay(rc, output)["passed"])
        self.assertFalse(self.replay(0, ok, "")["passed"])
        self.assertTrue(self.replay(1, "checkout failed")["infrastructure_error"])
        self.assertFalse(
            self.replay(1, hs.READY + "\ninvalid patch")["infrastructure_error"]
        )

    def test_calibration_failure_survives_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            with (
                patch.object(
                    hs,
                    "execute",
                    side_effect=[
                        (1, "missing runner"),
                        (0, self.start + self.green + self.preserved),
                    ],
                ),
                patch("builtins.print"),
            ):
                self.assertEqual(hs.calibrate({"sample": self.x}, out, 1, 30), 1)
            self.assertEqual(
                json.loads((out / "calibration.json").read_text())["verified"], 0
            )
            self.assertIn("missing runner", (out / "sample.json").read_text())
            with self.assertRaises(FileExistsError):
                hs.calibrate({"sample": self.x}, out, 1, 30)

    def test_timeout_removes_only_grader(self):
        with (
            patch.object(
                hs.subprocess, "run", side_effect=subprocess.TimeoutExpired("podman", 1)
            ) as run,
            patch.object(runtime, "stop_trial_container") as stop,
        ):
            rc, _ = hs.execute(self.x, "", 1)
            self.assertEqual(rc, 124)
            args = run.call_args.args[0]
            self.assertIn("--network=none", args)
            self.assertIn("--pull=never", args)
            stop.assert_called_once_with(args[args.index("--name") + 1])

    def test_catalog_scope_and_fingerprint(self):
        entries = json.loads(hs.CATALOG.read_text())["tasks"]
        ids = {x["id"] for x in entries}
        self.assertEqual(len(ids), 36)
        self.assertFalse(ids.intersection(swe.ALL_9))
        self.assertEqual(len({i.rsplit("-", 1)[0] for i in ids}), 4)
        self.assertGreaterEqual(sum(bool(x.get("compatibility")) for x in entries), 3)
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            hs.load(hs.CATALOG)

    def test_checkout_and_test_selector(self):
        with self.assertRaises(ValueError):
            runtime.historical_checkout("main")
        for path in ["../other.py", "-k", "tests/evil;exit.py", "conftest.py"]:
            with self.assertRaises(ValueError):
                hs.command(dict(self.x, test_files=[path]))
        with patch.object(runtime.subprocess, "run") as run:
            runtime.start_trial_container(
                "image", "name", base_commit=self.x["base_commit"]
            )
            script = run.call_args.args[0][-1]
            self.assertLess(
                script.index(self.x["base_commit"]), script.index("rm -rf .git")
            )
            self.assertNotIn(self.x["test_patch"] + "\n", script)

    def test_no_host_execution_or_mixed_selection(self):
        with patch("sys.stderr"):
            for extra in ([], ["all9"], ["--pull", "--in-container"]):
                with self.assertRaises(SystemExit):
                    swe.main(["--tasks", "historical", *extra])

    def test_rebuild_never_converts_missing_artifacts_to_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "manifest.json").write_text(
                json.dumps(
                    dict(
                        historical=hs.fingerprints(),
                        tasks=["sample"],
                        arms=["pi-minimal"],
                        repeat=1,
                        seed=1,
                    )
                )
            )
            with self.assertRaisesRegex(ValueError, "resume"):
                swe.rebuild_run(run)
            self.assertFalse((run / "results.json").exists())

    def test_worker_sees_issue_only_and_grader_errors_remain_retryable(self):
        inst = dict(
            self.x,
            difficulty="test",
            problem_statement="User visible issue",
            test_files=["tests/test_a.py"],
            test_patch="PRIVATE TEST DIFF",
            patch="PRIVATE GOLD DIFF",
        )
        for code, output, modified, status, passed in [
            (125, "image missing", False, "error", False),
            (1, hs.READY + "\ninvalid patch", False, "completed", False),
            (0, self.start + self.green + self.preserved, True, "completed", False),
            (0, self.start + self.green + self.preserved, False, "completed", True),
        ]:
            with (
                self.subTest(code=code, modified=modified),
                tempfile.TemporaryDirectory() as tmp,
                patch.object(runtime, "start_trial_container") as start,
                patch.object(runtime, "stop_trial_container"),
                patch.object(
                    runtime,
                    "run_container_worker",
                    return_value=("answer", {}, {"tools": 1}, 0, None),
                ) as worker,
                patch.object(
                    runtime,
                    "extract_container_patch",
                    return_value=("diff", ["a.py"], modified),
                ),
                patch.object(hs, "execute", return_value=(code, output)),
            ):
                row = swe.run_trial(
                    inst,
                    None,
                    Path(tmp),
                    1,
                    "freehand-compact-both",
                    timeout=1,
                    grade_timeout=1,
                    dry_run=False,
                    effort="low",
                    model="fake",
                    in_container=True,
                )
                self.assertEqual(
                    start.call_args.kwargs["base_commit"], inst["base_commit"]
                )
                brief = worker.call_args.kwargs["brief"]
                self.assertIn(inst["problem_statement"], brief)
                self.assertNotIn("PRIVATE", brief)
                self.assertEqual((row["status"], row["passed"]), (status, passed))

    def test_pinned_image_missing(self):
        with patch.object(
            swe.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)
        ) as run:
            with self.assertRaisesRegex(RuntimeError, "image@sha256"):
                swe.ensure_image_present(
                    "fake", pinned_reference="image@sha256:example"
                )
            self.assertEqual(run.call_count, 1)

    def test_squash_preserves_tracked_ignored_fixtures_without_future_commits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*args):
                return subprocess.check_output(
                    [
                        "git",
                        "-c",
                        "user.name=bench",
                        "-c",
                        "user.email=bench@local",
                        *args,
                    ],
                    cwd=root,
                    text=True,
                ).strip()

            git("init", "-q")
            (root / ".gitignore").write_text("*.egg\n")
            (root / "fixture.egg").write_text("tracked fixture")
            git("add", "-f", ".gitignore", "fixture.egg")
            git("commit", "-qm", "original")
            commit = git("rev-parse", "HEAD")
            tree = git("rev-parse", "HEAD^{tree}")
            (root / "future.py").write_text("future")
            git("add", "future.py")
            git("commit", "-qm", "future")
            script = runtime.historical_checkout(commit).replace("cd /testbed\n", "", 1)
            subprocess.run(["/bin/bash", "-ec", script], cwd=root, check=True)
            self.assertEqual(git("rev-parse", "HEAD^{tree}"), tree)
            self.assertEqual(git("rev-list", "--all", "--count"), "1")
            self.assertEqual(git("status", "--porcelain"), "")
            self.assertFalse((root / "future.py").exists())
