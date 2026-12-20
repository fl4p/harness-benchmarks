"""Paired initial workers with one targeted revision. Never route on a held-out grade."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import random

import adaptive_controls as controls
import adaptive_features as features
import adaptive_memory as notes
import adaptive_worker as worker
from boundary_report import digest, read, require
import repair_effort as repair
import swebench_container_runtime as rt

write = repair.write_json
SEED = 191227


def design(tasks):
    """Fixed order within consecutive blocks. No rebalancing based on results."""
    schedule = []
    rng = random.Random(SEED)
    for n in range(0, len(tasks), 4):
        group = tasks[n : n + 4]
        first = (["high", "low"] * 2)[: len(group)]
        rng.shuffle(first)
        schedule.extend((t, e) for t, e in zip(group, first))
        schedule.extend(
            (t, "low" if e == "high" else "high") for t, e in zip(group, first)
        )
    return schedule


def inputs(root):
    paths = [
        Path(__file__),
        Path(worker.__file__),
        Path(notes.__file__),
        Path(features.__file__),
        Path(repair.__file__),
        rt.routing.ASSETS / "compact-both.md",
        root / "selection/memory.json",
        *(
            rt.DELEGATE_SCRIPTS / (n + ".py")
            for n in (
                "memory",
                "routing",
                "runtime",
                "telemetry",
                "delegate",
                "freehand_client",
            )
        ),
    ]
    return controls.fingerprint() | {p.name: digest(p) for p in paths}


def calibration(root, task, i):
    ext = "lang" in i
    path = root / ("feature-cal-final" if ext else "control") / (task + ".json")
    x = read(path)
    require(x["task"] == task, "wrong control")
    if ext:
        require(
            x["hashes"] == features.hashes(i)
            and set(x["checks"])
            == {"base_public", "base_hidden", "gold_public", "gold_hidden"}
            and all(
                r["passed"] == (r["rc"] == 0) == k.startswith("gold")
                for k, r in x["checks"].items()
            ),
            "feature controls",
        )
        return "example", digest(path)
    require(
        x["inputs"] == controls.fingerprint()
        and x["image"] == i["image"]
        and x["commit"] == i["base_commit"],
        "wrong control inputs",
    )
    d = x["grades"]
    b = d["base"]["outcome"]
    g = d.get("gold", {}).get("outcome")
    name = controls.qualify(b, g)
    if not controls.verified_public(
        name,
        b,
        d.get("probe", {}).get("outcome"),
        d.get("reference", {}).get("outcome"),
    ):
        name = None
    require(name == x["public"], "inconsistent calibration")
    return name, digest(path)


def panel(root, mode, limit=100):
    if mode == "features":
        candidates = features.cases()
        order = sorted(candidates)
        random.Random(SEED).shuffle(order)
        candidates = {t: candidates[t] for t in order}
        limit = 6
    else:
        candidates = controls.candidates()
    tasks = {}
    screened = {}
    for t, i in candidates.items():
        name, fingerprint = calibration(root, t, i)
        screened[t] = fingerprint
        if name:
            tasks[t] = i | {"check": name}
        if len(tasks) == limit:
            break
    require(
        tasks and (len(tasks) == limit or len(screened) == len(candidates)),
        "incomplete controls",
    )
    return tasks, dict(
        panel=mode,
        seed=SEED,
        inputs=inputs(root),
        screened=screened,
        tasks=list(tasks),
        schedule=[list(x) for x in design(list(tasks))],
    )


def verify_case(root, t, i, patch, phase):
    if "lang" in i:
        return features.measure(i, patch, phase)
    public = i["check"] if phase == "public" else None
    ctrl = read(root / "control" / (t + ".json"))["grades"]
    expected = ctrl["reference" if public else "gold"]["outcome"]
    result = controls.measure(i, patch.decode(), public)
    got = result["outcome"]
    if result["rc"] in (124, 125, 126, 127, 137):
        raise RuntimeError("grader infrastructure error")
    result["passed"] = bool(
        got
        and not got["failed"]
        and not result["rc"]
        and set(expected["passed"]) <= set(got["passed"])
    )
    result["observed"] = bool(
        got and (result["passed"] or set(expected["passed"]) & set(got["failed"]))
    )
    return result


def feedback(i, check):
    if check["state"] != "fail":
        return ""
    text = "Revise the current implementation to fix this public check. Preserve all working behavior. "
    if check["invalid"]:
        return (
            text
            + "The previous submission had no usable source-only change. Start from the original code."
        )
    if "lang" in i:
        filename = "public_test.go" if i["lang"] == "go" else "public.mjs"
        return (
            text
            + "The following smoke test failed. It should pass.\n"
            + (i["path"] / filename).read_text()
        )
    if i["check"] != "existing":
        return text + "This regression test should pass but failed: " + i["check"]
    return (
        text
        + "Existing tests should pass but failed: "
        + ", ".join(check["result"]["outcome"]["failed"][:4])
    )


def submit(root, run, cases, job, live):
    t, stage = job
    i = cases[t]
    folder = run / t / stage
    note = ""
    initial = b""
    if stage == "revision":
        low = run / t / "low"
        prev = read(low / "public.json")
        note = feedback(i, prev)
        require(note, "revision without a public failure")
        if not prev["invalid"]:
            initial = (low / "model.patch").read_bytes()
    if live and not folder.exists():
        print("launch", t, stage, flush=True)
        worker.launch(root, folder, t, i, stage, note, initial)
    w = read(folder / "worker.json")
    e = "low" if stage == "low" else "high"
    worker.checked_stats(w["stats"], w["route"], e)
    require(
        w["task"] == t
        and w["stage"] == stage
        and w["effort"] == e
        and w["memory"] == worker.excerpt(root, t, i)[2]
        and w["patch"] == digest(folder / "model.patch")
        and w["prompt"] == digest(folder / "prompt.txt")
        and (folder / "prompt.txt").read_text()
        == notes.brief(i) + ("\n\n" + note if note else ""),
        "submission changed",
    )
    patch = (folder / "model.patch").read_bytes()
    invalid = bool(w["invalid"] or not patch.strip())
    path = folder / "public.json"
    if live and not path.exists():
        result = None if invalid else verify_case(root, t, i, patch, "public")
        state = "fail" if invalid else verdict(result)
        write(
            path,
            dict(
                task=t,
                stage=stage,
                worker=digest(folder / "worker.json"),
                invalid=invalid,
                state=state,
                result=result,
            ),
        )
    x = read(path)
    require(
        x["task"] == t
        and x["stage"] == stage
        and x["worker"] == digest(folder / "worker.json")
        and x["invalid"] == invalid
        and x["state"] == ("fail" if invalid else verdict(x["result"])),
        "public check changed",
    )
    return dict(
        task=t,
        stage=stage,
        worker=x["worker"],
        public=digest(path),
        run_id=w["stats"]["run_id"],
        state=x["state"],
    )


def verdict(result):
    if result["passed"]:
        return "pass"
    return "fail" if result.get("observed", True) else "unverified"


def freeze(root, run, tasks, plan, jobs, live, smoke):
    path = run / "plan.json"
    if live and not path.exists():
        run.mkdir(exist_ok=True, parents=True)
        write(path, plan)
    require(read(path) == plan, "changed plan")

    def launch(job):
        return submit(root, run, tasks, job, live)

    if smoke:
        print(launch(plan["schedule"][0]))
        return
    with ThreadPoolExecutor(jobs) as pool:
        initial = list(pool.map(launch, plan["schedule"], buffersize=jobs))
        revisions = [
            [r["task"], "revision"]
            for r in initial
            if r["stage"] == "low" and r["state"] == "fail"
        ]
        records = initial + list(pool.map(launch, revisions, buffersize=jobs))
    require(
        len({r["run_id"] for r in records}) == len(records)
        and inputs(root) == plan["inputs"],
        "run integrity",
    )
    final = run / "frozen.json"
    data = dict(plan=digest(path), records=records)
    if live and not final.exists():
        write(final, data)
    require(read(final) == data, "changed panel")
    return records


def grade(root, run, tasks, records, jobs):
    frozen = digest(run / "frozen.json")

    def score(rec):
        t, stage = rec["task"], rec["stage"]
        path = run / t / stage
        patch = (path / "model.patch").read_bytes()
        w = read(path / "worker.json")
        invalid = read(path / "public.json")["invalid"]
        binding = dict(
            frozen=frozen, record=rec, patch=hashlib.sha256(patch).hexdigest()
        )
        require(
            w["patch"] == binding["patch"]
            and digest(path / "worker.json") == rec["worker"]
            and digest(path / "public.json") == rec["public"],
            "changed before grading",
        )
        out = path / "grade.json"
        if not out.exists():
            result = (
                None if invalid else verify_case(root, t, tasks[t], patch, "hidden")
            )
            write(
                out,
                dict(
                    binding=binding,
                    result=result,
                    passed=bool(result and result["passed"]),
                ),
            )
        d = read(out)
        require(
            d["binding"] == binding
            and d["passed"] == bool(not invalid and d["result"]["passed"]),
            "stale grade",
        )
        print("graded", t, stage, flush=True)

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(score, records))
    require(frozen == digest(run / "frozen.json"), "panel changed during grading")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("panel", choices=["features", "repairs"])
    p.add_argument("--jobs", type=int, choices=(1, 2, 3, 4), default=2)
    action = p.add_mutually_exclusive_group()
    action.add_argument("--live", action="store_true")
    action.add_argument("--grade", action="store_true")
    p.add_argument("--smoke", action="store_true")
    a = p.parse_args()
    require(not a.smoke or a.live, "smoke requires live")
    root = a.root.resolve()
    run = root / a.panel
    tasks, plan = panel(root, a.panel)
    records = freeze(root, run, tasks, plan, a.jobs, a.live, a.smoke)
    if a.grade:
        grade(root, run, tasks, records, a.jobs)
