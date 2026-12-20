"""Public-only feedback, submission freeze, then independent full tests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import math
from pathlib import Path
import time

import adaptive_export as audit
import verify2_panel as panel
from verify2_run import (
    attempt,
    cases,
    digest,
    fingerprint,
    once,
    read,
    require,
    write_json,
)

EFFORTS = ("low", "high")


def inspect_grade(result, expected):
    got = result["outcome"]
    if result["rc"] in (124, 125, 126, 127, 137):
        require(
            got is None and math.isfinite(result["seconds"]) and result["seconds"] > 0,
            "inconsistent unavailable result",
        )
        return "unavailable"
    passed = bool(
        got
        and not got["failed"]
        and not result["rc"]
        and set(expected["passed"]) <= set(got["passed"])
    )
    observed = bool(got and (passed or set(expected["passed"]) & set(got["failed"])))
    audit.result_ok(result | dict(passed=passed, observed=observed), expected)
    return "pass" if passed else "fail" if observed else "unverified"


def check(path, i, patch, name, expected, binding, live):
    if live and not path.exists():
        start = time.monotonic()
        try:
            r = None if not patch else cases.measure(i, patch.decode(), name)
        except (OSError, UnicodeError) as error:
            r = dict(
                rc=125, outcome=None, seconds=time.monotonic() - start, tail=repr(error)
            )
        verdict = "invalid" if not patch else inspect_grade(r, expected)
        write_json(path, dict(binding=binding, name=name, result=r, state=verdict))
    x = read(path)
    require(x["binding"] == binding and x["name"] == name, "wrong check")
    require((x["result"] is None) == (not patch), "missing measurement")
    state = inspect_grade(x["result"], expected) if patch else "invalid"
    require(x["state"] == state, "changed verdict")
    seconds = x["result"]["seconds"] if patch else 0
    return dict(state=state, seconds=seconds, receipt=digest(path))


def feedback(checks, results):
    if results[0]["state"] == "invalid":
        return "The previous submission had no usable source-only change. Start from the original code and submit a complete source-only fix."
    failures = [
        name for name, r in zip(checks, results, strict=True) if r["state"] == "fail"
    ]
    if failures:
        return (
            "Revise the current implementation to fix the following failing public tests. "
            "Preserve all working behavior.\n" + "\n".join(failures)
        )
    return ""


def verified_controls(root, t, i):
    home = root / "jobs" / t
    require(fingerprint(home) == read(home / "inputs.json"), "inputs changed")
    path = root / "control" / (t + ".json")
    checks = panel.run.control(root, t, i)
    require(
        read(home / "control.json")
        == dict(
            task=t,
            checks=checks,
            receipt=digest(path),
            inputs=digest(home / "inputs.json"),
        ),
        "control changed",
    )
    if len(checks) > 1:
        decision = read(root / "depth" / (t + ".json"))
        require(
            decision["checks"] == checks
            and decision["task"] == t
            and type(decision["distinct"]) is bool
            and decision["reason"].strip(),
            "review both methods",
        )
        if not decision["distinct"]:
            checks = checks[:1]
    return home, checks, read(path)["grades"]


def submissions(root, t, i, live):
    home, checks, g = verified_controls(root, t, i)
    receipt = digest(home / "control.json")
    rows = {}
    policies = {}

    def submit(stage, n, source="", note="", initial=b""):
        folder = home / stage
        w = attempt(home, t, i, stage, note, initial, live)
        patch = (folder / "model.patch").read_bytes()
        if w["invalid"] or not patch.strip():
            patch = b""
        binding = dict(
            worker=digest(folder / "worker.json"),
            control=receipt,
            patch=w["patch"],
            source=source,
            protocol=digest(Path(__file__)),
        )
        probes = [
            check(
                folder / f"public-{j}.json",
                i,
                patch,
                name,
                g["reference2" if j else "reference"]["outcome"],
                binding,
                live,
            )
            for j, name in enumerate(checks[:n])
        ]
        rows[stage] = dict(binding=binding, probes=probes, run_id=w["stats"]["run_id"])
        return patch, probes

    for effort in EFFORTS:
        patch, probes = submit(effort, len(checks))
        policies[effort] = [effort]
        for n in reversed(range(1, len(checks) + 1)):
            if checks[0] == "existing" or (effort == "high" and len(checks) == 1):
                continue
            key = f"{effort}{n}"
            policies[key] = [effort]
            note = feedback(checks[:n], probes[:n])
            if note:
                stage = (
                    effort + "-rev-" + hashlib.sha256(note.encode()).hexdigest()[:16]
                )
                if stage not in rows:
                    submit(stage, n, rows[effort]["binding"]["worker"], note, patch)
                policies[key].append(stage)
    policies["route"] = policies["low1" if checks[0] != "existing" else "high"]
    manifest = dict(task=t, checks=checks, rows=rows, policies=policies)
    path = home / "submitted.json"
    if live:
        once(path, manifest)
    require(read(path) == manifest, "changed submissions")
    return manifest


def full(root, t, i, live):
    home, checks, g = verified_controls(root, t, i)
    manifest = submissions(root, t, i, False)
    frozen = digest(home / "submitted.json")
    out = {}
    for stage, row in manifest["rows"].items():
        folder = home / stage
        patch = (folder / "model.patch").read_bytes()
        if row["probes"][0]["state"] == "invalid":
            patch = b""
        binding = dict(submitted=frozen, **row["binding"])
        out[stage] = check(
            folder / "grade.json", i, patch, None, g["gold"]["outcome"], binding, live
        )
    return manifest, out


def ready(root, t, mode):
    home = root / "jobs" / t
    if mode == "full":
        return (home / "submitted.json").is_file()
    return all((home / e / "worker.json").is_file() for e in EFFORTS) and (
        len(read(home / "control.json")["checks"]) == 1
        or (root / "depth" / (t + ".json")).is_file()
    )


def stream(root, pool, mode, jobs, n):
    done = set()
    run = submissions if mode == "public" else full
    with ThreadPoolExecutor(jobs) as threads:
        pending = {}
        while len(done) < n:
            for t, f in list(pending.items()):
                if f.done():
                    f.result()
                    done.add(t)
                    del pending[t]
                    print(mode, len(done), t, flush=True)
            for t, i in pool.items():
                if len(pending) >= jobs or len(done) + len(pending) >= n:
                    break
                if t not in done and t not in pending and ready(root, t, mode):
                    pending[t] = threads.submit(run, root, t, i, True)
            if len(done) < n:
                time.sleep(3)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument("mode", choices=("public", "full"))
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--n", type=int, default=100)
    a = p.parse_args()
    stream(a.root, panel.pool(a.root, a.full), a.mode, a.jobs, a.n)
