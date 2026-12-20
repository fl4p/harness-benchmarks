import os
import pty
import re
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ANSI_RE = re.compile(r"\x1b\[([0-9;]*)m")
RESET_PARTS = {"", "0", "00", "39", "49"}


def _color_signature(line):
    signature = []
    for code in ANSI_RE.findall(line):
        parts = [part for part in code.split(";") if part]
        if not parts:
            continue
        if all(part in RESET_PARTS for part in parts):
            continue
        signature.append(code)
    return tuple(signature)


def _find_line(output, token):
    for line in output.splitlines():
        if token in ANSI_RE.sub("", line):
            return line
    raise AssertionError("missing %r in build output:\n%s" % (token, output))


def _run_sphinx(args, cwd):
    master, slave = pty.openpty()
    os.set_blocking(master, False)
    env = os.environ.copy()
    env.pop("NO_COLOR", None)
    env["TERM"] = "xterm-256color"
    proc = subprocess.Popen(
        args,
        cwd=str(cwd),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=slave,
        stderr=slave,
        close_fds=True,
    )
    os.close(slave)
    chunks = []
    deadline = time.monotonic() + 60.0
    try:
        while True:
            if time.monotonic() > deadline:
                proc.kill()
                raise AssertionError("sphinx build timed out")
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    data = os.read(master, 4096)
                except BlockingIOError:
                    data = None
                except OSError:
                    break
                if data == b"":
                    break
                if data:
                    chunks.append(data)
            if proc.poll() is not None:
                while True:
                    try:
                        data = os.read(master, 4096)
                    except (BlockingIOError, OSError):
                        break
                    if not data:
                        break
                    chunks.append(data)
                break
        proc.wait(timeout=10)
    finally:
        try:
            os.close(master)
        except OSError:
            pass
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    return b"".join(chunks).decode("utf-8", "replace")


def main():
    conf_source = """project = 'warning-color-9982'

from sphinx.util import logging

_logger = logging.getLogger('sphinx.test.warning_color_9982')


def setup(app):
    def emit_sentinel(app):
        _logger.error('SENTINEL_ERROR_9982')

    app.connect('builder-inited', emit_sentinel)
"""
    index_source = """Warning Color Test
==================

----

Some text after the transition.

.. image:: missing-image-9982.png
"""

    with tempfile.TemporaryDirectory(prefix="sphinx9982_", dir="/tmp") as tmp:
        root = Path(tmp)
        srcdir = root / "src"
        outdir = root / "out"
        srcdir.mkdir()
        outdir.mkdir()
        (srcdir / "conf.py").write_text(conf_source, encoding="utf-8")
        (srcdir / "index.rst").write_text(index_source, encoding="utf-8")

        command = [
            sys.executable,
            "-m",
            "sphinx",
            "-b",
            "html",
            "-E",
            "-a",
            str(srcdir),
            str(outdir),
        ]
        output = _run_sphinx(command, root)

        image_line = _find_line(output, "image file not readable")
        transition_line = _find_line(output, "transition")
        error_line = _find_line(output, "SENTINEL_ERROR_9982")

        image_color = _color_signature(image_line)
        transition_color = _color_signature(transition_line)
        error_color = _color_signature(error_line)

        assert image_color, "image warning has no color: %r" % image_line
        assert transition_color, "transition warning has no color: %r" % transition_line
        assert image_color == transition_color, (
            "warnings use different colors: image=%r transition=%r\n%s"
            % (image_color, transition_color, output)
        )
        assert error_color, "error line has no color: %r" % error_line
        assert image_color != error_color, (
            "warning color matches error color: warning=%r error=%r\n%s"
            % (image_color, error_color, output)
        )

    print("ACCEPT")


if __name__ == "__main__":
    main()
