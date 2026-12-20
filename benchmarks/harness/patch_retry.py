"""One fresh attempt for incomplete sessions. Never overwrite the original batch."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import secrets
import shutil

import patch_cases
import tempfile

import patch_review
import run
from paired_export import check


def retry(original):
    manifest = run.read(original / "manifest.json")
    check("retries" not in manifest, "already retried")
    for filename, digest in manifest["sha256"].items():
        check(
            sha256((run.HERE / filename).read_bytes()).hexdigest() == digest,
            "source changed",
        )
    # Read every record before allocating any new run. Missing records may still be in flight.
    jobs = manifest["jobs"]
    rows = [run.read(original / job["id"] / "record.json") for job in jobs]
    check(any("error" in row for row in rows), "no incomplete sessions")
    root = Path(
        tempfile.mkdtemp(prefix="patch-retry-", dir=Path.home() / "Library/Caches")
    ).resolve()
    print(root, flush=True)
    check(
        patch_cases.prepare(root / "fixtures") == manifest["fixtures"],
        "reconstruction mismatch",
    )
    manifest["reconstructed_for_replay"] = []
    failures = []
    replacements = []
    for job, row in zip(jobs, rows, strict=True):
        check(all(row[k] == v for k, v in job.items()), "identity")
        d = original / job["id"]
        if "error" in row:
            rc, wall = run.read(d / "result")
            failures.append(
                dict(
                    order=job["order"],
                    client=job["client"],
                    returncode=rc,
                    wall_s=wall,
                    error=row["error"],
                )
            )
            job["id"] = secrets.token_hex(5)
            replacements.append(job)
        else:
            # A completed record means the original post-session hash check passed.
            # Preserve the logs and mark any subsequent source loss explicitly.
            dst = root / job["id"]
            digest = manifest["fixtures"][job["patch"]]["sha256"]
            fixture = root / "fixtures" / job["patch"]
            if patch_cases.fingerprint(d / "work") != digest:
                check(
                    (d / "work/change.diff").read_bytes()
                    == (fixture / "change.diff").read_bytes(),
                    "lost or modified diff",
                )
                check(
                    not any(f.is_file() for f in (d / "work/src").rglob("*")),
                    "partial or modified source tree",
                )
                manifest["reconstructed_for_replay"].append(job["order"])
            shutil.copytree(
                d, dst, ignore=lambda path, names: ["work"] if Path(path) == d else []
            )
            shutil.copytree(fixture, dst / "work")
            (dst / "work/.tmp").mkdir()
            check(
                patch_review.inspect(dst, job, digest)[0] == row,
                "original record mismatch",
            )
    manifest["retries"] = failures
    manifest["sha256"]["patch_retry.py"] = sha256(
        Path(__file__).read_bytes()
    ).hexdigest()
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2))

    def dispatch(job):
        return patch_review.launch(
            root, job, manifest["fixtures"][job["patch"]]["sha256"]
        )

    with ThreadPoolExecutor(manifest["options"]["jobs"]) as pool:
        results = list(pool.map(dispatch, replacements))
    check(all("error" not in r for r in results), "incomplete retry")
    patch_review.blind(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    retry(parser.parse_args().original.resolve())
