"""Offline tests for the native dsdig verification CLI."""

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import verify2_native as native
from revision_cases import repair

FAKE_DELEGATE = r"""import json, os, sys
from pathlib import Path
cfg = json.loads(Path(os.environ["FAKE_DELEGATE_CONFIG"]).read_text())
log = Path(os.environ["FAKE_DELEGATE_LOG"])
argv = sys.argv[1:]
if argv and argv[0] == "memory":
    with log.open("a") as f:
        f.write(json.dumps({"argv": argv, "cwd": str(Path.cwd())}) + "\n")
    print(json.dumps(cfg.get("shortlist", {"sources": [], "searched": 0, "issues": [], "candidates": []})))
    sys.exit(0)
work = Path.cwd()
src = work / "src/x.py"
with log.open("a") as f:
    f.write(json.dumps({"argv": argv, "cwd": str(work), "before": src.read_text()}) + "\n")
def val(flag, default=None):
    return argv[argv.index(flag) + 1] if flag in argv else default
effort = val("--effort")
repair = "--repair-check" in argv
route = {
    "harness": "freehand",
    "model": cfg["model"],
    "role": "worker",
    "prompt": "compact-both",
    "web": "offline",
    "provider": "fireworks",
    "effort": effort,
    "parent": {"parent_harness": "codex"},
    "root": str(work.resolve()),
}
if repair:
    route["repair_check"] = val("--repair-check")
    route["repair_effort"] = val("--repair-effort")
print(json.dumps(route), file=sys.stderr)
src.write_text(cfg.get("source", "value=1\n"))
def receipt(run_id, inp, cached, out):
    est = round(((inp - cached) * 0.15 + cached * 0.003 + out * 0.60) / 1e6, 9)
    return {
        "run_id": run_id,
        "reported_model": cfg["model"],
        "system_sha256": cfg["sha"],
        "seconds": 1.25,
        "tools": 2,
        "requests": 2,
        "metered": 2,
        "input": inp,
        "cached": cached,
        "output": out,
        "reasoning": 10,
        "web_calls": 0,
        "estimated_usd": est,
    }
mode = cfg.get("mode", "ok")
if repair:
    if mode == "repair_fail":
        print(json.dumps(receipt("a" * 12, 1000, 100, 100)), file=sys.stderr)
        print(json.dumps(receipt("b" * 12, 1200, 100, 120)), file=sys.stderr)
        print(json.dumps({"run_id": "b" * 12, "public_pass": False, "public_tests": 1}), file=sys.stderr)
        print("FAILED public tests", file=sys.stderr)
        sys.exit(1)
    if cfg.get("revision", False):
        print(json.dumps(receipt("a" * 12, 1000, 100, 100)), file=sys.stderr)
        if cfg.get("duplicate"):
            print(json.dumps(receipt("a" * 12, 1000, 100, 100)), file=sys.stderr)
        print(json.dumps(receipt("b" * 12, 1200, 100, 120)), file=sys.stderr)
        final_rid = "b" * 12
    else:
        print(json.dumps(receipt("c" * 12, 900, 90, 80)), file=sys.stderr)
        final_rid = "c" * 12
    print(json.dumps({"run_id": final_rid, "public_pass": True, "public_tests": 1}), file=sys.stderr)
    print("done", file=sys.stdout)
    sys.exit(0)
if mode == "incomplete":
    print(json.dumps({
        "run_id": "d" * 12,
        "reported_model": cfg["model"],
        "system_sha256": cfg["sha"],
        "seconds": 1.0,
        "requests": 2,
        "metered": 1,
        "estimated_usd": None,
    }), file=sys.stderr)
    sys.exit(0)
print(json.dumps(receipt("d" * 12, 800, 80, 70)), file=sys.stderr)
print("done", file=sys.stdout)
sys.exit(0)
"""


