"""Private copies of two real libraries and public/hidden extension checks."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time

from boundary_report import require, digest
from repair_effort import write_json
import swebench_container_runtime as rt

DATA = Path(__file__).with_suffix("")
PASEO = Path.home() / "dev/paseo"
REV = "c6a012015df2b5034d729c963e9cdb2628fb66d9"
GO = Path("/usr/local/go")
DELEGATE = Path.home() / ".local/bin/delegate"


def sources(lang):
    if lang == "go":
        return {
            name: (GO / "src/encoding/csv" / name).read_bytes()
            for name in ("reader.go", "writer.go", "reader_test.go", "writer_test.go")
        } | {"go.mod": b"module lab\n\ngo 1.23\n"}
    require(lang == "ts", "unknown extension")
    return {
        name: subprocess.check_output(
            ["git", "-C", str(PASEO), "show", REV + ":packages/app/src/utils/" + name]
        ).replace(b'from "./path"', b'from "./path.ts"')
        for name in ("path.ts", "explorer-paths.ts")
    }


def cases():
    cases = {}
    for path in sorted(DATA.glob("*/*/task.md")):
        d = path.parent
        lang = d.parent.name
        editable = (
            ["reader.go", "writer.go"]
            if lang == "go"
            else ["explorer-paths.ts", "path.ts"]
        )
        task = lang + "-" + d.name
        brief = (
            path.read_text().strip()
            + "\n\nEdit only "
            + " and ".join(editable)
            + ". Keep the existing API working."
        )
        if lang == "go":
            brief += ' Use GOCACHE="$TMPDIR/cache" GOTOOLCHAIN=local GOPROXY=off /usr/local/go/bin/go test ./... to check the package.'
        else:
            brief += " Use Node 26 with explicit .ts imports. Keep strict TypeScript compatibility."
        cases[task] = dict(lang=lang, path=d, brief=brief, editable=editable)
    require(len(cases) == 6, "missing features")
    return cases


def checkout(work, i, patch=b""):
    work.mkdir(parents=True)
    for name, value in sources(i["lang"]).items():
        (work / name).write_bytes(value)

    def git(*args, data=None):
        subprocess.run(["git", "-C", str(work), *args], check=True, input=data)

    git("init", "-q")
    git("add", ".")
    git(
        "-c",
        "user.name=Lab",
        "-c",
        "user.email=lab@localhost",
        "commit",
        "-qm",
        "start",
    )
    if patch:
        git("apply", "--whitespace=nowarn", "-", data=patch)


def measure(i, patch, phase):
    require(phase in ("public", "hidden"), "bad phase")
    start = time.monotonic()
    with tempfile.TemporaryDirectory(
        dir="/private/tmp", prefix="adaptive-grade-"
    ) as raw:
        root = Path(raw)
        work = root / "project"
        tmp = root / "scratch"
        tmp.mkdir()
        checkout(work, i, patch)
        if i["lang"] == "go":
            test = phase + "_test.go"
            cmd = "/usr/local/go/bin/go test -count=1 -v ./..."
        else:
            test = phase + ".mjs"
            cmd = "node --experimental-strip-types " + test
            if phase == "hidden":
                cmd += " && tsc --strict --noEmit --target es2022 --module nodenext --allowImportingTsExtensions explorer-paths.ts path.ts"
        (work / test).write_bytes((i["path"] / test).read_bytes())
        env = dict(
            PATH="/usr/bin:/bin:/opt/homebrew/bin:/usr/local/go/bin",
            HOME=str(tmp),
            TMPDIR=str(tmp),
            GOPROXY="off",
            GOTOOLCHAIN="local",
            GOCACHE=str(tmp / "cache"),
            GOMAXPROCS="3",
        )
        profile = rt.delegate_runtime.profile(work, work, tmp, "reviewer")
        p = subprocess.run(
            ["/usr/bin/sandbox-exec", "-p", profile, "/bin/bash", "-c", cmd],
            cwd=work,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=180,
            text=True,
            errors="replace",
        )
        output = p.stdout
        require(
            p.returncode in (0, 1, 2)
            and "Operation not permitted" not in output
            and "command not found" not in output,
            "check unavailable: " + output[-350:],
        )
        if not p.returncode and i["lang"] == "go":
            require("PASS\n" in output and "=== RUN" in output, "missing Go results")
        return dict(
            passed=p.returncode == 0,
            rc=p.returncode,
            tail=output[-1600:],
            seconds=round(time.monotonic() - start, 3),
        )


def hashes(i):
    import hashlib

    return (
        {p.name: digest(p) for p in i["path"].iterdir() if p.is_file()}
        | {
            name: hashlib.sha256(b).hexdigest()
            for name, b in sources(i["lang"]).items()
        }
        | {"runner": digest(Path(__file__))}
    )


def calibrate(root):
    root.mkdir(exist_ok=True, parents=True)
    for task, i in cases().items():
        checks = {}
        for name, patch in (
            ("base", b""),
            (
                "gold",
                "".join(json.loads((i["path"] / "solution.json").read_text())).encode(),
            ),
        ):
            for phase in ("public", "hidden"):
                res = measure(i, patch, phase)
                print(task, name, phase, res["rc"], res["seconds"], flush=True)
                require(res["passed"] == (name == "gold"), res["tail"])
                checks[name + "_" + phase] = res
        write_json(
            root / (task + ".json"), dict(task=task, hashes=hashes(i), checks=checks)
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    calibrate(p.parse_args().root)
