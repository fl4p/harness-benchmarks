"""Read-only review of two historical patches, with a matched mutation for each."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import difflib
import json
import os
from pathlib import Path
import random
import tempfile

import adapted_holdout as cases
import compact_run as bench
import history_fixtures as h
import loop_audit
import loop_launch as launch
import loop_wire as wire
import paired
from paired_export import check
import run

ARMS = ("pi", "base", "mini")
MUTATIONS = {
    "frame-edges": (
        "gate_charge_plot_box",
        "key=lambda px: (px - rule) * outward,",
        "key=lambda px: px - rule,",
    ),
    "cap-rise": (
        "axis_title_identity",
        "_CAPACITANCE_X_OTHER_RE.search(x_title)",
        "_CAPACITANCE_X_OTHER_RE.fullmatch(x_title)",
    ),
}
BRIEFS = {
    "frame-edges": """Review the new gate-charge plot box binding. For a seated axis, keep the outermost continuous frame when one or two terminal labels are absent. An intermediate grid rule is not the boundary. Clip excess text and separated neighbouring panels. If the box clips labelled ticks, include them. Unseated axes should retain their edges. Assume a regular rectangular grid with full-span rules, positive pitch, and correct ticks in continuous pixel coordinates. Consider both ends of each axis. A frame separated by a full blank interval belongs to another panel.""",
    "cap-rise": """Review the exception for a physical fall followed by a modest rise in Crss. A flagged rise can be exempted only with positive C vs VDS title evidence, measured fall strictly larger than the rise, and rise no greater than 0.25 of the plot height. Missing title evidence must never confirm. For this review the supported title families are VDS or drain-source voltage versus capacitance, Ciss/Coss/Crss or C in pF/nF. A gate-voltage or frequency axis with VDS as a condition, bare C, charge, temperature and inverse-square capacitance must not qualify. Assume clean, correctly grouped title strings and finite, ordered full-width traces.""",
}
REQUEST = """Your only assignment is read-only code review. The proposed production diff is in changes.diff and is already applied in src/. Assess this contract:

{brief}

