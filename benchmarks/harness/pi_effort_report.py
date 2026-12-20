"""Export matched trial evidence, then calculate uncertainty offline from CSV."""

import csv
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from countercheck_stats import sign_test_p


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export(folder, dest):
    plan = read(folder / "plan.json")
    rows = []
    for rep, t, e in plan["plan"]:
        d = folder / str(rep) / t / e
        r = read(d / "result.json")
        s = r["stats"]
        w = read(d / "worker.json")
        g = read(d / "grade.json")
        if (
            r["task"] != t
            or r["arm"] != e
            or r["status"] not in ("completed", "timeout")
            or w["stats"] != s
            or s["reported_model"] != plan["model"]
            or s["web_calls"]
            or r["patch_sha256"] != sha(d / "model.patch")
            or g["passed"] != r["passed"]
            or g.get("infrastructure_error")
            or (r["passed"] and (r["tests_modified"] or w["rc"] or not g["apply_ok"]))
        ):
            raise ValueError(d)
        if not g.get("reason"):
            replay = read(
                folder.parent / "recheck" / (t + "-" + r["patch_sha256"] + ".json")
            )
            if any(
                g[k] != replay[k]
                for k in (
                    "returncode",
                    "passed",
                    "missing_f2p",
                    "missing_p2p",
                    "f2p_passed",
                    "p2p_passed",
                )
            ):
                raise ValueError(d)
        retry = folder.parent / "interruptions" / t / e / "result.json"
        previous = read(retry)["stats"] if retry.exists() else None
        rows.append(
            dict(
                task=t,
                effort=e,
                passed=int(r["passed"]),
                status=r["status"],
                retried=int(previous is not None),
                retry_partial_usd=previous.get("partial_usage", {}).get(
                    "estimated_usd", previous["estimated_usd"]
                )
                if previous
                else 0,
                partial_usd=s.get("partial_usage", {}).get("estimated_usd", 0),
                test_edit=int(r["tests_modified"]),
                prompt=sha(d / "task.txt"),
                system=s["system_sha256"],
                patch=r["patch_sha256"],
                **{
                    k: s[k]
                    for k in (
                        "estimated_usd",
                        "requests",
                        "metered",
                        "tools",
                        "input",
                        "cached",
                        "output",
                        "reasoning",
                        "seconds",
                    )
                },
            )
        )
    with dest.open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def summarize(rows, expected=60):
    items = {}
    for r in rows:
        k = (r["task"], r["effort"])
        if (
            k in items
            or r["passed"] not in ("0", "1")
            or not 0 <= int(r["metered"]) <= int(r["requests"])
            or (
                r["passed"] == "1"
                and (r["status"] != "completed" or r["test_edit"] != "0")
            )
        ):
            raise ValueError(k)
        items[k] = r
    tasks = sorted({t for t, e in items})
    if len(tasks) != expected or set(items) != {
        (t, e) for t in tasks for e in ("low", "high")
    }:
        raise ValueError("Missing or extra trials")
    if any(items[t, "low"]["prompt"] != items[t, "high"]["prompt"] for t in tasks):
        raise ValueError("Unmatched task prompts")
    delta = np.array(
        [
            int(items[t, "low"]["passed"]) - int(items[t, "high"]["passed"])
            for t in tasks
        ]
    )
    gains, losses = int((delta == 1).sum()), int((delta == -1).sum())
    draws = np.random.default_rng(20261220).multinomial(
        expected, np.full(expected, 1 / expected), 20000
    )
    result = dict(
        low_only=gains,
        high_only=losses,
        paired_p=sign_test_p(gains, losses),
        pass_diff_pp=100 * delta.mean(),
        pass_interval=np.quantile(
            100 * draws @ delta / expected, [0.025, 0.975]
        ).tolist(),
    )
    for effort in ("low", "high"):
        group = [items[t, effort] for t in tasks]
        result[effort] = dict(
            passed=sum(int(r["passed"]) for r in group),
            unmetered=sum(int(r["requests"]) - int(r["metered"]) for r in group),
        )
    if any(result[e]["unmetered"] for e in ("low", "high")):
        result.update(saving_pct=None, saving_interval=None)
        return result
    metrics = (
        "passed",
        "estimated_usd",
        "requests",
        "tools",
        "input",
        "cached",
        "output",
        "reasoning",
        "seconds",
    )
    x = np.array(
        [
            [[float(items[t, e][k]) for k in metrics] for e in ("low", "high")]
            for t in tasks
        ]
    )
    if not np.isfinite(x).all() or np.any(x < 0):
        raise ValueError("Invalid metric")
    totals = x.sum(axis=0)
    for i, e in enumerate(("low", "high")):
        result[e].update(zip(metrics, totals[i]))
        result[e]["per_pass"] = totals[i, 1] / totals[i, 0] if totals[i, 0] else None
    passes = draws @ x[:, :, 0]
    if not passes.min() or not totals[1, 1]:
        result.update(saving_pct=None, saving_interval=None)
        return result
    cpp = (draws @ x[:, :, 1]) / passes
    result.update(
        saving_pct=100 * (1 - result["low"]["per_pass"] / result["high"]["per_pass"]),
        saving_interval=np.quantile(
            100 * (1 - cpp[:, 0] / cpp[:, 1]), [0.025, 0.975]
        ).tolist(),
    )
    return result


def sensitivity(rows):
    report = summarize(rows)
    incomplete = {
        r["task"]
        for r in rows
        if r["requests"] != r["metered"] or not r["estimated_usd"]
    }
    retries = {r["task"] for r in rows if r["retried"] == "1"}
    for key, excluded in (
        ("fully_metered", incomplete),
        ("no_retries", incomplete | retries),
        (
            "completed_no_retries",
            incomplete
            | retries
            | {r["task"] for r in rows if r["status"] != "completed"},
        ),
    ):
        subset = [r for r in rows if r["task"] not in excluded]
        report[key] = dict(
            pairs=len(subset) // 2, **summarize(subset, len(subset) // 2)
        )
    for effort in ("low", "high"):
        group = [r for r in rows if r["effort"] == effort]
        report[effort]["attempt_usd_lower_bound"] = sum(
            float(r["estimated_usd"] or r["partial_usd"] or 0) for r in group
        )
        report[effort]["interrupted_usd_lower_bound"] = sum(
            float(r["retry_partial_usd"] or 0) for r in group
        )
        report[effort]["retried"] = sum(int(r["retried"]) for r in group)
    return report


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if len(sys.argv) > 2:
        export(Path(sys.argv[2]), path)
    with path.open() as stream:
        print(
            json.dumps(
                sensitivity(list(csv.DictReader(stream))), indent=2, allow_nan=False
            )
        )
