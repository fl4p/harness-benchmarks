"""Fresh dsdig regressions, one visible failure and disjoint withheld tests."""

import json
from pathlib import Path
import subprocess
import tempfile

import worker_replay as r
import repair
from revision_split import split

TASKS = json.loads(Path(__file__).with_suffix(".json").read_text())
PUBLIC = "tests/test_public.py"


def fixture(key):
    case = TASKS[key]
    rev = case["revision"]
    name = case["module"]
    module = "tests/test_" + name + ".py"
    tests = r.h.tests(rev, name)[0][module]
    pub, hidden = {case["public"]}, set(case["hidden"])
    visible = split(tests, pub, hidden)
    withheld = split(tests, hidden, pub)
    if any(n.encode() in visible for n in hidden) or b"/Users/" in visible:
        raise ValueError(f"{key} inspect public material")

    def tree(rev):
        return {
            **{k: v for k, v in r.h.snapshot(rev).items() if k.startswith("src/")},
            "tests/__init__.py": b"",
            PUBLIC: visible,
        }

    extra = ({module: withheld}, list(case["hidden"]))

    def grade(files):
        return {
            k: v == "passed" for k, v in r.h.outcomes(r.h.execute(files, extra)).items()
        }

    return r.cases.Fixture(
        key,
        "dsdig",
        "repair",
        rev,
        rev,
        case["brief"]
        + " Edit only .py files under src/. Work offline with the installed project Python. Preserve existing behavior outside the fix.",
        tree(rev + "^"),
        tree(rev),
        lambda n: n.startswith("src/") and n.endswith(".py"),
        grade,
        r.h.fingerprint(extra[0]),
    )


def python(base):
    return str(base / "env/bin/python")


def public(base, work):
    return repair.Check(work, work, r.route("fh-high"), python(base), PUBLIC)


def calibrate(base, key):
    f = fixture(key)
    meta = dict(
        starter=r.h.fingerprint(f.starter),
        tests=f.tests,
        brief=f.brief,
        good=f.evaluate(f.reference),
        bad=f.evaluate(f.starter),
    )
    r.validate(f, meta)
    with tempfile.TemporaryDirectory(dir=base) as t:
        for i, files in enumerate([f.starter, f.reference]):
            work = Path(t) / str(i)
            r.h.write(work, files)
            subprocess.run(["git", "init", "-q"], cwd=work, check=True)
            result = public(base, work).run()
            if bool(result.failure) != (i == 0):
                raise ValueError(f"Bad public calibration {key}")
            if i == 0:
                meta["suite"] = result.suite
            elif meta["suite"] != result.suite:
                raise ValueError(f"Changed inventory {key}")
    r.save(base / (key + ".fresh"), meta)
    print(key, len(meta["bad"]), flush=True)
