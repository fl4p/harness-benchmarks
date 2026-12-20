# Historical repairs for worker benchmarks

18 December 2026 · [Task catalog](../benchmarks/harness/historical_repairs.json) · [Per-task controls](harness-samples/historical-calibration.csv) · [Run fingerprints](harness-samples/historical-calibration.json)

**36 real Python issues across four repositories passed both controls.** All 75 designated regression tests failed or errored on their original source and passed with the historical fixes. The 1,582 preservation checks passed on both versions. Counts are task–test pairs. Some tasks exercise the same existing tests.

This suite follows the [worker instruction experiment](harness-worker-brief.md). We wanted repairs with more room to distinguish worker strategies. Fourteen historical fixes changed multiple Python source files. Eleven tasks carry a SWE-bench estimate of one to four hours for a human. No model attempted these repairs during calibration. The [follow-up FreeHand experiment](harness-repair-effort.md) compares low effort, high effort and one conditional high-effort revision on these 36 tasks.

| Repository | Repairs | Multi-file fixes | 1–4 hour tasks | Regression checks | Preservation checks |
|---|---:|---:|---:|---:|---:|
| Django | 15 | 6 | 7 | 32 | 1,008 |
| pytest | 3 | 1 | 0 | 13 | 82 |
| Sphinx | 9 | 4 | 2 | 11 | 163 |
| SymPy | 9 | 3 | 2 | 19 | 329 |
| **Total** | **36** | **14** | **11** | **75** | **1,582** |

## Selection and scope

I screened 93 distinct issues from the local SWE-bench Verified snapshot. I excluded the [nine previously studied tasks](harness-swebench-bench.md), looked for multi-file changes, documented regressions and higher human effort estimates, then selected tasks with a clean replay in the available environments. Of the remaining difficulty labels in the selected set, 24 are 15 minutes to one hour and one is under 15 minutes. Selection used historical metadata and test outcomes, with no worker scores.

The catalog flags three examples where the issue explicitly compares behavior across versions.

- Django 11999 covers a custom field display method that worked in 2.1 and stopped working in 2.2.
- pytest 5840 covers a change in import path casing between 5.1.1 and 5.1.2. The offline checks run on Linux, so this gives partial coverage of the original Windows report.
- SymPy 20590 covers the unexpected appearance of an instance dictionary after 1.6.2. The added test checks immutability on the base class.

Django 13121 spans duration arithmetic in the ORM and three backend modules. Sphinx 10673 spans the table-of-contents directive, collector and adapter. The file counts describe historical changes. A different implementation can pass with fewer files.

Each issue uses its original problem statement, Git base commit and upstream test patch. No artificial defects were introduced. The catalog pins eight local ARM64 SWE-bench images by immutable ID and records the corresponding registry references. They supply repository history and dependencies for multiple tasks, so package versions can differ from official per-task environments. Generated package metadata can remain from the runtime image. The test target is the selected modules, with SQLite for Django. The suite favors tasks that replay offline, covers only Python, and contains public issues that a model may have seen before. Treat it as a paired local comparison. It cannot establish an official SWE-bench score, production success rate or model ranking.

## Reproduce the controls

Run from the repository root on the ARM64 host with a running Podman machine, the eight local images, DuckDB CLI, Python and the existing harness dependencies. The default Parquet path is in [the runner](../benchmarks/harness/swebench_bench.py). Supply `--parquet PATH` for another copy with the same SHA-256. The runner reports the pinned reference if an image is missing. Both commands below stay local and make no model requests.

```bash
/bin/bash -e -o pipefail <<'BASH'
work=$(mktemp -d)
echo "$work"
python3 -B benchmarks/harness/swebench_bench.py \
  --tasks historical --calibrate --jobs 4 --out "$work/controls"
python3 -B benchmarks/harness/swebench_bench.py \
  --tasks historical --in-container --arms freehand-compact-both \
  --out "$work/schedule"
BASH
```

The first command writes `calibration.csv` and `calibration.json` in a fresh directory. The second builds a dry schedule and checks routing for the selected arm. It needs the local delegate configuration. A live run requires an explicit `--live` in a separate directory. Use `--resume DIR` with the original settings for interrupted trials. The legacy host rebuild cannot recover interrupted container trials and is disabled for this suite.

## Scoring and safeguards

1. **Missing evidence.** Every task needs two nonempty, disjoint test lists. An unchanged base must exit 1 with each regression explicitly failing or erroring and each preservation check passing. A repair needs a nonempty source patch, successful application of both patches, exit 0 and explicit passes for all listed tests. Detected test edits disqualify a submission.
2. **Worse results.** Missing, skipped, duplicate or ambiguous results cannot count as a pass. A similarly named test cannot satisfy another test. A nonzero process exit defeats even a complete pass list.
3. **Preconditions.** The worker and grader each start in a fresh offline container. They check out the pinned commit, reconstruct its tracked files, compare the Git tree hash and create a single base commit without the donor history. Only the grader applies the held-out tests. The worker prompt excludes the reference and test diffs.
4. **Inputs and code.** The dataset hash binds the original issues, source fixes and tests. The catalog pins commits and images. The calibration report fingerprints the catalog, runner, checkout, grading and parsing code, plus the CSV.
5. **Persistence.** Calibration always uses a new directory. Failed pairs leave diagnostic JSON and a failing exit code. A changed effort setting was rejected on resume. Grader setup errors remain retryable and suppress the live score summary.
6. **Evidence.** The linked CSV records counts, exit codes and elapsed seconds for each pair. A dry schedule has no model outcome. In this run the 72 controls took 128.579 seconds at four-way concurrency, with other local checks running. Ten parser passes over 72 exploratory logs gave a median of 0.074 ms per log.
7. **Known failures.** The original sources reproduced all 75 regressions. A malformed Sphinx patch failed application before tests. The regression tests also exercise missing test output, bad exits, interrupted grading and duplicate identities.
8. **Fix validation.** A first checkout audit found that ordinary Git staging omitted tracked files matching ignore patterns in all nine Sphinx trees. Staging the original tracked-file list restored those fixtures. The final independent audit compared all 36 worker trees with the original Git trees, checked a clean working directory and one reachable commit, and verified the original commit object was unavailable. The harness suite passed 237 tests.

The [replay code](../benchmarks/harness/historical_suite.py) uses the [result parser](../benchmarks/harness/historical_results.py). This grader assumes ordinary cooperative submissions. It does not defend against deliberate test-output forgery.
