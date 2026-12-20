"""One fixed Pi comparison on the calibrated six-wave non-Django corpus."""

from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
import json
from pathlib import Path
import random
import sys
import neighbor_run as nr
import four_run as four

EFFORT = ContextVar("effort")
worker = four.rt.run_container_worker


def run_worker(**kwargs):
    answer, route, stats, rc, error = worker(**kwargs, effort=EFFORT.get())
    if route["effort"] != EFFORT.get():
        raise ValueError("Wrong effort")
    return answer, route, stats, rc, error


def design(source):
    instances = {}
    for i in range(1, 7):
        wave = (source if i < 4 else source / "extension") / f"wave{i}"
        instances.update(nr.configure(wave)(None))
    rng = random.Random(20261221)
    chosen = rng.sample(sorted(instances), 60)
    pairs = []
    for i, t in enumerate(chosen):
        order = ("low", "high") if i % 2 == 0 else ("high", "low")
        pairs.append([(1, t, e) for e in order])
    return instances, [key for pair in pairs for key in pair]


def run(source, root, mode):
    instances, plan = design(source)
    root.mkdir(exist_ok=True)
    for effort in ("high", "low"):
        nr.swe.ARMS[effort] = nr.swe.ARMS["pi-minimal"]
    four.rt.run_container_worker = run_worker
    path = root / "plan.json"
    manifest = dict(
        plan=plan,
        model=four.MODEL,
        hashes={
            p.name: four.hs.digest(p)
            for p in (
                Path(__file__),
                Path(nr.__file__),
                Path(four.__file__),
                Path(four.hs.__file__),
                Path(four.rt.__file__),
                Path(four.rt.delegate_runtime.__file__),
            )
        },
        inputs={
            t: [instances[t]["image"], instances[t]["base_commit"]] for _, t, _ in plan
        },
    )
    if path.exists():
        if json.loads(path.read_text()) != json.loads(json.dumps(manifest)):
            raise ValueError("Changed inputs")
    else:
        four.write(path, manifest)
    if mode == "plan":
        return
    smoke = mode == "smoke"

    def execute(key):
        rep, t, effort = key
        EFFORT.set(effort)
        folder = root / str(rep) / t / effort
        if folder.exists():
            r = json.loads((folder / "result.json").read_text())
            if r["status"] not in ("completed", "timeout") or r[
                "patch_sha256"
            ] != four.hs.digest(folder / "model.patch"):
                raise ValueError(folder)
            return
        status = four.trial(key, instances[t], root, "four1218", smoke)
        if status not in ("completed", "timeout") or (smoke and status != "completed"):
            raise ValueError(key)

    with ThreadPoolExecutor(4) as pool:
        try:
            for _ in pool.map(execute, plan[:2] if smoke else plan):
                pass
        except BaseException:
            pool.shutdown(cancel_futures=True)
            raise


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
