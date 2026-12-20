"""Paired documentation trial on the installed Mac launcher. No external grader."""

import argparse
import concurrent.futures
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import stat
import subprocess
import sys
import tempfile
import time

from docs_cases import CASES

HERE = Path(__file__).resolve().parent
SKILL = HERE.parents[1] / "skills/delegate"
sys.path.insert(0, str(SKILL / "scripts"))
import runtime  # noqa: E402
from routing import STANDARD  # noqa: E402

CLI = Path.home() / ".local/bin/delegate"
PY = "/usr/local/bin/python3.14"
LOCK = HERE / "docs_packages.txt"
SEED = 1214
EXEC = """import sys,json
sys.path[:0]=['vendor','.']
from solution import solve
values=json.loads(sys.stdin.read())
results=[solve(v) for v in values]
if sys.argv[1] not in sys.modules: raise RuntimeError("required library not loaded")
print(json.dumps(results,allow_nan=False))
"""


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked(cmd, **kwargs):
    return subprocess.run(
        cmd, check=True, capture_output=True, text=True, **kwargs
    ).stdout


def setup(folder, vendor):
    folder.mkdir()
    checked(["/usr/bin/git", "init", "-q"], cwd=folder)
    checked(["/bin/cp", "-cR", str(vendor), str(folder / "vendor")])
    (folder / ".gitignore").write_text("vendor/\n__pycache__/\n")


def grade(folder, name, source):
    package, _, examples = CASES[name]
    (folder / "solution.py").write_bytes(source)
    scratch = folder / "temp"
    scratch.mkdir(exist_ok=True)
    spec = runtime.profile(folder, folder, scratch, "reviewer")
    env = dict(
        PATH=runtime.PATH,
        HOME=str(scratch),
        TMPDIR=str(scratch) + "/",
        POLARS_MAX_THREADS="1",
    )
    try:
        actual = checked(
            ["/usr/bin/sandbox-exec", "-p", spec, PY, "-IB", "-c", EXEC, package],
            env=env,
            cwd=folder,
            timeout=12,
            input=json.dumps([e[0] for e in examples]),
        )
        want = json.dumps([e[1] for e in examples], sort_keys=True)
        return (
            bool(examples[1:])
            and json.dumps(json.loads(actual), sort_keys=True) == want
        )
    except (subprocess.SubprocessError, ValueError):
        return False


def brief(name):
    package, contract, examples = CASES[name]
    return f"""Implement solve(value) only in solution.py. {contract}
Use {package}. Example input/output pair: {json.dumps(examples[0])}.
Run ./smoke to check your example. ./py runs Python 3.14 with pinned packages. You can inspect local docs via help(). Prefer authoritative API references when unsure. All data is synthetic. Use /bin/bash. Keep edits scoped, no git operations. Stop after a focused check. Report the result in one line."""


