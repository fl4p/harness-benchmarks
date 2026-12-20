"""Historical multi-file snapshots with private regression tests and corrected controls."""

import io
import json
import random
import subprocess
import tarfile
import tempfile

import fresh_cases
import history_cases
import history_fixtures as history

# Narrow the topic without describing the regression, reproducer or correction.
PYTHON = {
    "mlcc-powers": (
        "mlcc_vector paper_line_marker axis_calibration",
        "axis labels and calibration of vector MLCC plots",
    ),
    "gutter": (
        "crop_transform finder_caption_geometry find_charts",
        "how the body-diode crop and plot hint handle rotated text",
    ),
    "paper-export": (
        "paper_line_marker axis_calibration",
        "the integrity of reported and exported line-and-marker data when evidence is incomplete",
    ),
    "fused-grid": (
        "gridline_anchor capacitance_grid_anchor axis_calibration",
        "whether raster grid anchoring can silently accept a displaced rule in the presence of plotted data",
    ),
    "status": (
        "rdson_temperature rdson_current gate_charge",
        "whether the RDS(on) temperature extraction accounts for every matched diagram when panel evidence is inconclusive",
    ),
    "dashes": (
        "chart_classifier axis_title_identity rdson_current rdson_temperature",
        "how RDS(on) temperature and current title matching handles typography across vendors",
    ),
}
FIRMWARE = {
    "late": (
        "4ea6f591",
        "after two releases: cap",
        "output limiting across delayed cell telemetry and voltage loop transitions",
    ),
    "hold": (
        "bca044cc",
        "-0.83 A raises vpack_pin",
        "whether partial hold avoids deliberately draining the pack during daylight while covering loads above its configured charge ceiling",
    ),
}
TASKS = {**PYTHON, **FIRMWARE}
TARGETS = {
    "mlcc-powers": ["power"],
    "gutter": ["frame", "band"],
    "paper-export": ["axis", "vertices", "unbound"],
    "fused-grid": ["center"],
    "status": ["silent"],
    "dashes": ["title"],
    "late": ["halve"],
    "hold": ["drain"],
}


def brief(name):
    focus = TASKS[name][-1]
    return (
        f"Perform an independent static correctness review of {focus}. "
        "Review the supplied production snapshot. Follow relevant definitions and call sites across files. "
        "Dependencies outside these files are unavailable. Use read-only Bash inspection only. "
        "Do not execute the project. Give up to three concrete actionable defects in at most 180 words total. "
        "For each, identify file and function, trigger, faulty behavior and consequence. "
        "Avoid speculation and style comments. If none are found, return exactly CLEAN."
    )


def plan():
    rng = random.Random(121429)
    order = {name: rng.randrange(2) for name in TASKS}
    inputs = [(name, f) for name in TASKS for f in [0, 1]]
    rng.shuffle(inputs)
    jobs = []
    for name, f in inputs:
        arms = ["native", "native-investigate"]
        if order[name] ^ f:
            arms.reverse()
        for arm in arms:
            jobs.append(
                dict(
                    suite="controls",
                    task=name,
                    repeat=1,
                    arm=arm,
                    fixed=f,
                    order=len(jobs) + 1,
                )
            )
    return jobs


def git(*args):
    return subprocess.check_output(["git", "-C", fresh_cases.FUGU, *args])


def firmware_probe(name, revision, fixed):
    fix, marker, _ = FIRMWARE[name]
    with tempfile.TemporaryDirectory() as tmp:
        for rev, tree in ((revision, "src"), (fix, "test/host-stub")):
            with tarfile.open(fileobj=io.BytesIO(git("archive", rev, tree))) as tar:
                tar.extractall(tmp, filter="data")
        subprocess.run(
            [
                "clang++",
                "-std=gnu++20",
                "-fexceptions",
                "-DMOCK=1",
                "-Itest/host-stub",
                "-Itest/host-stub/arduino-shim",
                "-Isrc",
                "test/host-stub/charger-term-test.cpp",
                "src/conf/conf.cpp",
                "-o",
                "run",
            ],
            cwd=tmp,
            env={"HOME": tmp, "PATH": "/usr/bin:/bin", "TMPDIR": tmp},
            capture_output=True,
            check=True,
            timeout=180,
        )
        r = fresh_cases.run_probe(["./run"], tmp)
        output = r.stdout + r.stderr
        if fixed:
            ok = r.returncode == 0 and "all passed" in output
        else:
            ok = r.returncode == 1 and "FAIL: " + marker in output
        if not ok:
            raise ValueError(
                (
                    name,
                    fixed,
                    r.returncode,
                    [line for line in output.splitlines() if "FAIL:" in line][:4],
                )
            )
        return [s.strip() for s in output.splitlines() if "FAIL:" in s]


def materials(name, fixed):
    if name in FIRMWARE:
        fix = FIRMWARE[name][0]
        rev = fix if fixed else fix + "^"
        files = {
            p: git("show", rev + ":" + p)
            for p in ("src/charge/charger.h", "src/lf_tasks.cpp", "src/control/mppt.h")
        }
        return git("rev-parse", rev).decode().strip(), files
    _, fix, _ = next(x for x in history_cases.CASES if x[0] == name)
    rev = fix if fixed else fix + "^"
    paths = [
        "src/datasheet_chart_digitizer/" + p + ".py" for p in PYTHON[name][0].split()
    ]
    # The shared normalizer was added by the dashes fix.
    if name == "dashes" and fixed:
        paths.append("src/datasheet_chart_digitizer/text_dashes.py")
    return history.git("rev-parse", rev).decode().strip(), {
        p: history.git("show", rev + ":" + p) for p in paths
    }


def work(d, j):
    # The reviewer sees an opaque name, never the revision or its label.
    return d / "cases" / f"{(j['order'] - 1) // 2:03d}"


def prepare(d):
    records = {}
    for entry in history_cases.CASES:
        if entry[0] in PYTHON:
            records[entry[0]] = history.calibrate(entry)
    for j in plan()[::2]:
        name, fixed = j["task"], j["fixed"]
        rev, files = materials(name, fixed)
        if name in FIRMWARE:
            records.setdefault(name, {})[str(fixed)] = firmware_probe(name, rev, fixed)
        root = work(d, j)
        root.mkdir(parents=True)
        history.write(root, files)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (d / "calibration.json").write_text(json.dumps(records, indent=2))


def verify(d):
    for j in plan()[::2]:
        root = work(d, j)
        revision, files = materials(j["task"], j["fixed"])
        paths = {
            p.relative_to(root).as_posix(): p
            for p in root.rglob("*")
            if ".git" not in p.relative_to(root).parts and p.is_file()
        }
        if set(paths) != set(files) or any(
            p.is_symlink() or p.read_bytes() != files[k] for k, p in paths.items()
        ):
            raise ValueError("Changed case " + revision)
