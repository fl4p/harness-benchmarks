"""Acceptance check for pytest-dev/pytest#5692.

Generated JUnit XML reports must include ``hostname`` and ``timestamp``
attributes on the ``testsuite`` element.
"""

import datetime
import os
import socket
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


def _subprocess_env(workdir):
    return {
        "HOME": str(workdir),
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(workdir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": "/tmp",
    }


def _local_name(tag):
    return tag.rsplit("}", 1)[-1]


def _parse_timestamp(value):
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    return datetime.datetime.fromisoformat(text)


def _timestamp_is_recent(timestamp):
    parsed = _parse_timestamp(timestamp)
    if parsed.tzinfo is None:
        now_values = [
            datetime.datetime.now(),
            datetime.datetime.utcnow(),
        ]
    else:
        now_values = [
            datetime.datetime.now(datetime.timezone.utc),
            datetime.datetime.now().astimezone(),
        ]
    deltas = [abs((parsed - now).total_seconds()) for now in now_values]
    return min(deltas) < 600


def main():
    with tempfile.TemporaryDirectory(prefix="pytest5692-", dir="/tmp") as td:
        workdir = Path(td)
        test_path = workdir / "test_sample.py"
        test_path.write_text(
            "def test_ok():\n    assert 1 + 1 == 2\n",
            encoding="utf-8",
        )
        report_path = workdir / "report.xml"
        env = _subprocess_env(workdir)
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "--junitxml=" + str(report_path),
                "test_sample.py",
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
        assert report_path.exists(), (
            "pytest did not create the requested JUnit XML report\nSTDOUT:\n%s\nSTDERR:\n%s"
            % (proc.stdout, proc.stderr)
        )

        root = ET.parse(str(report_path)).getroot()
        suites = [
            element
            for element in root.iter()
            if _local_name(element.tag) == "testsuite"
        ]
        assert suites, "JUnit XML report contains no testsuite element"
        suite = suites[0]

        hostname = suite.get("hostname")
        timestamp = suite.get("timestamp")
        assert hostname, "testsuite element is missing the hostname attribute"
        assert timestamp, "testsuite element is missing the timestamp attribute"
        assert hostname == socket.gethostname(), (
            "unexpected hostname attribute: %r (expected %r)"
            % (hostname, socket.gethostname())
        )
        try:
            recent = _timestamp_is_recent(timestamp)
        except ValueError as exc:
            raise AssertionError(
                "timestamp attribute is not a valid ISO date-time: %r" % (timestamp,)
            ) from exc
        assert recent, "timestamp attribute is not close to the current time: %r" % (
            timestamp,
        )

    print("ACCEPT")


if __name__ == "__main__":
    main()