def submission(folder):
    fd = os.open(folder / "solution.py", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 65536:
            raise ValueError("invalid submission")
        return f.read()


def trial(base, index, name, mode, vendor):
    folder = base / f"{index:02}-{name}-{mode}"
    setup(folder, vendor)
    package, _, examples = CASES[name]
    for script, body in {
        "py": f'export PYTHONPATH="$PWD/vendor" POLARS_MAX_THREADS=1\nexec {PY} -B "$@"',
        "smoke": f"""./py - <<'PY'
from solution import solve
import json
assert json.loads(json.dumps(solve({examples[0][0]!r})))=={examples[0][1]!r}
print('ok')
PY""",
    }.items():
        (folder / script).write_text("#!/bin/bash\nset -eu\n" + body + "\n")
        (folder / script).chmod(0o700)
    (folder / "solution.py").write_text(
        "def solve(value):\n    raise NotImplementedError\n"
    )
    task = brief(name)
    cmd = [str(CLI), "worker", "--benchmark", "--parent", "codex", "--web", mode]
    route = json.loads(checked(cmd + ["--dry-run"], cwd=folder))
    if (
        route["model"],
        route["effort"],
        route["prompt"],
        route["harness"],
        route["web"],
    ) != (STANDARD, "high", "compact-both", "freehand", mode):
        raise ValueError("unexpected route")
    print("start", index, name, mode, flush=True)
    result = subprocess.run(cmd, cwd=folder, input=task, text=True, capture_output=True)
    (base / (folder.name + ".err")).write_text(result.stderr)
    (base / (folder.name + ".out")).write_text(result.stdout)
    row = dict(
        index=index,
        case=name,
        web=mode,
        brief=hashlib.sha256(task.encode()).hexdigest(),
        exit=result.returncode,
    )
    if result.returncode == 0:
        stats = json.loads(result.stderr.splitlines()[-1])
        for key in (
            "run_id",
            "seconds",
            "requests",
            "metered",
            "tools",
            "web_calls",
            "web_search",
            "web_fetch",
            "web_errors",
            "web_seconds",
            "input",
            "cached",
            "output",
            "reasoning",
            "estimated_usd",
        ):
            row[key] = stats[key]
        try:
            source = submission(folder)
        except (
            ValueError,
            FileNotFoundError,
            IsADirectoryError,
            PermissionError,
        ) as err:
            row.update(outcome="failed", submission_error=type(err).__name__)
        except OSError as err:
            import errno

            if err.errno != errno.ELOOP:
                raise
            row.update(outcome="failed", submission_error="symlink")
        else:
            row["sha256"] = hashlib.sha256(source).hexdigest()
            with tempfile.TemporaryDirectory(dir="/private/tmp") as tmp:
                clean = Path(tmp) / "grade"
                setup(clean, vendor)
                passed = grade(clean, name, source)
            row["outcome"] = "passed" if passed else "failed"
        checked([str(CLI), "outcome", row["run_id"], row["outcome"]])
    else:
        row["outcome"] = "unverified"
    (base / (folder.name + ".json")).write_text(json.dumps(row))
    print(
        "finish",
        index,
        name,
        mode,
        row["outcome"],
        row.get("seconds"),
        row.get("web_calls"),
        flush=True,
    )
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--jobs", type=int, default=3, choices=(1, 2, 3))
    parser.add_argument(
        "--reverse",
        action="store_true",
        help="Reverse both the task order and each pair",
    )
    args = parser.parse_args()
    base = args.out.resolve()
    base.mkdir(mode=0o700, parents=True, exist_ok=False)
    vendor = base / "vendor"
    checked(
        [
            "uv",
            "pip",
            "install",
            "--python",
            PY,
            "--only-binary=:all:",
            "--target",
            str(vendor),
            "-r",
            str(LOCK),
        ]
    )
    rng = random.Random(SEED)
    names = list(CASES)
    rng.shuffle(names)
    order = [
        (i, n, ("docs", "offline")[(i // 2 + i) % 2])
        for i, n in enumerate([k for k in names for _ in range(2)])
    ]
    if args.reverse:
        order = [(i, n, mode) for i, (_, n, mode) in enumerate(reversed(order))]
    sources = [Path(__file__), HERE / "docs_cases.py", LOCK] + [
        p
        for d in ["scripts", "assets"]
        for p in (SKILL / d).iterdir()
        if p.is_file() and not p.name.startswith("test")
    ]
    manifest = dict(
        seed=SEED,
        order=order,
        jobs=args.jobs,
        python=checked([PY, "-V"]).strip(),
        hashes={str(p.relative_to(HERE.parents[1])): sha(p) for p in sources},
    )
    (base / "manifest.json").write_text(json.dumps(manifest, indent=2))
    clean = base / "calibration"
    setup(clean, vendor)
    for name in CASES:
        if grade(
            clean,
            name,
            f"import {CASES[name][0]}\ndef solve(value): return None\n".encode(),
        ):
            raise ValueError("bad submission passed")
    probe = EXEC.replace(
        "from solution import solve",
        "import attrs,packaging.utils,msgspec,polars,more_itertools,pydantic; solve=lambda x:x",
    )
    scratch = clean / "temp"
    checked(
        [
            "/usr/bin/sandbox-exec",
            "-p",
            runtime.profile(clean, clean, scratch, "reviewer"),
            PY,
            "-IB",
            "-c",
            probe,
            "attrs",
        ],
        env={"PATH": runtime.PATH, "HOME": str(scratch), "POLARS_MAX_THREADS": "1"},
        cwd=clean,
        input="[1]",
    )
    start = time.monotonic()

    def pair(chunk):
        return [trial(base, *spec, vendor) for spec in chunk]

    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        rows = [
            row
            for block in pool.map(
                pair, [order[i : i + 2] for i in range(0, len(order), 2)]
            )
            for row in block
        ]
    manifest.update(
        wall=round(time.monotonic() - start, 2),
        unchanged=all(
            sha(HERE.parents[1] / p) == v for p, v in manifest["hashes"].items()
        ),
    )
    (base / "manifest.json").write_text(json.dumps(manifest, indent=2))
    with (base / "results.csv").open("w") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for row in rows for k in row)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
