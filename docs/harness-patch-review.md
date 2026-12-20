# Which harness helps Astra review full Python patches?

16 December 2026 · [Per-attempt scores](harness-samples/patch-review.csv) · [Experiment manifest](harness-samples/patch-review-manifest.json) · [Earlier small-function review benchmark](harness-review.md)

**FreeHand is a reasonable lower-cost alternative to Codex for Astra reviews.** It saved 24.5% in estimated API spend and cost less on 23 of 24 matched reviews. Minimal Pi was cheapest overall. I would keep Pi if it is already set up and cost is the priority. FreeHand finished sooner than Pi in 16 of 24 pairs. Codex finished sooner than FreeHand in 16 of 24 pairs.

| Harness | Target hits | Distinct defects | Median seconds | Estimated total | Cost per hit |
|---|---:|---:|---:|---:|---:|
| FreeHand | 11/20 | 6/10 | 47.4 | $7.65 | $0.696 |
| Pi minimal | 11/20 | 6/10 | 52.5 | $7.04 | $0.640 |
| Codex CLI | 11/20 | 6/10 | 43.8 | $10.13 | $0.921 |

All three harnesses found at least one target on nine of twelve earlier patch reviews. Each reported findings on all twelve later versions. None repeated a tested failure after its correction. The 161 findings on later versions include untested issues, so this is not evidence that the reviewers had perfect precision.

### What the harness changed

| Tested defect | FreeHand | Pi | Codex |
|---|---:|---:|---:|
| Compressed grid registration | 2 | 1 | 1 |
| Conflicting value on an occupied OCR row | 0 | 0 | 0 |
| Decimal repair after the range check | 2 | 2 | 2 |
| Single-segment stroke overlooked at a junction | 2 | 2 | 2 |
| Caption bound to a disjoint column | 0 | 0 | 0 |
| Sparse scale blocks missing labels | 2 | 2 | 2 |
| Caption overlaps the wrong column | 0 | 0 | 0 |
| Initial charge subtracted from the integral | 2 | 2 | 2 |
| Underestimated horizontal uncertainty | 1 | 2 | 2 |
| Unchecked consumed charge or energy | 0 | 0 | 0 |

All three found the same six defects at least once. Combining the three reviews of a patch within each repetition lifted coverage from 11/20 to 12/20. **Four defects went undetected by every harness in both repetitions.** I would put the next effort into regression tests and different review strategies. There is little evidence for paying for a second harness running the same model on the same prompt.

One borderline FreeHand finding involved a curved trace. I replayed its example with samples of Q(V) = V² + V at 0.5 through 40.5 V recorded at 0 through 40 V. Both versions estimated a slope of 2 instead of 1, with uncertainty bounds of 0.281 and 0.327. The hidden test instead shifts a linear trace inward. Its error of 94.118 exceeded the old bound of 85.260 and was covered by the new bound of 94.118. I treated the curved example as a separate issue because it survives the fix. Counting it would give FreeHand 12/20 and leave the number of distinct targets unchanged.

The chart review history also illustrates the limits of counting alerts on controls. Several reviewers of the corrected OCR patch flagged a half-step exclusion radius that blocks sparse labels. That issue is confirmed by the following ownership patch’s hidden test. It receives credit only when reviewing the patch family assigned to that test.

### Uninterrupted first repetition

| Harness | Hits | Median seconds | Estimated total |
|---|---:|---:|---:|
| FreeHand | 5/10 | 48.0 | $3.69 |
| Pi minimal | 6/10 | 56.7 | $3.63 |
| Codex CLI | 5/10 | 45.7 | $5.06 |

The price and median time ordering held before the sleep interruption. The lead in defect count changed between rounds. With only six overlapping patch families, the observed tie does not establish equal quality on new work.

## Study design

Each harness reviewed six early versions and six later versions twice. Each repetition shuffled all 36 assignments. The runner allowed six concurrent clients. All used GPT-6.3 Astra at medium effort, through FreeHand 0.1.3, minimal Pi 1.10.0 or Codex CLI 0.177.4. The task was static inspection of the entire production diff under `src/`, with a complete post-change source tree. No Git history, commit messages, docs, tests or later changes were included in the review directories.

The prompt asked for up to five actionable findings with locations and concrete triggers, or a clean verdict. Reviewers got a suggested limit of 12 inspection commands. The recorded tool counts were 4–11 for FreeHand, 6–12 for Pi and 4–11 shell commands for Codex. All 72 logs showed access to the diff. The clients handle reads, command grouping, system prompts and caching differently. The comparison measures the combined effect of the harness and these defaults. FreeHand used Bash, Pi had read and Bash with extensions disabled, and Codex ran ephemeral with its native read-only policy. The clients were instructed to stay inside the fixture. The FreeHand shell used an offline sandbox. Pi and Codex have different filesystem and network policies.

### Historical patches

Revisions are in the local `datasheet-chart-digitizer` Git history. Both versions use the same base. Each includes all production changes between the two revisions. A later version fixes the stated targets and may still contain other bugs. Some revisions overlap across families.

| Family | Base | Earlier | Later | Diff lines, early / later | Hidden tests |
|---|---|---|---|---:|---:|
| Grid registration | `2261720` | `9baf8a7` | `9c46a16` | 513 / 774 | 1 |
| OCR, strokes and captions | `5a35ae0` | `5036fbe` | `6aeca53` | 484 / 511 | 4 |
| Sparse labels and panel ownership | `5036fbe` | `6aeca53` | `13d1569` | 101 / 123 | 2 |
| Absolute charge | `edeecbc` | `807eee2` | `4bcc26c` | 521 / 654 | 1 |
| Slope uncertainty | `4bcc26c` | `0d3516b` | `358bb9d` | 433 / 577 | 1 |
| Consumed charge and energy | `0d3516b` | `358bb9d` | `f850e20` | 394 / 522 | 1 |

