"""Acceptance check for pylint-dev/pylint#4703.

Imports guarded by ``typing.TYPE_CHECKING`` may be needed only for type
annotations and must not be reported as ``cyclic-import``.

Assumption: the standard ``if TYPE_CHECKING:`` guard is sufficient in both
flat-module and package layouts; both are exercised through the public pylint
CLI.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def _subprocess_env(workdir):
    return {
        "HOME": str(workdir),
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(workdir),
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": "/tmp",
    }


def _check_no_cyclic_import(workdir, targets):
    env = _subprocess_env(workdir)
    cmd = [
        sys.executable,
        "-m",
        "pylint",
        "--persistent=no",
        "--disable=all",
        "--enable=cyclic-import",
        "--output-format=json",
    ] + list(targets)
    proc = subprocess.run(
        cmd,
        cwd=str(workdir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
        timeout=120,
    )
    assert proc.returncode in (0, 8), (
        "pylint failed to analyze the temporary modules\n"
        "returncode=%r\nSTDOUT:\n%s\nSTDERR:\n%s"
        % (proc.returncode, proc.stdout, proc.stderr)
    )
    try:
        messages = json.loads(proc.stdout or "[]")
    except ValueError as exc:
        raise AssertionError(
            "pylint did not return JSON\nSTDOUT:\n%s\nSTDERR:\n%s"
            % (proc.stdout, proc.stderr)
        ) from exc
    assert isinstance(messages, list), "pylint JSON output was not a list: %r" % (
        messages,
    )
    cyclic = [
        message
        for message in messages
        if isinstance(message, dict)
        and (
            message.get("symbol") == "cyclic-import"
            or message.get("message-id") == "R0401"
        )
    ]
    assert not cyclic, (
        "a TYPE_CHECKING-only import was reported as cyclic-import: %r\nSTDERR:\n%s"
        % (cyclic, proc.stderr)
    )


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main():
    with tempfile.TemporaryDirectory(prefix="pylint4703-flat-", dir="/tmp") as td:
        workdir = Path(td)
        _write(
            workdir / "a.py",
            "from b import Helper\n\n\n"
            "class Public:\n"
            "    def accept(self, helper):\n"
            "        return helper\n",
        )
        _write(
            workdir / "b.py",
            "from typing import TYPE_CHECKING\n\n"
            "if TYPE_CHECKING:\n"
            "    from a import Public\n\n\n"
            "class Helper:\n"
            "    def build(self):\n"
            "        return Public\n",
        )
        _check_no_cyclic_import(workdir, ["a.py", "b.py"])

    with tempfile.TemporaryDirectory(prefix="pylint4703-pkg-", dir="/tmp") as td:
        workdir = Path(td)
        _write(workdir / "pkg" / "__init__.py", "")
        _write(
            workdir / "pkg" / "alpha.py",
            "from .beta import BetaHelper\n\n\n"
            "class Alpha:\n"
            "    helper_type = BetaHelper\n",
        )
        _write(
            workdir / "pkg" / "beta.py",
            "from typing import TYPE_CHECKING\n\n"
            "if TYPE_CHECKING:\n"
            "    from .alpha import Alpha\n\n\n"
            "class BetaHelper:\n"
            "    target_type = Alpha\n",
        )
        _check_no_cyclic_import(workdir, ["pkg"])

    print("ACCEPT")


if __name__ == "__main__":
    main()
