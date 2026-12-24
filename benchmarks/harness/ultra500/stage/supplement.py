"""Reconstruct the last two candidate pools without changing the historical grading rules."""

import argparse
import pool
from schedule500 import load
from pool import (
    ROOT,
    SAMPLES,
    json,
    swe,
    hs,
    eligible,
    random,
    re,
    subprocess,
    four,
    control,
    ThreadPoolExecutor,
)
import rules_wide

parser = argparse.ArgumentParser()
parser.add_argument("group", choices=("large", "other"))
parser.add_argument("--screen", action="store_true")
args = parser.parse_args()
large = args.group == "large"
a, b = load()
rows = a | json.loads((ROOT / "expanded/extras.json").read_text())
prior = set(rows)
for path in SAMPLES.glob("*.csv"):
    if not any(
        n in path.name
        for n in ("roster", "screen", "control", "diagnostic", "calibration", "manual")
    ):
        prior.update(re.findall(r"[\w-]+__[\w-]+-\d+", path.read_text()))
ids = [
    i["instance_id"]
    for i in json.loads(
        subprocess.check_output(
            [
                "duckdb",
                "-json",
                "-c",
                f"select instance_id from '{ROOT}/full.parquet' order by instance_id",
            ]
        )
    )
]
ids = sorted(set(ids) - prior)
random.Random(212122).shuffle(ids)
cases = swe.load_instances(ROOT / "full.parquet", ids)
fields = ["base_commit", "patch", "test_patch", "problem_statement"]
if large:
    used = {x[f] for x in rows.values() for f in fields}
else:
    used = {
        x[f]
        for k, x in rows.items()
        if json.loads((ROOT / "expanded/controls" / k / "control.json").read_text())[
            "ok"
        ]
        for f in fields
    }
    used.update(
        {
            x[f]
            for x in json.loads((ROOT / "large/pool.json").read_text()).values()
            for f in fields
        }
    )
available = [
    x for x in cases.values() if eligible(x) and not any(x[f] in used for f in fields)
]
out = {}
for x in available:
    repo = x["repo"]
    if large and len(x["pass_to_pass"]) <= 450:
        continue
    if repo not in (
        "django/django",
        "sympy/sympy",
        "sphinx-doc/sphinx",
        "pydata/xarray",
        "astropy/astropy",
        "matplotlib/matplotlib",
        "scikit-learn/scikit-learn" if large else "pytest-dev/pytest",
    ):
        continue
    try:
        cmd = (
            hs.command(x)
            if repo in ("django/django", "sympy/sympy", "sphinx-doc/sphinx")
            else rules_wide.command(x)
        )
    except ValueError:
        continue
    if any(x[f] in used for f in fields):
        continue

    def ver(v):
        return tuple(map(int, v.split(".")[:2]))

    m = min(
        [v for v in rows.values() if v["repo"] == repo],
        key=lambda v: tuple(
            abs(i - j) for i, j in zip(ver(v["version"]), ver(x["version"]))
        ),
    )
    out[x["instance_id"]] = dict(
        x, test_command=cmd, image=m["image"], cohort="new", historical=True
    )
    used.update(x[f] for f in fields)
pool.ROOT = ROOT / args.group
if not args.screen:
    print(
        "Reproduced candidate pool:",
        out == json.loads((pool.ROOT / "pool.json").read_text()),
        len(out),
    )
    raise SystemExit
pool.ROOT.mkdir(exist_ok=True)
four.write(pool.ROOT / "pool.json", out)
hs.historical_results._SUPPORTED_REPOS.update(x["repo"] for x in out.values())
with ThreadPoolExecutor(5) as ex:
    list(
        ex.map(
            control,
            sorted(out.values(), key=lambda x: x["repo"] != "django/django"),
            buffersize=8,
        )
    )
