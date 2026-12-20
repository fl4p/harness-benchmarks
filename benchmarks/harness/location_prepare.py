"""Generate and freeze both search treatments using only pre-fix sources."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import time

from boundary_report import digest, read, require
import focus_run as base
from repair_effort import rt, write_json

SEARCH = Path(__file__).with_name("location_search.py")
ARMS = ("stock", "paths", "lines")


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def render(hits, arm):
    require(arm in ARMS, "unknown variant")
    if arm == "stock" or not hits:
        return ""
    parts = [
        "Possible source locations from lexical search of the issue. Matches can be wrong."
    ]
    for item in hits:
        parts.append(f"{item['path']}:{item['line']}")
        if arm == "lines":
            parts.extend(
                f"{i:5} {s}" for i, s in enumerate(item["lines"], item["start"])
            )
    return "\n".join(parts)


def probe(image, commit, query):
    name = rt.make_container_name("locate")
    before = time.monotonic()
    rt.start_trial_container(image, name, base_commit=commit)
    try:
        start = time.monotonic()
        result = subprocess.run(
            [
                "podman",
                "exec",
                "-i",
                "-w",
                "/testbed",
                name,
                "/opt/miniconda3/envs/testbed/bin/python",
                "-I",
                "-S",
                "-B",
                "-c",
                SEARCH.read_text(),
            ],
            input=query,
            text=True,
            capture_output=True,
            check=True,
        )
        hits = json.loads(result.stdout)
        rendered = {a: sha(render(hits, a)) for a in ARMS}
        runtime = time.monotonic() - start
    finally:
        rt.stop_trial_container(name)
    return dict(
        hits=hits,
        rendered=rendered,
        search_ms=round(1000 * runtime),
        cold_ms=round(1000 * (time.monotonic() - before)),
    )


def prepare(previous, source, root, jobs=1):
    issues, _ = base.inputs(previous, source, "high")
    plan = dict(
        code={p.name: digest(p) for p in (SEARCH, Path(__file__), Path(rt.__file__))},
        queries={
            t: dict(
                base=i["base_commit"],
                image=i["image"],
                query=sha(i["problem_statement"]),
            )
            for t, i in sorted(issues.items())
        },
    )
    root.mkdir(exist_ok=True, parents=True)
    file = root / "queries.json"
    if not file.exists():
        write_json(file, plan)
    require(read(file) == plan, "changed queries")

    def one(task):
        path = root / (task + ".json")
        if not path.exists():
            i = issues[task]
            data = probe(i["image"], i["base_commit"], i["problem_statement"])
            write_json(path, dict(task=task, plan=digest(file), **data))
            print(
                task, len(data["hits"]), data["search_ms"], data["cold_ms"], flush=True
            )
        rec = read(path)
        require(
            rec["task"] == task and rec["plan"] == digest(file), "wrong search receipt"
        )
        return task, digest(path)

    with ThreadPoolExecutor(jobs) as pool:
        records = dict(pool.map(one, sorted(issues)))
    final = root / "index.json"
    frozen = dict(plan=digest(file), records=records)
    require(
        read(file) == plan
        and all(
            digest(
                Path(__file__).with_name(n)
                if n != Path(rt.__file__).name
                else Path(rt.__file__)
            )
            == d
            for n, d in plan["code"].items()
        ),
        "search changed",
    )
    if not final.exists():
        write_json(final, frozen)
    require(read(final) == frozen, "changed locations")
    return issues, plan


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("previous", "source", "root"):
        p.add_argument(key, type=Path)
    p.add_argument("--jobs", type=int, choices=(1, 2), default=1)
    prepare(**vars(p.parse_args()))
