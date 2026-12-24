"""Additional independent controls and reserved replacements for the two sets."""

from pool import (
    json,
    hs,
    swe,
    rules_wide,
    SAMPLES,
    ROOT,
    OLD,
    read_csv,
    eligible,
    four,
    control,
    re,
    collections,
    subprocess,
    random,
    ThreadPoolExecutor,
)


def extras():
    prior = set()
    for path in SAMPLES.glob("*.csv"):
        if any(
            n in path.name
            for n in (
                "roster",
                "screen",
                "control",
                "diagnostic",
                "calibration",
                "manual",
            )
        ):
            continue
        prior.update(re.findall(r"[\w-]+__[\w-]+-\d+", path.read_text()))
    ids = json.loads(
        subprocess.check_output(
            [
                "duckdb",
                "-json",
                "-c",
                f"select instance_id from read_parquet('{swe.DEFAULT_PARQUET}') order by instance_id",
            ]
        )
    )
    rows = swe.load_instances(swe.DEFAULT_PARQUET, [i["instance_id"] for i in ids])
    more = json.loads((OLD / "selected.json").read_text())
    rows.update(
        swe.load_instances(
            ROOT / "full.parquet",
            list(
                set(more)
                - {
                    r["instance_id"]
                    for r in read_csv(SAMPLES / "neighbor-all-roster.csv")
                }
            ),
        )
    )
    images = collections.defaultdict(list)
    for r in read_csv(SAMPLES / "neighbor-all-roster.csv"):
        if r["verified"] == "True":
            images[r["repo"]].append(r)
    old = json.loads((ROOT / "candidates.json").read_text())
    base = {x["base_commit"] for x in old.values()}
    patches = {x["patch"] for x in old.values()}
    tests = {x["test_patch"] for x in old.values()}
    ids = sorted(rows)
    random.Random(12212026).shuffle(ids)
    out = {}
    for iid in ids:
        x = rows[iid]
        if (
            iid in old
            or x["base_commit"] in base
            or x["patch"] in patches
            or x["test_patch"] in tests
        ):
            continue
        if not eligible(x) or x["repo"] not in images:
            continue
        try:
            cmd = (
                hs.command(x)
                if x["repo"]
                in {"sympy/sympy", "sphinx-doc/sphinx", "pytest-dev/pytest"}
                else rules_wide.command(x)
            )
        except ValueError:
            continue

        def dist(r):
            def v(t):
                a, b = t.split(".")[:2]
                return int(a) * 100 + int(b)

            return abs(v(r["version"]) - v(x["version"]))

        try:
            m = min(images[x["repo"]], key=dist)
        except ValueError:
            continue
        x.update(
            image=m["image"],
            test_command=cmd,
            historical=True,
            cohort="archive" if iid in prior else "new",
        )
        out[iid] = x
        base.add(x["base_commit"])
        patches.add(x["patch"])
        tests.add(x["test_patch"])
    return out


if __name__ == "__main__":
    dest = ROOT / "extras.json"
    if not dest.exists():
        four.write(dest, extras())
    rows = json.loads(dest.read_text())
    print(
        collections.Counter((x["cohort"], x["repo"]) for x in rows.values()), flush=True
    )
    hs.historical_results._SUPPORTED_REPOS.update(x["repo"] for x in rows.values())
    counts = collections.Counter()
    with ThreadPoolExecutor(2) as ex:
        for i, ok in enumerate(ex.map(control, rows.values(), buffersize=3)):
            counts[list(rows.values())[i]["cohort"]] += ok
            if counts["archive"] >= 35 and all(
                x["cohort"] == "archive" for x in list(rows.values())[i + 1 :]
            ):
                break
    print(counts)
