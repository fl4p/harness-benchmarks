"""Reconstruct selected dsdig regressions from immutable Git objects on macOS."""

import ast
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import re

import focused

REPO = Path.home() / "dev/pv/ee/datasheet-chart-digitizer"
VENV = REPO / ".venv"
PY = VENV / "bin/python"
PUBLIC = "tests/test_axis_calibration.py"


# Select the methods added by a commit, with explicit exclusions for corpus PDFs.
def git(*args):
    return subprocess.check_output(["git", "-C", str(REPO), *args])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def policy(d):
    runtime = PY.resolve().parents[1]
    return focused.policy(d, grading=True, deps=VENV) + (
        f'(allow file-read* (subpath "{runtime}") (subpath "{PY.readlink().parent.parent}"))\n'
        f'(allow file-read-metadata (literal "{d}"))\n'
    )


PREFIX = """import sys, pathlib
root = pathlib.Path.cwd()
sys.path[:0] = [str(root/"src"),str(root),str(root/"tests")]
import datasheet_chart_digitizer as pkg
assert pathlib.Path(pkg.__file__).resolve().is_relative_to(root/"src")
import pytest
"""
COMMON = ["-q", "--disable-warnings", "-p", "no:cacheprovider", "--tb=short"]
VISIBLE = [
    PUBLIC,
    "-k",
    "test_decade_ticks_fit_log or test_linear_ticks_stay_linear or test_mixed_sign_vds_ticks_refuse_magnitude_transform",
]
# The hidden driver runs in a fresh directory, never in the worker's tree.
DRIVER = (
    PREFIX
    + """
import json
calls = []
def pytest_runtest_logreport(report):
    if report.when == "call" or report.outcome != "passed":
        calls.append([report.nodeid, report.when, report.outcome, str(report.longrepr)[-400:] if report.failed else ""])
result = pytest.main(sys.argv[1:],plugins=[sys.modules[__name__]])
print("RESULT", json.dumps([int(result), calls]))
"""
)


def snapshot(rev):
    raw = git("archive", rev, "src", PUBLIC)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        files = {f.name: archive.extractfile(f).read() for f in archive if f.isfile()}
    files["test_public.py"] = (
        PREFIX + f"raise SystemExit(pytest.main({COMMON + VISIBLE!r}))\n"
    ).encode()
    files["check"] = (
        f"#!/bin/bash\nexport PYTEST_DISABLE_PLUGIN_AUTOLOAD=1\nexec {PY} -I -B test_public.py\n".encode()
    )
    return files


def tests(rev, selection):
    out = {"tests/__init__.py": b""}
    methods = []
    for spec in selection.split():
        name, _, pattern = spec.partition(":")
        path = "tests/test_" + name + ".py"
        text = (
            git("show", rev + ":" + path)
            .decode()
            .replace("/Users/fab/dev/", ".tmp/no-corpus/")
        )
        if name == "title_dashes":
            text = text.replace(
                "from datasheet_chart_digitizer.text_dashes import normalize_dashes", ""
            )
        out[path] = text.encode()
        if name == "grid_check_guard":
            out["tests/test_gridline_anchor.py"] = git(
                "show", rev + ":tests/test_gridline_anchor.py"
            )
        added = set(
            re.findall(
                r"^\+ *def (test_\w+)",
                git("diff", "-U0", rev + "^", rev, "--", path).decode(),
                re.M,
            )
        )
        for node in ast.walk(ast.parse(text)):
            if (
                isinstance(node, ast.FunctionDef)
                and node.name in added
                and re.search(pattern, node.name)
            ):
                methods.append(node.name)
    if not methods:
        raise ValueError((rev, selection))
    return out, methods


def write(work, files):
    for name, value in files.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        if name == "check":
            path.chmod(0o700)


def execute(files, hidden=None):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="hist-grade.") as t:
        d = Path(t).resolve()
        work = d / "work"
        tmp = work / ".tmp"
        tmp.mkdir(parents=True)
        write(work, files)
        if hidden:
            extra, names = hidden
            write(work, extra)
            opts = ["tests", "-k", " or ".join(names)]
        else:
            opts = VISIBLE
        (d / "profile").write_text(policy(d))
        cp = subprocess.run(
            [
                "sandbox-exec",
                "-f",
                str(d / "profile"),
                str(PY),
                "-I",
                "-B",
                "-c",
                DRIVER,
                *COMMON,
                *opts,
            ],
            cwd=work,
            env=dict(
                HOME=str(work),
                TMPDIR=str(tmp),
                PATH="/bin:/usr/bin:/opt/homebrew/bin",
                PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                OPENBLAS_NUM_THREADS="1",
            ),
            capture_output=True,
            text=True,
            timeout=45,
        )
        if cp.returncode or "RESULT " not in cp.stdout:
            raise RuntimeError((cp.stdout[-450:], cp.stderr[-600:]))
        rc, results = json.loads(cp.stdout.rsplit("RESULT ", 1)[1])
        if (
            rc not in (0, 1)
            or not results
            or any(s[1] != "call" or s[2] not in ("passed", "failed") for s in results)
        ):
            raise RuntimeError(cp.stdout[-700:])
        if hidden and {r[0].split("::")[-1].split("[")[0] for r in results} != set(
            names
        ):
            raise ValueError("unmatched test names")
        return results


def fingerprint(files):
    return digest(
        json.dumps({k: digest(v) for k, v in files.items()}, sort_keys=True).encode()
    )


def outcomes(calls):
    result = {}
    for node, _, status, _ in calls:
        base = node.split(" [")[0].split(" (")[0]
        if result.get(base) != "failed":
            result[base] = status
    return result


def calibrate(entry):
    name, rev, sel = entry
    before = snapshot(rev + "^")
    after = snapshot(rev)
    extra = tests(rev, sel)
    data = {}
    for label, tree in (("bad", before), ("fixed", after)):
        pub = outcomes(execute(tree))
        hidden = outcomes(execute(tree, extra))
        if (
            len(pub) != 3
            or set(pub.values()) != {"passed"}
            or ("failed" in hidden.values()) != (label == "bad")
        ):
            raise ValueError((name, label, pub, hidden))
        data[label] = dict(source=fingerprint(tree), public=pub, hidden=hidden)
    if data["bad"]["hidden"].keys() != data["fixed"]["hidden"].keys():
        raise ValueError(name)
    return dict(
        name=name,
        parent=git("rev-parse", rev + "^").decode().strip(),
        fix=git("rev-parse", rev).decode().strip(),
        tests=fingerprint(extra[0]),
        **data,
    )
