"""Small, held-out static reviews. Only the target file and its diff reach Pi."""

from dataclasses import dataclass
import io
import json
from pathlib import Path
import random
import subprocess
import tarfile
import tempfile

import patch_cases
from paired_export import check

PASEO = Path.home() / "dev/paseo"
FUGU = Path.home() / "dev/pv/fugu-mppt-firmware"
DSDIG = patch_cases.REPO


@dataclass(frozen=True)
class Case:
    repo: Path
    fix: str
    path: str
    focus: str
    base: str | None = None


CASES = {
    "forms": Case(
        PASEO,
        "15aea04c7",
        "packages/app/src/components/question-form-card-core.ts",
        "submitting question forms",
    ),
    "gitlab": Case(
        PASEO,
        "73a8d8462",
        "packages/server/src/services/gitlab-service.ts",
        "parsing the result of merge request creation",
    ),
    "links": Case(
        PASEO,
        "0d9e960d1",
        "packages/app/src/assistant-file-links/path-open.ts",
        "opening file and folder links",
        "fa70b215a8^",
    ),
    "math": Case(
        PASEO,
        "d97b51c21",
        "packages/app/src/components/markdown/math.ts",
        "preparing display math for Markdown rendering",
        "6e6ef71913^",
    ),
    "tracker": Case(
        FUGU,
        "2789fc27",
        "src/control/tracker.h",
        "tracker transitions into and out of slow mode",
        "3afc334aa^",
    ),
    "limit": Case(
        FUGU,
        "6c77eb66",
        "src/charge/charger.h",
        "pack current limiting with multiple units",
        "ca68afebb^",
    ),
    "restore": Case(
        FUGU,
        "04a33fb9",
        "src/charge/charger.h",
        "restoring partial hold after restart",
        "64b8498af^",
    ),
    "chains": Case(
        DSDIG,
        "a9e59f5",
        "src/datasheet_chart_digitizer/rdson_gate_voltage_traces.py",
        "assembling vector paths into separate traces",
        "36d5a15c^",
    ),
    "ticks": Case(
        DSDIG,
        "e21940a",
        "src/datasheet_chart_digitizer/rdson_gate_voltage_axes.py",
        "validating axis tick positions",
        "5b36717b^",
    ),
    "units": Case(
        DSDIG,
        "79c1783",
        "src/datasheet_chart_digitizer/rdson_spec_table.py",
        "parsing the test conditions on a datasheet row",
        "2dd6914f^",
    ),
}


def schedule(challenger):
    rng = random.Random(121423)
    keys = [f"{k}-{v}" for k in CASES for v in (0, 1)]
    rng.shuffle(keys)
    order = [0, 1] * len(CASES)
    rng.shuffle(order)
    jobs = []
    for key, reverse in zip(keys, order, strict=True):
        arms = ["pi-high", challenger]
        if reverse:
            arms.reverse()
        jobs.extend([key, a] for a in arms)
    return jobs


def git(c, *args):
    return subprocess.check_output(["git", "-C", c.repo, *args])


def run_probe(cmd, tmp, *, python=False):
    # Reuse the reviewer's macOS sandbox, with only the probe's own scratch
    # tree and (for Python) dsdig's virtual environment added.
    import runtime

    root = Path(tmp).resolve()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    policy = runtime.profile(root, root, root, "reviewer")
    if python:
        policy += f"(allow file-read* (subpath {json.dumps(str(DSDIG / '.venv'))}))\n"
    return subprocess.run(
        ["/usr/bin/sandbox-exec", "-p", policy, *cmd],
        cwd=root,
        env={
            "PATH": runtime.PATH,
            "HOME": str(root),
            "TMPDIR": str(root) + "/",
            "OPENBLAS_NUM_THREADS": "1",
        },
        text=True,
        capture_output=True,
        timeout=90,
    )


def verify_firmware(c, name, version, head):
    test = {
        "tracker": "tracker-window",
        "limit": "charger-term",
        "restore": "charger-cap",
    }[name]
    marker = {
        "tracker": "entries == 1 && exits == 0 && k.slowMode",
        "limit": "FAIL: load drop 3 lag: back within cap + 1 A",
        "restore": "FAIL: charge first: ref kept (230.0)",
    }[name]
    with tempfile.TemporaryDirectory() as tmp:
        for revision, path in [(head, "src"), (c.fix, "test/host-stub")]:
            with tarfile.open(
                fileobj=io.BytesIO(git(c, "archive", revision, path))
            ) as tar:
                tar.extractall(tmp, filter="data")
        cmd = [
            "clang++",
            "-std=gnu++20",
            "-fexceptions",
            "-DMOCK=1",
            "-Itest/host-stub",
            "-Itest/host-stub/arduino-shim",
            "-Isrc",
            f"test/host-stub/{test}-test.cpp",
            "-o",
            "run",
        ]
        if name != "tracker":
            cmd.append("src/conf/conf.cpp")
        subprocess.run(
            cmd,
            cwd=tmp,
            check=True,
            env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp},
            timeout=180,
        )
        result = run_probe(["./run"], tmp)
        log = result.stdout + result.stderr
        if version:
            check(
                result.returncode == 0 and ("all passed" in log or "all ok" in log),
                test,
            )
        else:
            check(
                result.returncode == (-6 if name == "tracker" else 1) and marker in log,
                test,
            )


def prepare(root):
    from fresh_probes import verify

    cases = {}
    for name, c in CASES.items():
        for fixed in (0, 1):
            key = f"{name}-{fixed}"
            repo = root / key
            head = c.fix if fixed else c.fix + "^"
            source = git(c, "show", head + ":" + c.path)
            if c.repo == FUGU:
                verify_firmware(c, name, fixed, head)
            else:
                verify(name, c, head, fixed, source)
            path = repo / c.path
            path.parent.mkdir(parents=True)
            path.write_bytes(source)
            if c.base:
                diff = git(
                    c,
                    "diff",
                    "--no-color",
                    "--no-ext-diff",
                    "--no-textconv",
                    "--no-renames",
                    "--no-prefix",
                    c.base,
                    head,
                    "--",
                    c.path,
                )
            else:
                # The local Paseo history starts after these functions were added.
                diff = git(
                    c,
                    "diff-tree",
                    "--root",
                    "--no-commit-id",
                    "-p",
                    "--no-prefix",
                    "--no-color",
                    "--no-ext-diff",
                    "--no-textconv",
                    "4b825dc642cb6eb9a060e54bf8d69288fbee4904",
                    head,
                    "--",
                    c.path,
                )
            check(diff.startswith(b"diff --git "), key)
            (repo / "change.diff").write_bytes(diff)
            cases[key] = dict(
                revision=git(c, "rev-parse", head).decode().strip(),
                base=c.base,
                sha256=patch_cases.fingerprint(repo),
                lines=len(diff.splitlines()),
            )
            print("verified", key, cases[key]["lines"], flush=True)
    return cases
