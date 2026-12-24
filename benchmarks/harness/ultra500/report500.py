"""Recompute a progress snapshot or the final issue-paired report."""

import argparse
from collections import Counter, defaultdict
import csv
from schedule500 import ROOT, ARMS, MODEL, json, inputs, check, load, verified
from trial500 import four


def results(plan):
    data = []
    for rep, t, a in plan:
        folder = ROOT / "run" / str(rep) / t / a
        if not (folder / "result.json").is_file():
            continue
        r = check((rep, t, a), folder)
        stats = r["stats"]
        data.append(
            dict(
                task=t,
                round=rep,
                arm=a,
                status=r["status"],
                passed=int(r["passed"]),
                requests=stats["requests"],
                metered=stats["metered"],
                estimated_usd=stats["estimated_usd"],
                worker_seconds=r["worker_s"],
                patch_sha256=r["patch_sha256"],
            )
        )
    return data


def paired(rows):
    import numpy as np

    tasks = sorted({r["task"] for r in rows})
    groups = defaultdict(list)
    for r in rows:
        groups[r["task"], r["arm"]].append(r)
    totals = np.zeros((len(tasks), len(ARMS), 3))
    for i, task in enumerate(tasks):
        for j, arm in enumerate(ARMS):
            reports = groups[task, arm]
            if sorted(r["round"] for r in reports) != [1, 2, 3]:
                raise ValueError((task, arm))
            totals[i, j] = [
                sum(r["passed"] for r in reports),
                sum(r["estimated_usd"] or 0 for r in reports),
                sum(r["estimated_usd"] is None for r in reports),
            ]
    rng = np.random.default_rng(20261221)
    n = len(tasks)
    weights = rng.multinomial(n, np.full(n, 1 / n), 20000)
    samples = (weights @ totals.reshape(n, -1)).reshape(20000, len(ARMS), 3)
    passes = totals[:, :, 0].sum(0)
    full = totals[:, :, 2].sum(0) == 0

    def ci(x):
        return np.percentile(x, [2.5, 97.5]).tolist()

    stock = ARMS.index("pi-stock")
    report = {}
    for j, arm in enumerate(ARMS):
        record = dict(
            passes=int(passes[j]),
            attempts=3 * n,
            distinct_issues=n,
            pass_rate=passes[j] / (3 * n),
            rate_diff_vs_pi=(passes[j] - passes[0]) / (3 * n),
            rate_diff_vs_vanilla_pi=(passes[j] - passes[stock]) / (3 * n),
            rate_diff_vs_vanilla_pi_ci=ci(
                (samples[:, j, 0] - samples[:, stock, 0]) / (3 * n)
            ),
            known_usd=totals[:, j, 1].sum(),
            requests=sum(r["requests"] for r in rows if r["arm"] == arm),
            timeouts=sum(r["status"] == "timeout" for r in rows if r["arm"] == arm),
            pass_rate_ci=ci(samples[:, j, 0] / (3 * n)),
            rate_diff_vs_pi_ci=ci((samples[:, j, 0] - samples[:, 0, 0]) / (3 * n)),
            unpriced=int(totals[:, j, 2].sum()),
        )
        if full[j] and passes[j]:
            record["cost_per_solve"] = totals[:, j, 1].sum() / passes[j]
            if (samples[:, j, 0] > 0).all():
                record["cost_per_solve_ci"] = ci(samples[:, j, 1] / samples[:, j, 0])
        if (
            full[0]
            and full[j]
            and (samples[:, 0, 0] > 0).all()
            and (samples[:, j, 1] > 0).all()
            and (samples[:, j, 0] > 0).all()
        ):
            record["pi_saving"] = 1 - totals[:, 0, 1].sum() * passes[j] / (
                totals[:, j, 1].sum() * passes[0]
            )
            record["pi_saving_ci"] = ci(
                1
                - samples[:, 0, 1]
                * samples[:, j, 0]
                / (samples[:, j, 1] * samples[:, 0, 0])
            )
        if full[j] and full[stock] and passes[j] and passes[stock]:
            record["usd_per_solve_diff_vs_vanilla_pi"] = (
                record["cost_per_solve"] - totals[:, stock, 1].sum() / passes[stock]
            )
            if (samples[:, [j, stock], 0] > 0).all():
                record["usd_per_solve_diff_vs_vanilla_pi_ci"] = ci(
                    samples[:, j, 1] / samples[:, j, 0]
                    - samples[:, stock, 1] / samples[:, stock, 0]
                )
        report[arm] = record
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    file = ROOT / "manifest.json"
    if not file.exists():
        file = ROOT / "first.json"
    manifest = json.loads(file.read_text())
    if manifest["model"] != MODEL or manifest["hashes"] != inputs():
        raise ValueError("input drift")
    data = results(manifest["keys"])
    print(
        "graded",
        len(data),
        "of",
        len(manifest["keys"]),
        "known USD",
        round(sum(r["estimated_usd"] or 0 for r in data), 4),
        "unpriced",
        sum(r["estimated_usd"] is None for r in data),
        "requests",
        sum(r["requests"] for r in data),
    )
    print(Counter(r["arm"] for r in data))
    if args.final:
        if len(data) != 7500:
            raise ValueError("incomplete")
        a, b = load()
        pool = a | b
        tasks = {r["task"] for r in data}
        if len(tasks) != 500 or not all(verified(pool[t]) for t in tasks):
            raise ValueError("wrong cohort")
        for r in data:
            r["cohort"] = pool[r["task"]]["cohort"]
            r["repository"] = pool[r["task"]]["repo"]
        report = {
            group: paired([r for r in data if group in ("all", r["cohort"])])
            for group in ("all", "archive", "new")
        }
        report["repositories"] = {
            group: dict(
                Counter(
                    pool[t]["repo"]
                    for t in tasks
                    if group in ("all", pool[t]["cohort"])
                )
            )
            for group in ("all", "archive", "new")
        }
        with (ROOT / "results.csv").open("w", newline="") as fp:
            w = csv.DictWriter(fp, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)
        four.write(ROOT / "report.json", report)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