def synthetic_fixture(key):
    brief = f"Fix the synthetic value in {key}."
    starter = {
        "src/x.py": b"value=0\n",
        "tests/__init__.py": b"",
        native.PUBLIC: b"def test_public():\n    assert True\n",
    }
    reference = {
        **starter,
        "src/x.py": b"value=1\n",
    }
    return native.r.cases.Fixture(
        key,
        "dsdig",
        "repair",
        "rev",
        "rev",
        brief,
        starter,
        reference,
        lambda name: name.startswith("src/") and name.endswith(".py"),
        lambda files: {"hidden": files.get("src/x.py") == b"value=1\n"},
        "synthetic-tests",
    )


def price(inp, cached, out):
    return round(((inp - cached) * 0.15 + cached * 0.003 + out * 0.60) / 1e6, 9)


def fake_public(work, f, meta, python_path):
    path = work / "src/x.py"
    try:
        value = path.read_text()
    except OSError as exc:
        return {"passed": False, "error": str(exc)}
    passed = value in ("value=1\n", "value=partial\n")
    return {
        "passed": passed,
        "failure": None if passed else "FAILED test_public.py",
        "count": 1,
        "suite": meta["suite"],
    }


def fake_calibrate(base, key):
    f = synthetic_fixture(key)
    meta = {
        "starter": native.h.fingerprint(f.starter),
        "tests": f.tests,
        "brief": f.brief,
        "good": f.evaluate(f.reference),
        "bad": f.evaluate(f.starter),
        "suite": "synthetic-suite",
    }
    native.r.validate(f, meta)
    native.save(base / (key + ".fresh"), meta)


