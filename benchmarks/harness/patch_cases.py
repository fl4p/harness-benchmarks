"""Reconstruct complete historical production patches and replay hidden regression tests."""

from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import time

REPO = Path.home() / "dev/pv/ee/datasheet-chart-digitizer"


@dataclass(frozen=True)
class Patch:
    name: str
    base: str
    before: str
    after: str
    test_file: str
    targets: tuple[str, ...]


CORPUS = "test_corpus_fix_review_findings"
CHARGE = "test_output_charge"
PATCHES = (
    Patch(
        "registration",
        "2261720",
        "9baf8a7",
        "9c46a16",
        "test_grid_check_guard",
        ("test_compressed_registration_is_refused",),
    ),
    Patch(
        "recovery",
        "5a35ae0",
        "5036fbe",
        "6aeca53",
        CORPUS,
        (
            "test_fill_in_does_not_refill_an_occupied_label_row",
            "test_decimal_loss_repairs_out_of_range_reads",
            "test_stroke_merge_refuses_a_junction_with_a_single_segment_branch",
            "test_sibling_recovery_does_not_bind_a_disjoint_column",
        ),
    ),
    Patch(
        "ownership",
        "5036fbe",
        "6aeca53",
        "13d1569",
        CORPUS,
        (
            "test_fill_in_recovers_every_missing_row_between_two_read_ticks",
            "test_sibling_recovery_binds_the_grid_over_the_caption_centre",
        ),
    ),
    Patch(
        "origin",
        "edeecbc",
        "807eee2",
        "4bcc26c",
        CHARGE,
        ("test_known_bad_missing_initial_charge_is_caught_absolutely",),
    ),
    Patch(
        "uncertainty",
        "4bcc26c",
        "0d3516b",
        "358bb9d",
        CHARGE,
        ("test_horizontal_error_bound_covers_the_true_slope",),
    ),
    Patch(
        "integrals",
        "0d3516b",
        "358bb9d",
        "f850e20",
        CHARGE,
        ("test_known_bad_curves_that_misstate_consumed_q_or_e",),
    ),
)


def git(*args):
    return subprocess.check_output(["git", "-C", str(REPO), *args])


def fingerprint(work):
    h = hashlib.sha256()
    for f in sorted(work.rglob("*")):
        if f.is_symlink():
            raise ValueError(f"unexpected symlink {f}")
        if f.is_file() and ".tmp" not in f.relative_to(work).parts:
            h.update(f.relative_to(work).as_posix().encode() + b"\0")
            h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def build(case, fixed, work):
    work.mkdir(parents=True)
    head = case.after if fixed else case.before
    data = git("archive", head, "src")
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(work, filter="data")
    diff = git(
        "diff",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--no-prefix",
        case.base,
        head,
        "--",
        "src",
    )
    if not diff.startswith(b"diff --git "):
        raise ValueError("empty patch")
    (work / "change.diff").write_bytes(diff)
    return dict(
        base=git("rev-parse", case.base).decode().strip(),
        revision=git("rev-parse", head).decode().strip(),
        lines=len(diff.splitlines()),
        sha256=fingerprint(work),
    )


# Run only named unittest methods. Drop imports exclusive to later export tests
# so the earlier revisions can load the exact same numerical regression methods.
PROBE = """
import inspect,json,sys,unittest
from pathlib import Path
sys.path[:0] = ['src', '.']
import datasheet_chart_digitizer as package
assert Path(package.__file__).resolve().is_relative_to(Path('src').resolve())
import hidden
out={}
for name in sys.argv[1:]:
    cls, = [c for c in vars(hidden).values() if inspect.isclass(c)
            and issubclass(c,unittest.TestCase) and name in vars(c)]
    result=unittest.TestResult()
    cls(name).run(result)
    if result.errors or result.skipped or result.testsRun!=1 or result.expectedFailures or result.unexpectedSuccesses:
        raise RuntimeError((name,result.errors,result.skipped))
    out[name]=[next(line for line in msg.splitlines() if line.startswith('AssertionError')) for _,msg in result.failures]
print(json.dumps(out))
"""


def calibrate(case, fixed, work):
    test = git("show", f"{case.after}:tests/{case.test_file}.py").decode()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "src").symlink_to(work / "src")
        if case.test_file == CHARGE:
            for symbol in (
                "file_sha256",
                "producer_sha256",
                "read_points_csv",
                "evidence_sha256",
            ):
                test = test.replace(f"    {symbol},\n", "")
            test = test.replace(
                "from test_coss_dslib import _good_row, _write_points_csv", ""
            )
        if case.test_file == "test_grid_check_guard":
            (folder / "tests").mkdir()
            (folder / "tests/__init__.py").touch()
            (folder / "tests/test_gridline_anchor.py").write_bytes(
                git("show", f"{case.after}:tests/test_gridline_anchor.py")
            )
        (folder / "hidden.py").write_text(test)
        result = subprocess.run(
            [str(REPO / ".venv/bin/python"), "-I", "-B", "-c", PROBE, *case.targets],
            cwd=folder,
            env={"PATH": "/bin:/usr/bin", "HOME": tmp, "OPENBLAS_NUM_THREADS": "1"},
            text=True,
            capture_output=True,
            timeout=60,
        )
        if result.returncode:
            raise RuntimeError(result.stderr)
        verdict = json.loads(result.stdout)
        if list(verdict) != list(case.targets):
            raise ValueError("missing tests")
        for name, errors in verdict.items():
            if (
                fixed
                and errors
                or not fixed
                and (len(errors) != 1 or "AssertionError" not in errors[0])
            ):
                raise ValueError((case.name, fixed, name, errors))
        return verdict


def prepare(root):
    records = {}
    for case in PATCHES:
        for fixed in (False, True):
            key = f"{case.name}-{int(fixed)}"
            work = root / key
            meta = build(case, fixed, work)
            meta["failures"] = calibrate(case, fixed, work)
            records[key] = meta
            print(key, meta["lines"], meta["failures"], flush=True)
    return records


if __name__ == "__main__":
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        prepare(Path(tmp))
    print("seconds", time.monotonic() - start)
