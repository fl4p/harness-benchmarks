# Does an extra verification instruction improve FreeHand repairs?

18 December 2026 · [180 trials](harness-samples/brief.csv) · [Manifest](harness-samples/brief.json) · [Reproduction](#reproduction) · [Follow-up benchmark with 36 historical repairs](harness-historical-repairs.md)

**Keep the stock compact-both prompt for routine workers.** Adding a general instruction to check callers, compatibility and a boundary case bought one additional verified repair across 90 pairs. It increased estimated cost per verified repair by **23.4%**, tool calls by **16.5%** and median client time by **43.1%**. I left production settings unchanged.

| Measure | Stock | Extra instruction |
|---|---:|---:|
| Public suite passed | 90/90 | 90/90 |
| Verified repairs | 80/90 | 81/90 |
| Estimated total USD | 0.5066 | 0.6329 |
| USD per verified repair | 0.00633 | 0.00781 |
| Median seconds per run | 14.0 | 20.0 |
| Summed client minutes | 39.2 | 53.0 |
| Tool calls | 552 | 643 |
| Model requests | 615 | 682 |
| Total input tokens | 5,819,426 | 8,650,159 |
| Cached input | 3,936,174 | 6,405,566 |
| Uncached input | 1,883,252 | 2,244,593 |
| Output including reasoning | 353,766 | 461,579 |
| Reasoning within output | 202,891 | 266,121 |

Every verified repair had to pass both test groups and stay within the permitted source files. One extra-instruction patch left bytecode behind and also failed its hidden suite. Counting functional outcomes alone gives the same totals.

## What drove the result

| Repository | Verified stock → extra | USD/verified stock → extra | Median seconds stock → extra | Tools stock → extra |
|---|---:|---:|---:|---:|
| dsdig, historical | 21 → 21 / 30 | 0.01708 → 0.02069 | 46.6 → 56.6 | 289 → 331 |
| KiKit Packer, seeded | 30 → 30 / 30 | 0.00257 → 0.00341 | 12.9 → 15.5 | 139 → 170 |
| dcdc-tools, seeded | 29 → 30 / 30 | 0.00244 → 0.00319 | 10.5 → 15.0 | 124 → 142 |

The only different verdict was the third dcdc-tools ranking repair. Stock dropped empty evidence tiers when no candidates qualified. The reference keeps both tiers empty. Both visible examples had candidates in both tiers. The extra instruction's patch preserved the return shape. One result cannot identify its cause.

The three historical misses repeated across all six attempts each. I rechecked the individual failing methods on the archived patches.

- **`below`** missed the preceding frame for a caption squeezed between two plots. One patch also broke two legacy cases.
- **`plateau`** left deviations when multiple small excursions crossed a flat segment in opposite directions.
- **`pairs`** exposed an ambiguity in my assignment. I wrote “Mark Ciss chart_rejected if the chart fails.” The reference uses `rejected` as the status and `chart_rejected` as the reason. All six patches used the latter as a status. Omitting that task gives 80/87 versus 81/87 and $0.00594 versus $0.00752 per verified repair. The published scores retain the task.

For a known caller dependency, specify the concrete behavior or supply a focused example. For instance, tell the worker that an empty candidate set still produces two empty tiers. This is a recommendation based on the observed misses. We did not benchmark custom issue rewrites here.

## How strong is the evidence?

Stock and extra both passed 80 matched trials and both failed nine. Only one favored the extra instruction. By round, stock passed 27, 27 and 26 out of 30. Extra passed 27 in every round. An exact two-sided sign-flip test on **30 task-level differences** gave p = 1.0. There is little information on reliability differences, especially with 119/120 seeded runs passing. We cannot conclude equivalent quality.

The cost penalty was more consistent. The extra instruction cost more on 22 of 30 tasks and in every round. Even removing `neighbour`, the largest contributor to the cost difference, it cost 18.8% more in total. The share of cached input rose from 67.6% to 74.1%, but the workers still consumed 361,341 more uncached input tokens and 107,813 more output tokens. Extra output accounted for about $0.065 of the $0.126 difference.

| Extra relative to stock | Observed | 95% paired bootstrap interval |
|---|---:|---:|
| Total estimated cost | +24.9% | +9.8% to +42.3% |
| Estimated cost per verified repair | +23.4% | +8.4% to +40.6% |
| Summed client time | +35.3% | +14.1% to +64.7% |
| Median client time | +43.1% | +18.5% to +58.1% |
| Tool calls | +16.5% | +4.6% to +29.4% |
| Output tokens | +30.5% | +15.0% to +47.2% |

[The bootstrap](../benchmarks/harness/brief_uncertainty.py) resamples ten tasks per repository with replacement, retaining both arms and all three repetitions, for 10,000 draws. These intervals describe variation within this selected mix. Related tasks, shared source, the easy seeded cases and concurrent execution limit generalization. The three repetitions often generated identical code on seeded tasks. All 60 historical submissions had distinct file hashes.

USD estimates use the same local Fireworks tariff as the prior study, per million tokens at $0.15 uncached input, $0.003 cached and $0.60 output including reasoning. The 180 benchmark calls cost an estimated $1.1394. Three separate implementation handoffs for fixture preparation and reporting added $0.0997 outside the comparison. These amounts are estimates from metered usage. No invoice data was used.

## What changed

Both arms received the same issue, source snapshot, instruction to edit Python source only, and two runnable public pytest examples upfront. The treatment appended this single sentence to the assignment before the common test command.

> Check how existing callers use the changed code, preserve return types and backward compatibility, and verify a boundary case beyond the examples.

The FreeHand compact-both system prompt stayed unchanged. Every trial started a fresh client with Fireworks Standard DeepSeek 1214 low, Bash offline, no memory and a private copy of the project. Each client had one attempt without review, retries or an overall timeout. The experiment measures the combined instruction. It does not isolate any clause or establish which checks a worker actually ran.

I randomized task order separately within each repository and round, and alternated which arm was submitted first, five each per block. Pairs could overlap. Repository blocks used 12, 6 and 5 concurrent slots for dsdig, KiKit and dcdc-tools, respectively, and partly overlapped. Task composition, provider contention and shared prefix caching can affect timings. Seconds measure client duration, excluding queueing and independent grading.

## What the tasks cover

| Repository | Repairs | Public tests | Hidden tests | Source |
|---|---:|---:|---:|---|
| dsdig | 10 | 20 | 27 | [Historical fixes](../benchmarks/harness/brief_dsdig.json) from distinct commits, starting at each parent revision |
| KiKit Packer | 10 | 20 | 20 | [Seeded regressions](../benchmarks/harness/brief_layout.json) in geometry, fingerprints, titles, stackup parsing and JSON encoding |
| dcdc-tools | 10 | 20 | 20 | [Seeded regressions](../benchmarks/harness/brief_caps.json) in numerical and reporting functions of the MLCC package |

These are 30 new assignments, with shared code and some related issues from [prior studies](harness-worker-disclosure.md). In the seeded groups an implementation worker prepared incomplete function bodies and public examples against pinned source slices. I wrote separate hidden tests using the unmodified repository behavior. The dcdc-tools snapshot replaces vendor I/O with an offline stub. No boards, hardware, vendor store or actual chart measurements were needed. The evaluation covers selected behavior in isolated source trees.

The historical group uses withheld methods and five additional input variants, and shares some test helpers with the visible examples. Two tasks, `rise` and `right`, had only variants for their primary holdouts. After launch I added [separate probes](../benchmarks/harness/extra_brief_checks.py) for exact equality with multiple offenders and a frame with one missing edge. Both failed on the starter, passed on the reference and [passed on all 12 submitted patches](harness-samples/brief-extra.json). They do not change the primary scores.

I checked both test groups on all starters and references before launching that repository. Calibration caught two mistakes in the dcdc-tools holdouts. The first interpolation example produced the same answer for linear and log interpolation. I changed its curve. I corrected a ranking expectation after confirming the reference preserves empty evidence tiers. Every final starter failed at least one test in each group and every reference passed both groups.

## Reproduction

Run these commands in Bash from the repository root for offline summaries.

```bash
python3 -B benchmarks/harness/brief_report.py docs/harness-samples/brief.csv
python3 -B benchmarks/harness/brief_uncertainty.py docs/harness-samples/brief.csv
```

A fresh live study needs the three local Git histories, the installed delegate runtime and an isolated Python environment. Follow the [dependency copy steps](harness-worker-revision.md#reproduction-on-the-benchmark-mac) through the two moves. In that same Bash session in `benchmarks/harness`, use the new private `base` directory. Only the commands with `--live` incur inference costs. These instructions run the repositories sequentially for convenience. The original staggered launches overlapped.

```bash
set -eo pipefail
umask 077
for repo in dsdig layout caps; do
    python3 -B brief_cases.py "$base" "$repo"
    python3 -B brief_run.py "$base" "$repo"
done
python3 -B brief_run.py "$base" dsdig --live -j 12 > "$base/dsdig.live"
python3 -B brief_run.py "$base" layout --live -j 6 > "$base/layout.live"
python3 -B brief_run.py "$base" caps --live -j 5 > "$base/caps.live"
python3 -B brief_audit.py "$base" "$base/brief.csv" -j 10
python3 -B brief_report.py "$base/brief.csv"
python3 -B brief_uncertainty.py "$base/brief.csv"
python3 -B extra_brief_checks.py "$base" "$base/brief-extra.json"
```

After an interruption, check live processes and the private event log before starting more work. Preserve partial trial directories and prior stdout logs. A completed trial is skipped. A directory without a completion record blocks automatic relaunch. Reconcile any paid attempt before retrying. If recovery is impossible, retain the incomplete archive and run a separately labeled replacement cohort. The auditor rejects incomplete cohorts.

## Verification and failure controls

1. Unreadable logs, missing launches, changed inventories and unverified checks stop the audit. A verified collection or fixture regression following successful calibration counts as a failure.
2. Both suites and the file scope must pass. Extra artifacts and test edits cannot improve the score. The audit reconstructs functional checks from permitted source edits on the original tree.
3. Calibration verifies the dependencies, visible failures, withheld failures and reference passes on the same fixtures. No selected test was skipped.
4. The [auditor](../benchmarks/harness/brief_audit.py) checks submission and worktree hashes, prompt, starter, calibration, route, counters and unique run IDs. The manifest fingerprints the final scripts and case specifications. The independent probe file has its own script hash.
5. The offline audit reruns both test groups from saved submissions in temporary, read-only sandboxes. A completion marker alone never earns credit.
6. A native Codex review identified a result-linkage gap. For these already launched trials, I verified each unique duration and tool count against the separately captured per-repository stdout log, plus the start time against telemetry. Rows record `ledger`. Future runs also store the trial identity and bind completion to the launch digest. The manifest describes the final code, including this change.
7. I swapped arm metadata in a local probe. The binding rejected the mismatch. Matching took a median 0.029 ms over 100 checks. A deliberately broken import failed both calibrated suites in 3.64 seconds. The 180-submission audit took 97.4 seconds with ten jobs. All 217 harness tests passed.
8. The hidden checks remained unavailable to workers. The supplemental probes, raw scores and sensitivity exclusions are reported separately. No production prompt or verification rule was changed.
