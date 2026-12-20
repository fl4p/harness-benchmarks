"""Join a blind review scorecard to the randomized schedule after grading."""

import argparse
from collections import Counter
import csv
from decimal import Decimal
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median

import patch_review
from paired_export import check
import price
import run

CODES = {
    "registration": ("compressed",),
    "recovery": ("occupied", "decimal", "branch", "disjoint"),
    "ownership": ("sparse", "overlap"),
    "origin": ("zero",),
    "uncertainty": ("slope",),
    "integrals": ("consumed",),
}


def unique(items):
    result = dict(items)
    check(len(result) == len(items), "duplicate ID")
    return result


def read(path):
    return json.loads(path.read_text(), object_pairs_hook=unique)


def validate_grade(case, grade):
    check(type(grade) is list and len(grade) == 2, "missing grade")
    codes, n = grade
    check(
        type(codes) is list and all(c in CODES[case] for c in codes), "unknown target"
    )
    check(
        type(n) is int
        and n >= 0
        and len(codes) == len(set(codes))
        and (not codes or n > 0),
        "inconsistent findings",
    )
    return codes, n


def score(root, grades):
    manifest = read(root / "manifest.json")
    reports = read(root / "blind.json")
    opts = manifest["options"]
    for file in (
        "patch_cases.py",
        "patch_review.py",
        "run.py",
        "meter.py",
        "price.py",
        "paired_export.py",
    ):
        h = manifest["sha256"][file]
        check(
            sha256((run.HERE / file).read_bytes()).hexdigest() == h,
            f"source drift: {file}",
        )
    jobs = manifest["jobs"]
    check(
        set(grades) == set(reports) == {j["id"] for j in jobs}
        and len(grades) == len(jobs) > 0,
        "incomplete scorecard",
    )
    schedule = patch_review.schedule(opts["repeat"], opts["seed"])
    for order, (job, (patch, rep, client)) in enumerate(
        zip(jobs, schedule, strict=True), 1
    ):
        key = job["id"]
        check(
            job
            == dict(
                order=order, id=key, patch=patch, rep=rep, client=client, model="astra"
            ),
            "wrong schedule",
        )
        case, variant = patch.split("-")
        codes, n = validate_grade(case, grades[key])
        row = read(root / key / "record.json")
        check(all(row[k] == v for k, v in job.items()), "wrong record")
        answer = reports[key]["text"]
        check(
            reports[key]["patch"] == case
            and sha256(answer.encode()).hexdigest() == row["answer_sha256"],
            "answer changed",
        )
        check((answer.strip() == "CLEAN") == (n == 0), "inconsistent clean verdict")
        yield dict(
            order=order,
            client=client,
            rep=rep,
            case=case,
            fixed=int(variant),
            matches=" ".join(codes),
            findings=n,
            wall_s=row["wall_s"],
            calls=row.get("tools", row.get("shell_commands")),
            inputs=row["inputs"],
            cached=row["cached"],
            cache_write=row["cache_write"],
            output=row["output"],
            usd=row["usd"],
            answer_sha256=row["answer_sha256"],
        )


def report(rows, repeats):
    counts = Counter()
    for r in rows:
        k = r["case"]
        codes, n = validate_grade(k, [r["matches"].split(), int(r["findings"])])
        fixed = int(r["fixed"])
        check(
            fixed in (0, 1)
            and r["client"] in patch_review.CLIENTS
            and int(r["rep"]) > 0,
            "invalid cell",
        )
        counts[(r["client"], int(r["rep"]), k, fixed)] += 1
        check(
            math.isfinite(float(r["wall_s"]))
            and float(r["wall_s"]) > 0
            and int(r["output"]) > 0,
            "missing metrics",
        )
        check(
            Decimal(price.price(dict(r, model="astra"))["usd"]) == Decimal(r["usd"]),
            "price mismatch",
        )
    check(
        counts and all(x == 1 for x in counts.values()), "missing or duplicate samples"
    )
    check(repeats == max(key[1] for key in counts), "missing repetition")
    check(
        len(counts) == repeats * len(CODES) * 2 * len(patch_review.CLIENTS),
        "incomplete design",
    )
    hits = {}
    for client in patch_review.CLIENTS:
        group = [r for r in rows if r["client"] == client]
        original = [r for r in group if not int(r["fixed"])]
        controls = [r for r in group if int(r["fixed"])]
        hits[client] = {
            (int(r["rep"]), c) for r in original for c in r["matches"].split()
        }
        amount = sum(Decimal(r["usd"]) for r in group)
        n = len(hits[client])
        print(
            client,
            dict(
                hits=n,
                opportunities=sum(len(CODES[r["case"]]) for r in original),
                distinct=len({c for _, c in hits[client]}),
                patches_hit=sum(bool(r["matches"]) for r in original),
                target_alarms=sum(len(r["matches"].split()) for r in controls),
                controls_flagged=sum(bool(int(r["findings"])) for r in controls),
                findings=sum(int(r["findings"]) for r in group),
                median_s=median(float(r["wall_s"]) for r in group),
                inputs=sum(int(r["inputs"]) for r in group),
                cached=sum(int(r["cached"]) for r in group),
                output=sum(int(r["output"]) for r in group),
                total_usd=float(amount),
                usd_per_hit=float(amount / n) if n else None,
            ),
        )
        print(Counter(c for _, c in hits[client]))
    for other in ("pi", "codex"):
        print(
            "FreeHand alone vs",
            other,
            sorted(hits["freehand"] - hits[other]),
            "other alone",
            sorted(hits[other] - hits["freehand"]),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--grades", type=Path)
    args = parser.parse_args()
    if args.report:
        archive = read(args.report.with_name(args.report.stem + "-manifest.json"))
        check(
            sha256(args.report.read_bytes()).hexdigest() == archive["scores_sha256"],
            "score file changed",
        )
        with args.report.open(newline="") as src:
            report(list(csv.DictReader(src)), archive["options"]["repeat"])
        return
    if not args.root or not args.grades:
        parser.error("supply --report or both --root and --grades")
    root = args.root.resolve()
    rows = list(score(root, read(args.grades)))
    manifest = read(root / "manifest.json")
    report(rows, manifest["options"]["repeat"])
    target = root / "patch-review.csv"
    with target.open("x", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    manifest.pop(
        "jobs"
    )  # The CSV already includes the order. Omit private directory IDs.
    manifest["scores_sha256"] = sha256(target.read_bytes()).hexdigest()
    manifest["scoring_sha256"] = {
        name: sha256((run.HERE / name).read_bytes()).hexdigest()
        for name in ("patch_score.py", "patch-grading.md")
    }
    with (root / "patch-review-manifest.json").open("x") as out:
        print(json.dumps(manifest, indent=2), file=out)


if __name__ == "__main__":
    main()
