"""Acceptance check for pytest-dev/pytest#10552.

Static and class methods decorated as tests must either run with the expected
signature and parametrization, or produce an explicit collection warning
naming the method. Silently ignoring a declared test is the failure mode.

Assumption: the issue accepts either consistent support or an explicit
warning/error for unsupported classmethods, so this oracle permits either as
long as no test is silently dropped.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


EXPECTED_EXECUTIONS = {
    "test_staticmethod": ["test_staticmethod"],
    "test_staticmethod_inner": [
        "test_staticmethod_inner:1",
        "test_staticmethod_inner:2",
    ],
    "test_staticmethod_outer": [
        "test_staticmethod_outer:1",
        "test_staticmethod_outer:2",
    ],
    "test_classmethod": ["test_classmethod"],
    "test_classmethod_inner": [
        "test_classmethod_inner:1",
        "test_classmethod_inner:2",
    ],
    "test_classmethod_outer": [
        "test_classmethod_outer:1",
        "test_classmethod_outer:2",
    ],
}

TEST_SOURCE = r"""import os
import pytest


def _record(value):
    with open(os.environ["DESC_LOG"], "a", encoding="utf-8") as handle:
        handle.write(value + "\n")


class TestFoo:
    @staticmethod
    def test_staticmethod():
        _record("test_staticmethod")
        assert True

    @pytest.mark.parametrize("foo", [1, 2])
    @staticmethod
    def test_staticmethod_inner(foo):
        _record("test_staticmethod_inner:%d" % foo)
        assert foo < 3

    @staticmethod
    @pytest.mark.parametrize("foo", [1, 2])
    def test_staticmethod_outer(foo):
        _record("test_staticmethod_outer:%d" % foo)
        assert foo < 3

    @classmethod
    def test_classmethod(cls):
        _record("test_classmethod")
        assert cls is TestFoo

    @pytest.mark.parametrize("foo", [1, 2])
    @classmethod
    def test_classmethod_inner(cls, foo):
        _record("test_classmethod_inner:%d" % foo)
        assert cls is TestFoo
        assert foo < 3

    @classmethod
    @pytest.mark.parametrize("foo", [1, 2])
    def test_classmethod_outer(cls, foo):
        _record("test_classmethod_outer:%d" % foo)
        assert cls is TestFoo
        assert foo < 3
"""

CONFTEST_SOURCE = r"""import json
import os


def pytest_warning_recorded(warning_message, when, nodeid, location):
    path = os.environ.get("DESC_WARNINGS")
    if not path:
        return
    try:
        message = str(warning_message.message)
    except Exception:
        message = str(warning_message)
    category = getattr(getattr(warning_message, "category", None), "__name__", "")
    if location is None:
        location_text = ""
    elif isinstance(location, (tuple, list)):
        location_text = ":".join(str(part) for part in location)
    else:
        location_text = str(location)
    record = {
        "when": when,
        "nodeid": nodeid,
        "message": message,
        "category": category,
        "location": location_text,
    }
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
"""


def _subprocess_env(workdir, log_path, warnings_path):
    return {
        "HOME": str(workdir),
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(workdir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": "/tmp",
        "DESC_LOG": str(log_path),
        "DESC_WARNINGS": str(warnings_path),
    }


def _mentions_identifier(text, name):
    pattern = r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])"
    return re.search(pattern, text) is not None


def main():
    with tempfile.TemporaryDirectory(prefix="pytest10552-", dir="/tmp") as td:
        workdir = Path(td)
        (workdir / "test_descriptors.py").write_text(TEST_SOURCE, encoding="utf-8")
        (workdir / "conftest.py").write_text(CONFTEST_SOURCE, encoding="utf-8")

        log_path = workdir / "executed.log"
        warnings_path = workdir / "warnings.log"
        env = _subprocess_env(workdir, log_path, warnings_path)
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "test_descriptors.py",
            ],
            cwd=str(workdir),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            timeout=120,
        )
        assert proc.returncode == 0, (
            "pytest run failed\nreturncode=%r\nSTDOUT:\n%s\nSTDERR:\n%s"
            % (proc.returncode, proc.stdout, proc.stderr)
        )

        executed = (
            log_path.read_text(encoding="utf-8").splitlines()
            if log_path.exists()
            else []
        )

        warning_texts = []
        if warnings_path.exists():
            for line in warnings_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                record = json.loads(line)
                warning_texts.append(
                    " ".join(
                        str(record.get(key, ""))
                        for key in ("message", "nodeid", "location", "category")
                    )
                )

        for method, wanted_records in EXPECTED_EXECUTIONS.items():
            actual_records = sorted(
                line
                for line in executed
                if line == method or line.startswith(method + ":")
            )
            wanted = sorted(wanted_records)
            if actual_records == wanted:
                continue
            warned = any(_mentions_identifier(text, method) for text in warning_texts)
            if not actual_records and warned:
                continue
            raise AssertionError(
                "method %r was neither run with its expected parametrization %r "
                "nor explicitly warned about; executed=%r warnings=%r\n"
                "STDOUT:\n%s\nSTDERR:\n%s"
                % (
                    method,
                    wanted,
                    actual_records,
                    warning_texts,
                    proc.stdout,
                    proc.stderr,
                )
            )

    print("ACCEPT")


if __name__ == "__main__":
    main()
