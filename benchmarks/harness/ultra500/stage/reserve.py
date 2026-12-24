import pool
from schedule500 import load, ROOT, json
from concurrent.futures import ThreadPoolExecutor
from collections import Counter

load()
pool.ROOT = ROOT / "reserves"
m = json.loads((ROOT / "available.json").read_text())
cases = {
    k: x
    for k, x in m.items()
    if not (x["repo"] == "scikit-learn/scikit-learn" and x["version"].startswith("0."))
    and not (x["repo"] == "astropy/astropy" and int(x["version"][0]) < 4)
}
cases = dict(sorted(cases.items(), key=lambda z: z[0].startswith("django__")))
print(Counter(x["repo"] for x in cases.values()), flush=True)


def grade(x):
    if (ROOT / "HOLD").exists():
        raise SystemExit("paused")
    return pool.control(x)


with ThreadPoolExecutor(2) as ex:
    flags = list(ex.map(grade, cases.values(), buffersize=3))
print(Counter(x["repo"] for x, v in zip(cases.values(), flags, strict=True) if v))
