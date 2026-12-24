from schedule500 import load
from pool import (
    SAMPLES,
    ROOT,
    json,
    swe,
    hs,
    eligible,
    random,
    re,
    collections,
    subprocess,
)
import rules_wide

a, b = load()
rows = a | b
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
used = {x[f] for x in rows.values() for f in fields}
groups = collections.defaultdict(list)
images = collections.defaultdict(set)
for x in rows.values():
    images[x["repo"]].add(x["image"])
for k in ids:
    x = cases[k]
    if (
        not eligible(x)
        or len(x["pass_to_pass"]) > 450
        or any(x[f] in used for f in fields)
        or not images[x["repo"]]
    ):
        continue
    try:
        cmd = (
            hs.command(x)
            if x["repo"]
            in {
                "sympy/sympy",
                "sphinx-doc/sphinx",
                "pytest-dev/pytest",
                "django/django",
            }
            else rules_wide.command(x)
        )
    except ValueError:
        continue
    x.update(test_command=cmd, cohort="new", historical=True)
    groups[x["repo"]].append(k)
out = {}
for repo, keys in groups.items():
    for img in sorted(images[repo]):
        lines = subprocess.check_output(
            [
                "podman",
                "run",
                "--rm",
                "--network=none",
                "--pull=never",
                "-i",
                "--entrypoint",
                "/bin/bash",
                img,
                "-ec",
                "cd /testbed && git cat-file --batch-check",
            ],
            input="".join(cases[i]["base_commit"] + "\n" for i in keys),
            text=True,
        )
        for k, line in zip(keys, lines.splitlines(), strict=True):
            x = cases[k]
            if " commit " not in line or any(x[f] in used for f in fields):
                continue
            used.update(x[f] for f in fields)
            out[k] = dict(x, image=img)
print(collections.Counter(x["repo"] for x in out.values()))
with (ROOT / "available.json").open("x") as f:
    json.dump({k: out[k] for k in ids if k in out}, f)