class Native(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=native.PRIVATE_ROOT)
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        os.chmod(self.base, 0o700)
        self.fake_py = self.base / "fake_delegate.py"
        self.fake_py.write_text(FAKE_DELEGATE)
        self.wrapper = self.base / "delegate"
        self.wrapper.write_text(
            "#!/bin/bash\nexec "
            + shlex.quote(sys.executable)
            + " "
            + shlex.quote(str(self.fake_py))
            + ' "$@"\n'
        )
        self.wrapper.chmod(0o755)
        self.cfg_path = self.base / "fake_config.json"
        self.log_path = self.base / "fake_log.jsonl"
        self.python_path = self.base / "python"
        self.python_path.write_text("#!/bin/sh\n")
        self.python_path.chmod(0o755)
        env = patch.dict(
            os.environ,
            {
                "FAKE_DELEGATE_CONFIG": str(self.cfg_path),
                "FAKE_DELEGATE_LOG": str(self.log_path),
            },
        )
        env.start()
        self.addCleanup(env.stop)
        fx = patch.object(native.cases, "fixture", side_effect=synthetic_fixture)
        fx.start()
        self.addCleanup(fx.stop)
        cal = patch.object(native.cases, "calibrate", side_effect=fake_calibrate)
        cal.start()
        self.addCleanup(cal.stop)
        delg = patch.object(native, "DELEGATE", self.wrapper)
        delg.start()
        self.addCleanup(delg.stop)
        pub = patch.object(native, "public_check", side_effect=fake_public)
        pub.start()
        self.addCleanup(pub.stop)
        self.config()

    def config(self, **updates):
        cfg = {
            "model": native.r.previous.MODEL,
            "sha": native.SYSTEM_SHA256,
            "source": "value=1\n",
            "mode": "ok",
            "revision": False,
        }
        cfg.update(updates)
        self.cfg_path.write_text(json.dumps(cfg))

    def log(self):
        if not self.log_path.exists():
            return []
        return [json.loads(line) for line in self.log_path.read_text().splitlines()]

    def prepare_key(self, key="decade"):
        return native.prepare_one(self.base, key)

    def test_tasks_schedule_and_private_base(self):
        self.assertEqual(
            native.TASKS,
            (
                "decade",
                "table",
                "ink",
                "model",
                "floor",
                "overlay",
                "endpoints",
                "rectangles",
            ),
        )
        jobs = native.schedule(native.TASKS, native.ARMS, native.SEED)
        self.assertEqual(jobs, native.schedule(native.TASKS, native.ARMS, native.SEED))
        self.assertCountEqual(jobs, [(k, a) for k in native.TASKS for a in native.ARMS])
        self.assertNotEqual(jobs, native.schedule(native.TASKS, native.ARMS, 7))
        with self.assertRaises(ValueError):
            native.select_tasks(["decade", "decade"])
        with self.assertRaises(ValueError):
            native.private_base("relative/path")
        with self.assertRaises(ValueError):
            native.private_base("/Users/fab/dev/vibe/scratch")

    def test_prepare_task_files_project_and_shortlist(self):
        self.config(
            shortlist={
                "sources": ["src/x.py"],
                "searched": 1,
                "issues": [],
                "candidates": [{"path": "src/x.py"}],
            }
        )
        manifest = native.prepare(self.base, ["decade", "table"])
        self.assertEqual(len(manifest["prepared"]), 2)
        self.assertEqual(manifest["public"], "tests/test_public.py")
        for key in ("decade", "table"):
            prep = self.base / "prepare" / key
            self.assertTrue((prep / "brief.md").is_file())
            self.assertTrue((prep / "assigned.md").is_file())
            shortlist = json.loads((prep / "shortlist.json").read_text())
            self.assertEqual(len(shortlist["candidates"]), 1)
            record = json.loads((prep / "prepare.json").read_text())
            self.assertEqual(record["project"], str(self.base / "projects" / key))
            project = self.base / "projects" / key
            self.assertTrue((project / ".git").is_dir())
            status = subprocess.run(
                [native.GIT, "status", "--porcelain"],
                cwd=project,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(status.stdout, "")
        memory_calls = [e for e in self.log() if e["argv"][0] == "memory"]
        self.assertEqual(len(memory_calls), 2)
        self.assertEqual(
            memory_calls[0]["argv"],
            [
                "memory",
                "worker",
                "--task",
                str(self.base / "prepare/decade/assigned.md"),
            ],
        )
        self.assertEqual(memory_calls[0]["cwd"], str(self.base / "projects/decade"))
        self.assertTrue((self.base / "prepare/manifest.json").is_file())

    def test_visible_and_control_prompts_match_and_commands(self):
        self.prepare_key("decade")
        f = synthetic_fixture("decade")
        brief = (self.base / "prepare/decade/brief.md").read_text()
        assigned = (self.base / "prepare/decade/assigned.md").read_text()
        self.assertEqual(brief, f.brief.strip())
        self.assertEqual(assigned, repair.assignment(brief, native.PUBLIC))
        scope = native.r.delegate.task_scope("worker", "compact-both")
        prefix = (
            f"{scope} Use /bin/bash. Work inside the repository. Use $TMPDIR for scratch. "
            "No network, commits, delegation or access to secrets."
        )
        repair_task = repair.assignment(
            (prefix + "\n\n" + brief).strip(), native.PUBLIC
        )
        control_task = (prefix + "\n\n" + assigned).strip()
        self.assertEqual(repair_task, control_task)

        mem = self.base / "memory/decade.md"
        mem.parent.mkdir(parents=True, exist_ok=True)
        mem.write_text("selected excerpt\n")
        py = str(self.python_path)
        payload = native.memory_record(self.base, "decade")
        high_repair = native.delegate_command(
            self.base, "decade", "high-repair", py, payload
        )
        low_repair = native.delegate_command(self.base, "decade", "low-repair", py)
        control = native.delegate_command(
            self.base, "decade", "high-control", py, payload
        )
        base_flags = [
            str(self.wrapper),
            "worker",
            "--parent",
            "codex",
            "--benchmark",
            "--web",
            "offline",
            "--worker-kind",
            "localized",
            "--memory-mode",
            "hybrid",
        ]
        for cmd in (high_repair, low_repair, control):
            self.assertEqual(cmd[:11], base_flags)
        for cmd in (high_repair, control):
            self.assertEqual(cmd[11:13], ["--memory", str(mem)])
        self.assertIn("--repair-check", high_repair)
        self.assertEqual(
            high_repair[high_repair.index("--repair-check") + 1], "tests/test_public.py"
        )
        self.assertEqual(high_repair[high_repair.index("--repair-effort") + 1], "high")
        self.assertEqual(high_repair[high_repair.index("--effort") + 1], "high")
        self.assertEqual(low_repair[low_repair.index("--effort") + 1], "low")
        self.assertNotIn("--repair-check", control)
        self.assertNotIn("--repair-effort", control)
        self.assertEqual(control[control.index("--effort") + 1], "high")
        self.assertTrue(control[control.index("--task") + 1].endswith("assigned.md"))
        self.assertTrue(
            high_repair[high_repair.index("--task") + 1].endswith("brief.md")
        )
        no_mem = native.delegate_command(self.base, "decade", "high-control", py)
        self.assertNotIn("--memory", no_mem)
        inside = self.base / "runs/decade/high-control/work/python"
        inside.parent.mkdir(parents=True)
        inside.write_text("#!/bin/sh\n")
        inside.chmod(0o755)
        with self.assertRaises(ValueError):
            native.validate_python(str(inside), inside.parent)
        native.validate_python(py, inside.parent)

    def test_repair_trial_metering_revision_and_duplicate_receipts(self):
        self.prepare_key("decade")
        self.config(revision=True, duplicate=True)
        row = native.trial(self.base, "decade", "low-repair", str(self.python_path))
        self.assertTrue(row["complete"])
        self.assertTrue(row["verified"])
        self.assertFalse(row["false_accept"])
        self.assertEqual(row["public_pass"], True)
        self.assertEqual(row["hidden_pass"], True)
        self.assertEqual(row["receipt_count"], 2)
        self.assertTrue(row["revision"])
        self.assertEqual(row["duplicate_receipt_lines"], 1)
        self.assertEqual([a["run_id"] for a in row["attempts"]], ["a" * 12, "b" * 12])
        self.assertEqual(
            [a["attempt_effort"] for a in row["attempts"]], ["low", "high"]
        )
        self.assertEqual([a["retry_of"] for a in row["attempts"]], [None, "a" * 12])
        expected_cost = round(price(1000, 100, 100) + price(1200, 100, 120), 9)
        self.assertEqual(row["estimated_usd"], expected_cost)
        self.assertEqual(row["worker_seconds"], 2.5)
        self.assertEqual(row["grade_reason"], "tested")
        self.assertEqual(row["changed"], ["src/x.py"])
        for name in (
            "launch.json",
            "grade.json",
            "public.json",
            "stdout.txt",
            "stderr.txt",
            "result.json",
        ):
            self.assertTrue((self.base / "runs/decade/low-repair" / name).is_file())
        launch = json.loads(
            (self.base / "runs/decade/low-repair/launch.json").read_text()
        )
        self.assertEqual(launch["effort"], "low")
        self.assertIn("--repair-check", launch["command"])
        workers = [e for e in self.log() if e["argv"][0] == "worker"]
        self.assertEqual(len(workers), 1)
        self.assertEqual(workers[0]["before"], "value=0\n")

    def test_control_false_accept_and_repair_public_failure(self):
        self.prepare_key("table")
        self.config(source="value=partial\n")
        row = native.trial(self.base, "table", "high-control", str(self.python_path))
        self.assertTrue(row["complete"])
        self.assertFalse(row["verified"])
        self.assertTrue(row["public_pass"])
        self.assertFalse(row["hidden_pass"])
        self.assertTrue(row["false_accept"])
        self.assertEqual(row["estimated_usd"], price(800, 80, 70))
        self.assertEqual(row["attempts"][0]["attempt_effort"], "high")
        self.assertIsNone(row["attempts"][0]["retry_of"])
        self.assertIsNone(row["final"])
        self.assertEqual(row["grade_reason"], "tested")
        launch = json.loads(
            (self.base / "runs/table/high-control/launch.json").read_text()
        )
        self.assertNotIn("--repair-check", launch["command"])
        self.assertNotIn("--repair-effort", launch["command"])
        self.assertTrue(
            launch["command"][launch["command"].index("--task") + 1].endswith(
                "assigned.md"
            )
        )

        self.prepare_key("model")
        self.config(mode="repair_fail", revision=True, source="value=0\n")
        failed = native.trial(self.base, "model", "high-repair", str(self.python_path))
        self.assertTrue(failed["complete"])
        self.assertFalse(failed["public_pass"])
        self.assertFalse(failed["hidden_pass"])
        self.assertFalse(failed["verified"])
        self.assertEqual(failed["returncode"], 1)
        self.assertEqual(failed["receipt_count"], 2)
        self.assertIs(failed["final"]["public_pass"], False)
        self.assertEqual(failed["grade_reason"], "unchanged")

    def test_incomplete_receipt_blocks_resampling(self):
        self.prepare_key("floor")
        self.config(mode="incomplete")
        row = native.trial(self.base, "floor", "high-control", str(self.python_path))
        self.assertFalse(row["complete"])
        self.assertEqual(row["status"], "incomplete")
        self.assertIn("metering", row["error"])
        out = self.base / "runs/floor/high-control"
        self.assertIsNone(native.complete_result(out, "floor", "high-control"))
        partial = native.build_results(self.base, ["floor", "table"], ["high-control"])
        self.assertFalse(partial["study_complete"])
        self.assertEqual(partial["summary"]["complete_attempts"], 0)
        self.assertEqual(partial["summary"]["incomplete_attempts"], 2)
        statuses = {(e["task"], e["status"]) for e in partial["incomplete"]}
        self.assertEqual(statuses, {("floor", "incomplete"), ("table", "missing")})

        self.config(source="value=1\n")
        before = len(self.log())
        with self.assertRaisesRegex(ValueError, "No relaunch"):
            native.trial(self.base, "floor", "high-control", str(self.python_path))
        self.assertEqual(len(self.log()), before)
        self.assertTrue((out / "stderr.txt").is_file())

    def test_changed_evidence_is_incomplete(self):
        self.prepare_key("floor")
        self.config(source="value=1\n")
        native.trial(self.base, "floor", "high-control", str(self.python_path))
        out = self.base / "runs/floor/high-control"
        self.assertIsNotNone(native.complete_result(out, "floor", "high-control"))
        for name in (
            "stderr.txt",
            "grade.json",
            "public.json",
            "launch.json",
            "process.json",
        ):
            path = out / name
            original = path.read_bytes()
            path.write_bytes(b"{}")
            self.assertIsNone(
                native.complete_result(out, "floor", "high-control"), name
            )
            path.write_bytes(original)
        (out / "launch.json").unlink()
        self.assertFalse(
            native.build_results(self.base, ["floor"], ["high-control"])[
                "study_complete"
            ]
        )

    def test_unavailable_evidence_and_cli_disagreement(self):
        v = native.verdicts(
            {"passed": False, "error": "timeout"},
            {"passed": False, "reason": "unverified"},
            {"public_pass": True},
        )
        self.assertTrue(v["unresolved"])
        self.assertFalse(v["false_accept"])
        self.assertFalse(v["verified"])
        v = native.verdicts({"passed": False}, {"passed": True}, {"public_pass": True})
        self.assertTrue(v["disagreement"] and v["false_accept"])
        self.assertFalse(v["verified"])

    def test_dry_run_plans_without_worker_launch_and_report_cli(self):
        native.main(["prepare", str(self.base), "--task", "decade"])
        worker_before = len([e for e in self.log() if e["argv"][0] == "worker"])
        native.main(
            [
                "run",
                str(self.base),
                "--task",
                "decade",
                "--arm",
                "high-control",
                "--python",
                str(self.python_path),
            ]
        )
        worker_after = len([e for e in self.log() if e["argv"][0] == "worker"])
        self.assertEqual(worker_before, worker_after)
        self.assertEqual(worker_before, 0)
        data = native.write_results(self.base, ["decade"], ["high-control"])
        self.assertFalse(data["study_complete"])
        self.assertTrue((self.base / "results.json").is_file())


if __name__ == "__main__":
    unittest.main()
