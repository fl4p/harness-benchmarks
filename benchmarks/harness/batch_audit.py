"""Reconstruct counts, timestamps and verification from private FreeHand and Pi runs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time

import batch_probe as probe
import batch_run as batch
import history_audit as audit
import history_fixtures as h
import loop_audit
import loop_run as loop
import loop_wire
from loop_cases import ISSUES, EXTRA, regression
from paired_export import check
from paired_stats import write_csv
import paired
import run


def trace(d):
    requests = list(run.lines(d / "wire-1"))
    groups = []
    n = 0
    for e in run.lines(d / "log-1"):
        if e["type"] in ("tool_execution_start", "tool_start"):
            n += 1
        if e["type"] in ("model_call", "turn_end"):
            if n:
                groups.append(n)
            n = 0
    check(n == 0, "unfinished tools")
    groups = iter(groups)
    calls = []
    for i, r in enumerate(requests):
        ok = r.get("done") and r.get("usage")
        count = next(groups) if r.get("finish") == "tool_calls" else 0
        check(r.get("model") == loop_wire.MODEL and r["effort"] == "high", "route")
        check(0 <= r.get("first_s", 0) <= r["duration_s"], "stream timing")
        calls.append(
            dict(
                index=i + 1,
                calls=count,
                first_s=r.get("first_s"),
                elapsed_s=r["duration_s"],
                complete=int(bool(ok)),
            )
        )
    check(next(groups, None) is None, "trailing tools")
    return calls


def savings(d, calls):
    # Optimistic bound if *all* co-issued calls overlapped perfectly, even writes.
    events = list(run.lines(d / "fh/timing"))
    times = iter(
        [
            b - a
            for a, b in zip(
                [e["t"] for e in events if e["event"] == "tool"],
                [e["t"] for e in events if e["event"] == "endtool"],
                strict=True,
            )
        ]
    )
    delta = 0
    for row in calls:
        durations = [next(times) for _ in range(row["calls"])]
        delta += sum(durations) - max(durations, default=0)
    check(next(times, None) is None and delta >= 0, "tool durations")
    return round(delta, 5)


def history(root):
    import loop_report

    rows = loop_report.load(root)
    out = []
    for r in rows:
        loc = root / "relay-fix" if r["replay"] == "1" else root
        d = loc / f"pair-{int(r['pair']):03d}" / r["client"]
        calls = trace(d)
        check(
            sum(c["calls"] for c in calls) == int(r["initial_tools"])
            and len(calls) == int(r["initial_requests"]) + int(r["initial_missing"])
            and abs(sum(c["first_s"] or 0 for c in calls) - float(r["initial_first_s"]))
            < 0.001,
            "draft mismatch",
        )
        out.extend(
            dict(pair=r["pair"], task=r["task"], client=r["client"], **c) for c in calls
        )
    write_csv(root / "batch-history.csv", out)


def frames(root):
    m = run.read(root / "manifest.json")
    f = run.read(root / "frames.json")
    mem = (root / "memory").read_text()
    check(
        m["plan"] == probe.schedule()
        and m["hashes"] == batch.hashes()
        and m["rule"] == batch.RULE
        and m["memory_hash"] == h.digest(mem.encode())
        and m["probe_hash"] == h.digest(Path(probe.__file__).read_bytes()),
        "frames",
    )
    rows = []
    for i, j in enumerate(m["plan"]):
        r = run.read(root / f"response-{i}.json")
        check(
            all(j[k] == r[k] for k in j)
            and r["request_hash"] == h.digest(probe.request(f, j, mem))
            and r["model"] == loop_wire.MODEL
            and (
                (r["finish"] == "stop" and r["calls"] == 0)
                or (r["finish"] == "tool_calls" and r["calls"] >= 1)
            ),
            "frame",
        )
        rows.append(dict(j, calls=r["calls"], **loop_audit.metered([r["usage"]])))
    write_csv(root / "batch-frames.csv", rows)
    paired.save(
        root / "batch-frames-manifest.json",
        dict(m, data_hash=h.digest((root / "batch-frames.csv").read_bytes())),
    )


def fixtures(m, mem):
    check(
        m["hashes"] == batch.hashes() and m["runtime"] == loop.version(),
        "runner changed",
    )
    check(
        m["plan"] == batch.schedule()
        and m["issues"] == ISSUES
        and m["model"] == loop_wire.MODEL
        and m["effort"] == "high"
        and m["rule"] == batch.RULE,
        "design",
    )
    check(
        m["memory_hash"] == h.digest(mem.encode())
        and m["prompts"]
        == {
            name: h.digest(batch.launch.prompt(issue, mem).encode())
            for name, issue in ISSUES.items()
        },
        "instructions",
    )
    base = batch.stock()
    check(
        m["system"]
        == {a: h.digest(batch.template(base, a).encode()) for a in batch.ARMS},
        "system",
    )
    cal = m["calibration"]
    bundle = audit.bundle_for({"calibration": cal[:20]})
    for c, (name, rev, sel) in zip(cal[20:], EXTRA, strict=True):
        check(c["name"] == name and c["fix"].startswith(rev), "fixture")
        src = h.snapshot(c["parent"])
        tests = regression(c["fix"], sel)
        check(
            h.fingerprint(src) == c["bad"]["source"]
            and h.fingerprint(tests[0]) == c["tests"],
            "content",
        )
        bundle[name] = (src, tests, c["fixed"])
    return bundle


def inspect(d, m, j, fixture):
    rec = run.read(d / "complete.json")
    (cfg,) = (d / "fh/sessions").glob("*/config.json")
    check(
        run.read(cfg)["status_line"] is False
        and h.digest(cfg.with_name("prompt.md").read_bytes()) == m["system"][d.name],
        "worker settings",
    )
    check((d / "sandbox.sb").read_text() == h.policy(d), "policy")
    metrics = loop_audit.worker(d, 1, [m["prompts"][j["task"]]])
    grade = audit.grade(d / "draft", fixture)
    check(
        grade["submission"]
        == rec["submission"]
        == h.fingerprint(audit.collect(d / "work", fixture[0])),
        "submission",
    )
    check(
        rec["public"]
        == (
            "unchanged"
            if grade["public"] == "pass" and not grade["changed"]
            else grade["public"]
        ),
        "smoke",
    )
    calls = trace(d)
    check(
        sum(c["calls"] for c in calls)
        == metrics["tools"]
        == sum(e["event"] == "sandbox" for e in run.lines(d / "fh/timing")),
        "tool count",
    )
    return dict(
        grade,
        **metrics,
        wall_s=round(rec["draft_s"], 4),
        turns=sum(c["calls"] > 0 for c in calls),
        batched=sum(c["calls"] > 1 for c in calls),
        opening=calls[0]["calls"],
        parallel_bound_s=savings(d, calls),
    )


def location(root, number):
    name = f"pair-{number:03d}"
    return root / "resume" / name if (root / "resume" / name).exists() else root / name


def export(root, partial=False):
    start = time.monotonic()
    m = run.read(root / "manifest.json")
    bundle = fixtures(m, (root / "memory").read_text())
    excluded = []
    included = []
    resumed = []
    if (root / "resume").exists():
        check(
            run.read(root / "resume/runner.json")["hash"]
            == h.digest((run.HERE / "batch_resume.py").read_bytes()),
            "resume code changed",
        )
        original = run.read(root / "batch-manifest.json")
        previous = original.get("recovery") or dict(
            included=original["included"],
            excluded_hash=original["excluded_hash"],
            runner_hash=run.read(root / "resume/runner.json")["hash"],
        )
        check(
            previous["excluded_hash"]
            == h.digest((root / "batch-excluded.csv").read_bytes()),
            "interrupted assignments",
        )
        check(
            [
                j["pair"]
                for j in m["plan"]
                if not (root / "resume" / f"pair-{j['pair']:03d}").exists()
            ]
            == previous["included"],
            "recovery must retain all completed pairs",
        )
        check(not partial, "use full audit after recovery")
    else:
        previous = None
    for j in m["plan"]:
        loc = location(root, j["pair"])
        if loc.parent != root:
            resumed.append(j["pair"])
        if all((loc / a / "complete.json").exists() for a in batch.ARMS):
            included.append(j)
            continue
        check(partial, "incomplete pair")
        for arm in j["clients"]:
            d = loc / arm
            result = run.read(d / "result-1")
            req = list(run.lines(d / "wire-1"))
            if (d / "complete.json").exists():
                state = "unpaired"
                inspect(d, m, j, bundle[j["task"]])
            else:
                check(
                    result["rc"] != 0
                    and req[-1].get("status") == 412
                    and req[-1].get("error") == "HTTPError",
                    "unknown interruption",
                )
                state = "interrupted" if len(req) > 1 else "rejected"
            usage = [r["usage"] for r in req if "usage" in r]
            check(
                len(usage) == len(req) - int(state != "unpaired"),
                "missing earlier usage",
            )
            excluded.append(
                dict(
                    pair=j["pair"],
                    arm=arm,
                    task=j["task"],
                    state=state,
                    seconds=result["wall_s"],
                    requests=len(usage),
                    reported_usd=loop_audit.metered(usage)["usd"] if usage else "",
                )
            )
    check(included, "no complete pairs")
    if excluded:
        write_csv(root / "batch-excluded.csv", excluded)

    def pair(j):
        rows = []
        end = 0
        for arm in j["clients"]:
            d = location(root, j["pair"]) / arm
            try:
                result = inspect(d, m, j, bundle[j["task"]])
            except Exception as exc:
                raise ValueError(f"{d.name} pair {j['pair']}") from exc
            t = run.read(d / "complete.json")["start_s"]
            check(t > end - 0.001, "overlapping pair")
            end = t + result["wall_s"]
            rows.append(
                dict(
                    pair=j["pair"],
                    repeat=j["repeat"],
                    task=j["task"],
                    arm=arm,
                    position=len(rows) + 1,
                    **result,
                )
            )
        return rows

    with ThreadPoolExecutor(5) as pool:
        rows = [r for group in pool.map(pair, included) for r in group]
    write_csv(root / "batch.csv", rows)
    paired.save(
        root / "batch-manifest.json",
        dict(
            m,
            recovery=previous,
            resumed=resumed,
            included=[j["pair"] for j in included],
            excluded_hash=h.digest((root / "batch-excluded.csv").read_bytes())
            if excluded
            else None,
            audit_hash=h.digest(Path(__file__).read_bytes()),
            data_hash=h.digest((root / "batch.csv").read_bytes()),
        ),
    )
    print(
        "Replayed",
        len(rows),
        "workers in",
        round(time.monotonic() - start, 1),
        "seconds",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["history", "frames", "experiment", "partial"])
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    {
        "history": history,
        "frames": frames,
        "experiment": export,
        "partial": lambda root: export(root, True),
    }[args.kind](args.root.resolve())
