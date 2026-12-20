"""Study entry point for controls and post-submission tests.

SymPy's verbose runner appends a file status to the last result in each
file. Normalize that specific output before using the historical parser,
without changing any earlier benchmark's code or historical records.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import re
from unittest.mock import patch

import verify2_grade as grade
from verify2_run import cases, digest, once, read, require

STATUS = re.compile(
    r"^(test\w+[ \t]+(?:ok|F|E|skip))[ \t]+\[(?:OK|FAIL)\][ \t]*$", re.M
)


def normalize(output):
    return STATUS.sub(r"\1", output)


@contextmanager
def parser(root):
    path = root / "sympy-parser.json"
    if not path.exists():
        require(
            not list((root / "control").glob("sympy*.json")),
            "archive earlier SymPy controls before switching",
        )
    once(
        path,
        {
            "stage": digest(Path(__file__)),
            "parser": digest(Path(cases.ac.hs.historical_results.__file__)),
        },
    )
    module = cases.ac.hs.historical_results
    original = module.parse

    def parse(repo, body):
        return original(repo, normalize(body) if repo == cases.SY else body)

    with patch.object(module, "parse", parse):
        yield


def other(root, pool, jobs):
    count = 0
    tasks = [t for t, i in pool.items() if i["group"] == "other"]

    def screen(t):
        result = cases.screen(root, t, pool[t])
        if pool[t]["repo"] == cases.SY:
            once(
                root / "sympy" / (t + ".json"),
                dict(
                    parser=digest(root / "sympy-parser.json"),
                    control=digest(root / "control" / (t + ".json")),
                ),
            )
        return result

    (root / "sympy").mkdir(exist_ok=True)
    with ThreadPoolExecutor(jobs) as threads:
        for ok in threads.map(screen, tasks, buffersize=jobs):
            count += bool(ok)
            if count == 30:
                break
    require(count == 30, "non-Django shortfall")
    print("qualified", count, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("full", type=Path)
    p.add_argument("mode", choices=("other", "public", "full"))
    p.add_argument("--jobs", type=int, default=2)
    a = p.parse_args()
    with parser(a.root):
        pool = grade.panel.pool(a.root, a.full)
        if a.mode == "other":
            other(a.root, pool, a.jobs)
        else:
            grade.stream(a.root, pool, a.mode, a.jobs, 100)


if __name__ == "__main__":
    main()
