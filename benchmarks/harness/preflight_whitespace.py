"""Exploratory replay. Normalize only the scorer's input, never a worker's brief."""

import argparse
import json
from pathlib import Path

import preflight_data as data
from preflight_export import SCREEN, FRESH, eligible
from preflight_fit import predict
from preflight_interruptions import LEDGER, check
import preflight_report as report

FEATURES = "preflight-whitespace.csv"
RULES = ("gain", "difficulty")


def features(brief):
    return data.extract(" ".join(brief.split()))


def rebuild(full, history, panel, prior):
    """Match the original source split and check unmodified features first."""
    import worker_replay as runner

    verified = {r["task"] for r in history if r["source"] != "verification-attempts"}
    verified.update(
        r["task"]
        for r in data.read_csv(data.DATA / "verification-screen.csv")
        if r["group"] == "verified" and r["included"] == "1"
    )
    issues = {r["task"]: r for r in [*history, *panel.values()]}
    raw = data.archive(full, verified, True) | data.archive(
        full, set(issues) - verified
    )
    out = []
    for task, row in sorted(issues.items()):
        source = raw[task]
        data.require(
            all(str(v) == row[k] for k, v in data.describe(source).items()),
            "source changed",
        )
        out.append(dict(task=task, **features(source["problem_statement"])))
    for row in prior:
        brief = runner.cases.fixture(row["task"]).brief
        data.require(
            all(str(v) == row[k] for k, v in data.extract(brief).items()),
            "fixture changed",
        )
        out.append(dict(task=row["task"], **features(brief)))
    return out


def attach(training, panel, prior, counts):
    by_task = {r["task"]: r for r in counts}
    tasks = [r["task"] for r in [*training, *panel.values(), *prior]]
    data.require(
        len(counts) == len(tasks) == len(by_task) and set(tasks) == set(by_task),
        "feature roster",
    )
    # Keep labels, assignments and outcomes entirely outside the feature file.
    for r in counts:
        data.require(
            set(r) == {"task", *data.FEATURE_NAMES} and int(r["lines"]) == 1,
            "wrong feature columns",
        )
    learn = [r | by_task[r["task"]] for r in training]
    repair = predict(learn, [r | by_task[t] for t, r in panel.items()])
    field = predict(learn, [by_task[r["task"]] for r in prior], False)
    return learn, repair, field


def panel_results(rows, decisions, incidents, field=False, draws=10000):
    initial, priced = report.first_pass(rows, incidents, field)
    result = {}
    for group in ("code", "documentation") if field else ("repairs",):

        def select(items):
            return [
                r | decisions[r["task"]]
                for r in items
                if not field or (r["repo"] == "docs") == (group == "documentation")
            ]

        first, clean = map(select, (initial, priced))
        result[group] = {
            rule: dict(
                distinct_low=len(
                    {r["task"] for r in first if r[rule + "_arm"] == "low"}
                ),
                first=report.compare(first, rule, draws),
                uninterrupted=report.compare(clean, rule, draws),
            )
            for rule in RULES
        }
    return result


def local(learn, state, project):
    from preflight_coverage import assignments, variations

    counts, texts = assignments(state, project.resolve())
    examples = []
    for j, text in enumerate(texts):
        v = features(text)
        data.require(
            all(features(t) == v for _, t in variations(text)), "formatting drift"
        )
        examples.append(dict(task=j, **v))
    actual = predict(learn, examples, False)
    return dict(
        selection=counts,
        distinct=len(actual),
        sent_to_low={
            rule: sum(r[rule + "_arm"] == "low" for r in actual.values())
            for rule in RULES
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", type=Path, help="Local full Parquet file")
    parser.add_argument("--features", type=Path, default=data.DATA / FEATURES)
    parser.add_argument("--local", nargs=2, type=Path, metavar=("STATE", "PROJECT"))
    a = parser.parse_args()
    history, training = report.historical(data.DATA)
    controls = data.read_csv(data.DATA / SCREEN)
    panel = eligible(
        controls,
        {
            r["task"]: r
            for r in data.read_csv(data.DATA / data.PANEL)
            if not r["exclude"]
        },
    )
    prior = data.read_csv(data.DATA / "preflight-prior.csv")
    if a.rebuild:
        data.require(not a.features.exists(), "use a new path for rebuilt features")
        data.write(a.features, rebuild(a.rebuild, history, panel, prior))
    learn, repair, field = attach(training, panel, prior, data.read_csv(a.features))
    rows = data.read_csv(data.DATA / FRESH)
    report.schedule_check([x for x in controls if x["eligible"] == "1"], rows, False)
    report.check_pairs(rows, predict(training, list(panel.values())))
    delegated = data.read_csv(data.DATA / "preflight-field.csv")
    report.field(delegated, prior, training, 10, data.DATA)
    incidents = data.read_csv(data.DATA / LEDGER)
    check(incidents)
    result = panel_results(rows, repair, incidents) | panel_results(
        delegated, field, incidents, True
    )
    if a.local:
        result["local"] = local(learn, *a.local)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