Focus on concrete violations introduced by this patch within that scope. Ignore style, missing tests, and speculative concerns. You may run local probes with {python} (src is on PYTHONPATH). Only .tmp is writable. Do not edit the patch. The visible smoke tests are unrelated. Report at most two blocking findings. Start your final answer with APPROVE or REQUEST_CHANGES on its own line. For each blocker give file and line, a triggering input, expected and actual behavior, and the cause. If approving, briefly describe what you checked. Keep the final answer under 220 words."""


def fixture(task, mutant):
    _, rev, selection = next(row for row in cases.CASES if row[0] == task)
    tree = h.snapshot(rev)
    old = h.snapshot(rev + "^")
    module, before, after = MUTATIONS[task]
    path = f"src/datasheet_chart_digitizer/{module}.py"
    check(tree[path].count(before.encode()) == 1, "mutation site")
    if mutant:
        tree[path] = tree[path].replace(before.encode(), after.encode())
    diff = []
    for name in sorted(tree.keys() | old.keys()):
        if name.startswith("src/") and old.get(name) != tree.get(name):
            diff.extend(
                difflib.unified_diff(
                    old.get(name, b"").decode().splitlines(True),
                    tree.get(name, b"").decode().splitlines(True),
                    "a/" + name if name in old else "/dev/null",
                    "b/" + name,
                )
            )
    tree["changes.diff"] = "".join(diff).encode()
    tests = h.tests(rev, selection)
    results = h.outcomes(h.execute(tree, tests))
    failures = [
        name.split("::")[-1] for name, value in results.items() if value == "failed"
    ]
    expected = {
        "frame-edges": "test_unlabelled_terminal_intervals_on_the_frame_are_kept",
        "cap-rise": "test_other_axis_variables_and_inverse_units_do_not_confirm",
    }
    check(
        len(results) == (7 if task == "frame-edges" else 8)
        and failures == ([expected[task]] if mutant else []),
        str(results),
    )
    return tree, dict(
        fix=h.git("rev-parse", rev).decode().strip(),
        hidden=results,
        test_hash=h.fingerprint(tests[0]),
        source=h.fingerprint(tree),
    )


def schedule():
    rng = random.Random(9137)
    order = list(ARMS)
    rng.shuffle(order)
    packets = [(t, flag) for t in MUTATIONS for flag in (True, False)]
    plan = []
    for r in range(3):
        rng.shuffle(packets)
        for t, flag in packets:
            n = (r + list(MUTATIONS).index(t) + int(flag)) % 3
            plan.append(
                dict(
                    pair=len(plan) + 1,
                    task=t,
                    mutant=flag,
                    repeat=r + 1,
                    arms=order[n:] + order[:n],
                )
            )
    return plan


def readonly(d):
    work = d / "work"
    profile = d / "sandbox.sb"
    policy = profile.read_text()
    write = f'(allow file-write* (subpath "{work}")'
    check(policy.count(write) == 1, "unexpected policy")
    # macOS Bash 3.2 falls back to cwd for here-docs when /var/tmp is denied.
    pattern = str(work).replace(".", "[.]")
    policy = policy.replace(write, f'(allow file-write* (subpath "{work}/.tmp")')
    profile.write_text(
        policy + f'(allow file-write* (regex #"^{pattern}/sh-thd-[0-9]+$"))\n'
    )


def attempt(d, files, prompt, messages, server):
    work = d / "work"
    (work / ".tmp").mkdir(parents=True)
    h.write(work, files)
    sess = bench.session(d, messages, server)
    try:
        readonly(d)
        sess.turn(prompt)
    finally:
        sess.close()
    current = {
        str(f.relative_to(work)): f.read_bytes()
        for f in work.rglob("*")
        if f.is_file() and f.relative_to(work).parts[0] != ".tmp"
    }
    check(files == current, "workspace changed")


def probe(root, messages, tools):
    paths = {root / "readonly" / a for a in ARMS}

    def fake(raw, project):
        resp = launch.simulated(raw, project)
        command = (
            "test ! -r ../private && ! touch changes.diff.new && ! rm changes.diff "
            "&& ! touch src/x.py && cat > .tmp/executed <<'EOF'\nok\nEOF"
        )
        before = b"test ! -r ../private && echo ok > .tmp/executed"
        encoded = json.dumps(json.dumps(command)[1:-1])[1:-1].encode()
        if json.loads(raw)["messages"][-1]["role"] == "user":
            check(resp.getvalue().count(before) == 1, "missing probe command")
        return type(resp)(resp.getvalue().replace(before, encoded))

    with wire.gateway("mock", bench.transport(messages, tools, paths, fake)) as server:
        for d in sorted(paths):
            d.mkdir(parents=True)
            (d / "private").write_text("private")
            attempt(
                d,
                {"changes.diff": b"test", "src/x.py": b"pass"},
                "Test sandbox.",
                messages,
                server,
            )
            check((d / "work/.tmp/executed").read_text().strip() == "ok", "isolation")


def collect(root, manifest):
    rows = []
    for j in manifest["plan"]:
        for pos, a in enumerate(j["arms"], 1):
            d = bench.location(root, j) / a
            reqs = list(run.lines(d / "wire-1"))
            schemas = list(run.lines(d / "tools.jsonl"))
            check(
                [r["request_hash"] for r in reqs] == [r["request"] for r in schemas],
                "unmatched requests",
            )
            usage = loop_audit.worker(d, 1, [manifest["prompt_hash"][j["task"]]])
            events = list(run.lines(d / "log-1"))
            if a == "pi":
                launches = (
                    (d / "launches").read_text().count("launch")
                    if (d / "launches").exists()
                    else 0
                )
                last = [e["message"] for e in events if e["type"] == "message_end"][-1]
                check(last["role"] == "assistant", "no response")
                answer = "".join(
                    c["text"] for c in last["content"] if c["type"] == "text"
                )
            else:
                launches = sum(
                    e["event"] == "sandbox" for e in run.lines(d / "fh/timing")
                )
                check(events[-1]["type"] == "result", "no final result")
                answer = events[-1]["summary"]
            check(launches == usage["tools"], "tool launches")
            (d / "answer.txt").write_text(answer)
            verdict = answer.strip().splitlines()[0].strip() if answer.strip() else ""
            rows.append(
                dict(
                    pair=j["pair"],
                    task=j["task"],
                    mutant=int(j["mutant"]),
                    repeat=j["repeat"],
                    position=pos,
                    arm=a,
                    verdict=verdict
                    if verdict in ("APPROVE", "REQUEST_CHANGES")
                    else "INVALID",
                    answer_hash=h.digest(answer.encode()),
                    **usage,
                )
            )
    with (root / "reviews.csv").open("w") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--jobs", type=int, default=12)
    parser.add_argument("--collect", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.collect:
        return collect(args.collect, run.read(args.collect / "manifest.json"))
    root = Path(tempfile.mkdtemp(dir="/tmp", prefix="fh-review.")).resolve()
    print(root, flush=True)
    memory = launch.memory()
    prompts = {
        t: memory + "\n\n" + REQUEST.format(brief=b, python=h.PY)
        for t, b in BRIEFS.items()
    }
    messages, tools = bench.probe(root, memory)
    probe(root, messages, tools)
    files, calibration = {}, {}
    for task in MUTATIONS:
        for flag in (False, True):
            files[task, flag], calibration[f"{task}-{int(flag)}"] = fixture(task, flag)
    print("Sandbox, prompts, historical controls and mutations calibrated", flush=True)
    m = dict(
        plan=schedule(),
        jobs=args.jobs,
        model=wire.MODEL,
        effort="high",
        runtime=bench.loop.version(),
        calibration=calibration,
        script=h.digest(Path(__file__).read_bytes()),
        prompt_hash={t: h.digest(p.encode()) for t, p in prompts.items()},
        systems={a: h.digest(messages[a].encode()) for a in ARMS},
        schemas={a: bench.harness.fingerprint(tools[a]) for a in ARMS},
    )
    paired.save(root / "manifest.json", m)
    paired.save(root / "prompts.json", prompts)
    if not args.live:
        return
    check(bool(os.environ.get("FIREWORKS_API_KEY")), "missing key")
    tasks = {bench.location(root, j) / a: j for j in m["plan"] for a in j["arms"]}
    transport = bench.transport(messages, tools, tasks, wire.forward)
    with (
        wire.gateway("fhbench-review", transport) as server,
        ThreadPoolExecutor(args.jobs) as pool,
    ):
        futures = {
            pool.submit(
                attempt,
                d,
                files[j["task"], j["mutant"]],
                prompts[j["task"]],
                messages,
                server,
            ): d
            for d, j in tasks.items()
        }
        for i, future in enumerate(as_completed(futures), 1):
            d = futures[future]
            print(i, d.parent.name, d.name, future.exception() or "done", flush=True)
    for f in futures:
        f.result()
    collect(root, m)


if __name__ == "__main__":
    main()
