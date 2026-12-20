"""Acceptance check for pytest-dev/pytest#8250.

With ``--capture=no``, replacing ``sys.stderr`` with a file-like wrapper whose
``fileno()`` returns -1 (like Twisted's logger stream) must not make pytest's
faulthandler plugin fail during unconfigure.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path


WRAPPER_SOURCE = r"""class BrokenFdStderr:
    def __init__(self, wrapped):
        self._wrapped = wrapped

    def write(self, text):
        return self._wrapped.write(text)

    def flush(self):
        return self._wrapped.flush()

    def isatty(self):
        return False

    def fileno(self):
        return -1

    def __getattr__(self, name):
        return getattr(self._wrapped, name)
"""


def _subprocess_env(workdir, marker_path):
    return {
        "HOME": str(workdir),
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(workdir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": "/tmp",
        "FD_MARKER": str(marker_path),
    }


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _run_scenario(kind):
    with tempfile.TemporaryDirectory(prefix="pytest8250-", dir="/tmp") as td:
        workdir = Path(td)
        marker_path = workdir / "marker.txt"

        if kind == "in_test":
            test_source = (
                "import os\n"
                "import sys\n\n\n"
                + WRAPPER_SOURCE
                + "\n\ndef test_replaces_stderr():\n"
                "    sys.stderr = BrokenFdStderr(sys.stderr)\n"
                '    with open(os.environ["FD_MARKER"], "a", encoding="utf-8") as handle:\n'
                '        handle.write("ran\\n")\n'
            )
            _write(workdir / "test_faulthandler_stderr.py", test_source)
        else:
            conftest_source = (
                "import sys\n"
                "import pytest\n\n\n"
                + WRAPPER_SOURCE
                + "\n\n@pytest.fixture(autouse=True)\n"
                "def install_broken_stderr():\n"
                "    yield\n"
                "    sys.stderr = BrokenFdStderr(sys.stderr)\n"
            )
            _write(workdir / "conftest.py", conftest_source)
            test_source = (
                "import os\n\n\n"
                "def test_runs_before_broken_stderr_is_installed():\n"
                '    with open(os.environ["FD_MARKER"], "a", encoding="utf-8") as handle:\n'
                '        handle.write("ran\\n")\n'
            )
            _write(workdir / "test_faulthandler_stderr.py", test_source)

        env = _subprocess_env(workdir, marker_path)
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "--capture=no",
                "-q",
                "test_faulthandler_stderr.py",
            ],
            cwd=str(workdir),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
            timeout=120,
        )
        assert proc.returncode == 0, (
            "pytest failed while unconfiguring faulthandler with a -1 stderr fd (%s)\n"
            "returncode=%r\nSTDOUT:\n%s\nSTDERR:\n%s"
            % (kind, proc.returncode, proc.stdout, proc.stderr)
        )
        assert marker_path.exists(), (
            "the test did not execute (%s)\nSTDOUT:\n%s\nSTDERR:\n%s"
            % (kind, proc.stdout, proc.stderr)
        )
        assert marker_path.read_text(encoding="utf-8") == "ran\n", (
            "unexpected test marker contents (%s)" % kind
        )


def main():
    _run_scenario("in_test")
    _run_scenario("fixture")
    print("ACCEPT")


if __name__ == "__main__":
    main()