The [fixture builder](../benchmarks/harness/patch_cases.py) runs the same historical test methods on both sides, using the dsdig Python environment and checking that imports come from the extracted source tree. It strips unused imports for later export APIs from the charge test module. Each retained method had to fail by assertion on the earlier code and pass on the later code. A skip, missing dependency or exception stops the experiment. Two candidate tests already passed before their fix and were dropped before live runs. Those concerned OCR position tolerance and increasing declared noise.

### What gets credit

I scored the review text against the [rubric](../benchmarks/harness/patch-grading.md) using randomized IDs and patch family, without harness or version labels. The code and the nature of the findings sometimes suggest which version was reviewed. This is a single model’s judgment of whether a finding matches a real, reproduced regression. The tests verify the regressions, while the match between a finding and a regression is interpretive.

Each reviewer has 20 opportunities to find a target across the earlier patches, covering ten distinct tests repeated twice. A report that identifies the same target on the paired later version counts as a target-specific false alarm. Other findings are outside this metric. In particular a fix can introduce the very bug the next patch addresses. An alert on the later patch is therefore insufficient to establish a false positive. The experiment cannot quantify overall precision or decide whether reviewers found all important bugs.

The [local rate card](harness-costs.md) prices fresh input, cache reads and output, including reasoning. These are estimated API-equivalent costs for subscription runs. Cost per hit includes time spent reviewing both versions, including misses. Median wall time measures individual client processes under concurrent load. The runner checks the model and effort in FreeHand request frames and Pi session events. Codex exposes aggregate usage and the requested model and effort on its command line, with no independent wire-level verification here.

## Interrupted sessions

The first repetition finished at 03:54:56 local time, before the first recorded sleep at 03:56:17. In the second repetition the Mac went through repeated sleep and wake cycles. Source files with old Git timestamps disappeared from the temporary directory during the run, including the shared fixtures. The cause of the removal is uncertain. I kept all 55 sessions that passed the source fingerprint and client checks immediately after their review.

The [recovery script](../benchmarks/harness/patch_retry.py) rebuilt the fixtures under a private directory in the user cache, checked their fingerprints and all regression outcomes against the original manifest, and rechecked the 55 completed records against their logs. Their original source trees were gone by then. The later replay used the reconstructed copies. It did not independently verify the lost files. The script allocated new sessions for 17 assignments that lacked a verified result, including eight 240-second timeouts. The nine other exclusions had a source mismatch or incomplete instrumentation. All 17 original records are identified by order in the manifest. Retries ran together after the original batch. This changes ordering, cache state and provider load. First-round numbers avoid those interruptions.

The reported costs cover the scored attempts only. Some discarded attempts lack complete usage records. The total cost of the interrupted experiment is therefore unknown.

## Reproduction

From the vibe root, run the archived comparison or replay the hidden regressions. The latter requires the dsdig checkout, its history and `.venv` at `~/dev/pv/ee/datasheet-chart-digitizer`. Use Python 3.12 or newer for the harness.

```bash
python3 -B benchmarks/harness/patch_score.py --report docs/harness-samples/patch-review.csv
python3 -B benchmarks/harness/patch_review.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_patch_review.py'
```

A fresh live run requires the [macOS client setup](../benchmarks/harness/README.md#model-and-harness-setup) and consumes quota. It writes a new private directory and prints its path.

```bash
TMPDIR="$HOME/Library/Caches" python3 -B benchmarks/harness/patch_review.py --live --repeat 2 --jobs 6 --seed 1217
```

Use the printed directory as `root`. Grade only `blind.json` according to the rubric, save the ID mapping as `grades.json` in the same private directory, then run the score join. The review transcripts, raw logs and private session data stay outside the repository.

```bash
python3 -B benchmarks/harness/patch_review.py --blind "$root"
python3 -B benchmarks/harness/patch_score.py --root "$root" --grades "$root/grades.json"
```


If an entire batch finishes with incomplete records, `python3 -B benchmarks/harness/patch_retry.py "$root"` runs each unverified assignment once and prints a new private root. It never replaces a verified answer. Use that new root for grading.

## Validation notes

1. Invalid calibration, absent usage, missing sessions and malformed grades stop scoring. Unknown results cannot become clean reviews.
2. Duplicate assignments, missing repetitions, negative finding counts and out-of-family codes are rejected. Tests include distant invalid counts as well as near misses.
3. Calibration verifies the imported package location. Replaying all twelve fixtures independently took 9.28 seconds. It returned the same source hashes and regression outcomes.
4. The manifest links Git revisions, byte fingerprints, regression outcomes and hashes of the runner, scoring code, rubric and CSV. The archived report rechecks the CSV digest, completeness and prices using the local rate card.
5. The runner uses fresh sessions and work directories. The recovery manifest lists replacements separately, preserving failed attempts in the original directory.
6. Client-level checks differ by harness. Codex lacks a request-level trace here. The cost estimates exclude attempts with no verified result.
7. Every earlier patch has at least one failing, reproducible test. The negative reporting tests include an entire missing repetition, a duplicate row, NaN duration and a substituted price.
8. The grader measures whether the review identified the reproduced behavior. Changing the number of warnings alone cannot earn a hit.
