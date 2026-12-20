"""Matched stock, location and snippet runs. No grading until the entire panel is frozen."""

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
import math

import bundle_run as trial
from boundary_report import digest, read, require, USAGE
import location_design as design
import location_prepare as prep
from repair_effort import submit, write_json

base = trial.base
RUNNER = digest(Path(__file__))


def inputs(previous, source, search):
    issues, plan = base.inputs(previous, source, "high")
    queries = read(search / "queries.json")
    index = read(search / "index.json")
    require(
        index["plan"] == digest(search / "queries.json")
        and issues.keys() == queries["queries"].keys() == index["records"].keys()
        and queries["code"]
        == {
            p.name: digest(p)
            for p in (prep.SEARCH, Path(prep.__file__), Path(prep.rt.__file__))
        }
        and prep.ARMS == design.ARMS
        and digest(Path(__file__)) == RUNNER,
        "search plan changed",
    )
    locations = {}
    additions = {}
    for t, i in sorted(issues.items()):
        path = search / (t + ".json")
        rec = read(path)
        hits = rec["hits"]
        require(
            rec["task"] == t
            and rec["plan"] == index["plan"]
            and queries["queries"][t]
            == dict(
                base=i["base_commit"],
                image=i["image"],
                query=prep.sha(i["problem_statement"]),
            )
            and digest(path) == index["records"][t]
            and 0 < rec["search_ms"] <= rec["cold_ms"]
            and 0 <= len(hits) <= 3
            and len({h["path"] for h in hits}) == len(hits)
            and all(
                0 < h["start"] <= h["line"] < h["start"] + len(h["lines"])
                and len(h["lines"]) <= 9
                for h in hits
            ),
            "invalid search receipt",
        )
        additions[t] = {a: prep.render(hits, a) for a in design.ARMS}
        require(
            rec["rendered"] == {a: prep.sha(v) for a, v in additions[t].items()},
            "render changed",
        )
        locations[t] = dict(
            receipt=digest(path),
            query=queries["queries"][t]["query"],
            base=i["base_commit"],
            search_ms=rec["search_ms"],
            cold_ms=rec["cold_ms"],
            ranked=[h["path"] for h in hits],
            anchors=[h["line"] for h in hits],
            prompts=design.prompt_hashes(
                base.route.prompt(i), hits, prep.render, prep.sha
            ),
        )
    plan.pop("effort")
    plan.pop("extra")
    plan.update(
        panel="location",
        seed=design.SEED,
        schedule=design.schedule(issues),
        primary=["high", "stock", "paths", "usd_per_pass"],
        index=digest(search / "index.json"),
        locations=locations,
    )
    plan["hashes"].update(queries["code"])
    for p in (
        Path(__file__),
        Path(design.__file__),
        Path(trial.__file__),
        prep.rt.DELEGATE_SCRIPTS / "freehand_client.py",
    ):
        plan["hashes"][p.name] = digest(p)
    return issues, plan, additions


def collect(root, inst, arm, effort, add, live):
    task = inst["instance_id"]
    d = base.folder(root, task, arm, effort)
    expected = base.route.prompt(inst) + ("\n" + add if add else "")
    if live and not d.exists():
        arg = dict(feedback=add, apply=False) if add else None
        status = submit(task, effort, inst, root / arm, arg)
        require(status == "completed", "inspect failed attempt")
    info, stats = base.route.submission(d, inst, effort, expected)
    require(
        stats["system_sha256"]
        == digest(base.run.launch.rt.routing.ASSETS / "compact-both.md"),
        "system changed",
    )
    started = read(d / "worker.json")["started"]
    require(math.isfinite(started) and started > 0, "invalid start")
    tr = base.TRANSCRIPTS / stats["run_id"]
    return dict(
        task=task,
        arm=arm,
        effort=effort,
        started=started,
        patch=info["patch_sha256"],
        prompt=info["prompt_sha256"],
        evidence={
            f: digest(d / f) for f in ("answer.md", "worker.json", "result.json")
        },
        trace={
            f: digest(tr / f)
            for f in (
                "events.jsonl",
                "trace/requests.jsonl",
                "trace/blobs.jsonl",
                "task.md",
                "prompt.md",
            )
        },
        **{
            k: stats[k]
            for k in ("run_id", "seconds", "estimated_usd", "system_sha256", *USAGE)
        },
    )


def experiment(previous, source, search, root, jobs=2, live=False, smoke=False):
    issues, plan, additions = inputs(previous, source, search)
    path = root / "experiment.json"
    if live and not path.exists():
        root.mkdir(exist_ok=True, parents=True)
        write_json(path, plan)
    require(read(path) == plan, "changed plan")

    def get(row):
        t, a, e = row
        rec = collect(root, issues[t], a, e, additions[t][a], live)
        require(rec["prompt"] == plan["locations"][t]["prompts"][a], "wrong message")
        print("checked", t, a, e, rec["run_id"], rec["seconds"], flush=True)
        return rec

    order = plan["schedule"]
    if smoke:
        order = order[:1]
    with ThreadPoolExecutor(jobs) as pool:
        # Keep at most jobs in flight so an exception does not queue more work.
        queue = {}
        records = [None] * len(order)
        for i, row in enumerate(order):
            if len(queue) >= jobs:
                done, _ = wait(queue, return_when=FIRST_COMPLETED)
                for future in done:
                    records[queue.pop(future)] = future.result()
            queue[pool.submit(get, row)] = i
        for future, i in queue.items():
            records[i] = future.result()
    require(inputs(previous, source, search)[1] == plan, "inputs changed")
    if smoke:
        return
    require(
        len({x["run_id"] for x in records}) == len(records) == 312,
        "missing or reused runs",
    )
    data = dict(plan=digest(path), records=records)
    stamp = root / "frozen.json"
    if live and not stamp.exists():
        write_json(stamp, data)
    require(read(stamp) == data, "changed attempts")
    return issues, plan, records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("previous", "source", "search", "root"):
        p.add_argument(key, type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--live", action="store_true")
    experiment(**vars(p.parse_args()))
