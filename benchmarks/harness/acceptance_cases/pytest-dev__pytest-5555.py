"""Acceptance check for pytest-dev/pytest#5555.

``--stepwise`` must treat a strict XPASS as a test failure: stop the current
run after it and resume from that test on the next run.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path


def _subprocess_env(workdir, log_path):
    return {
        "HOME": str(workdir),
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(workdir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": "/tmp",
        "STEPWISE_LOG": str(log_path),
    }


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _run_scenario(use_marker_strict):
    with tempfile.TemporaryDirectory(prefix="pytest5555-", dir="/tmp") as td:
        workdir = Path(td)
        ini = "[pytest]\n"
        if not use_marker_strict:
            ini += "xfail_strict = true\n"
        _write(workdir / "pytest.ini", ini)

        if use_marker_strict:
            decorator = '@pytest.mark.xfail(reason="expected xpass", strict=True)'
        else:
            decorator = '@pytest.mark.xfail(reason="expected xpass")'

        test_source = (
            r"""import os
import pytest


def _record(name):
    with open(os.environ["STEPWISE_LOG"], "a", encoding="utf-8") as handle:
        handle.write(name + "\n")


def test_before():
    _record("before")


%s
def test_strict_xpass():
    _record("strict")


def test_after():
    _record("after")
"""
            % decorator
        )
        test_path = workdir / "tests" / "test_stepwise_strict.py"
        _write(test_path, test_source)

        log_path = workdir / "executed.log"
        env = _subprocess_env(workdir, log_path)

        def run_once():
            if log_path.exists():
                log_path.unlink()
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "--sw",
                    "-q",
                    "tests/test_stepwise_strict.py",
                ],
                cwd=str(workdir),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
                timeout=120,
            )
            if log_path.exists():
                executed = log_path.read_text(encoding="utf-8").splitlines()
            else:
                executed = []
            return proc, executed

        first_proc, first_executed = run_once()
        assert first_proc.returncode != 0, (
            "strict xpass should fail the first stepwise run\n"
            "STDOUT:\n%s\nSTDERR:\n%s" % (first_proc.stdout, first_proc.stderr)
        )
        assert first_executed == ["before", "strict"], (
            "stepwise should stop after a strict-xfail failure; executed %r\n"
            "STDOUT:\n%s\nSTDERR:\n%s"
            % (first_executed, first_proc.stdout, first_proc.stderr)
        )

        second_proc, second_executed = run_once()
        assert second_proc.returncode != 0, (
            "strict xpass should still fail on the resumed stepwise run\n"
            "STDOUT:\n%s\nSTDERR:\n%s" % (second_proc.stdout, second_proc.stderr)
        )
        assert second_executed == ["strict"], (
            "stepwise should resume at the previously failed strict-xfail test; "
            "executed %r\nSTDOUT:\n%s\nSTDERR:\n%s"
            % (second_executed, second_proc.stdout, second_proc.stderr)
        )


def main():
    _run_scenario(use_marker_strict=False)
    _run_scenario(use_marker_strict=True)
    print("ACCEPT")


if __name__ == "__main__":
    main()
