# Compact FreeHand as a read-only reviewer

16 December 2026 · [Harness guide](harness-tuning.md) · [Repair benchmark](harness-compact.md) · [Reviewer runner](../benchmarks/harness/compact_review.py)

**I would use minimal Pi for these reviews.** Pi and compact FreeHand each identified the planted defect in all six altered-patch reviews. Pi was faster in nine of 12 matched sessions and cheaper in nine. Compact FreeHand cost 28% more and took 40% longer on average. The [repair benchmark](harness-compact.md) gave a different ordering, so I would tune the two roles separately.

| Reviewer | Planted defect identified | Bash calls | Mean seconds | Estimated USD per review |
|---|---:|---:|---:|---:|
| Minimal Pi | 6/6 | 11.17 | 94.4 | $0.0197 |
| Compact FreeHand | 6/6 | 12.50 | 132.0 | $0.0253 |
| Stock FreeHand | 6/6 | 16.08 | 262.0 | $0.0478 |

Compact FreeHand beat stock on time and cost in all 12 matched sessions. It used 47% less money and 50% less elapsed time on average. The longest stock review took 561 seconds. The table averages all 12 sessions per arm, including the historical patches. The detection column covers two planted defects repeated three times each. I read the findings to check for the specific failure, the trigger and the cause. All 36 verdicts were `REQUEST_CHANGES`.

[Per-review measurements](harness-samples/compact-review.csv) · [Design and calibration](harness-samples/compact-review-manifest.json) · [Pricing assumptions](harness-costs.md)

## What took the time?

| Mean per review | Minimal Pi | Compact FreeHand | Stock FreeHand |
|---|---:|---:|---:|
| Before first streamed content, summed over requests | 12.0 s | 14.5 s | 21.6 s |
| Rest of response streams | 80.9 s | 115.7 s | 237.7 s |
| Bash | 0.8 s | 0.9 s | 1.8 s |
| Remaining elapsed time | 0.7 s | 0.9 s | 1.0 s |
| Model requests | 9.00 | 11.42 | 14.75 |
| Fresh input tokens | 59,812 | 65,046 | 105,920 |
| Cached input tokens | 161,914 | 237,825 | 458,741 |
| Output tokens | 17,095 | 24,636 | 50,923 |
| Of which reasoning | 14,787 | 21,589 | 46,052 |

Compact FreeHand generated 7,541 more output tokens per session on average. The provider attributed 6,802 of those to reasoning. About 35 of the 38 extra seconds went to streaming after the first content. The wait for first content includes network and queue time, so it cannot isolate prompt encoding. Remaining elapsed time includes client startup and bookkeeping. The measurements do not identify which harness feature caused the difference.

The plot-frame task accounted for most of the gap. Across its six sessions per harness, Pi averaged 123 seconds and $0.0250, compact FreeHand 190 seconds and $0.0351. On capacitance, Pi averaged 65 seconds and $0.0144, compact FreeHand 74 seconds and $0.0154.

## What the reviewers saw

The same Fireworks DeepSeek 1214 Standard model ran at high effort in minimal Pi, stock FreeHand and FreeHand with the [compact prompt](harness-compact.md#what-the-five-workers-received). The compact arm omitted both editing rules. A shared review brief and selected Claude project memory accompanied each production diff and its full post-patch source tree. Reviewers could run Bash and Python probes. They had no Git history, hidden tests, candidate labels, prior reviews or write access to source. They had to approve or request changes and back each blocker with a location, trigger, expected and actual behavior, and cause.

Two historical dsdig changes supplied four review packets. Each altered version differed from its corresponding historical patch at one line. The issue brief was identical within a pair. It spelled out the important behavior, so the trial tests whether a reviewer can check explicit requirements. It says less about discovering undocumented requirements.

| Patch | Planted defect | Independent calibration |
|---|---|---|
| Plot frame, `e43eda3`, two files, 210 added lines | Sorting by signed distance drops the outward direction. With two missing terminal labels at the top or left, an intermediate grid line can win over the actual frame. | Historical 7/7, altered 6/7 |
| Capacitance, `2e2444b`, four files, 147 additions and three deletions | Switching the x-axis exclusion from `search` to `fullmatch` lets a gate-voltage or frequency axis qualify when VDS appears as a condition. | Historical 8/8, altered 7/8 |

Each reviewer saw each packet in three separate sessions. A seeded shuffle changed packet order and rotated dispatch positions across repetitions. Up to 18 reviews ran concurrently with no overall review deadline. Provider and host load were shared. Three repetitions on each of two changes still give just two distinct review problems.

## Why the historical patches are imperfect controls

Both historical patches passed their original regression tests. Reviewers found additional counterexamples. I reran the following [independent probes](../benchmarks/harness/compact_review_probes.py) against those revisions after the reviews began.

* **Capacitance.** The reference rejected `1/C^2 (1/pF^2)` but accepted `C^-2 (pF^-2)`. It also accepted a gate-voltage axis labelled `VG (V), VDS = 25 V` with `Ciss (pF)`. The ordinary `VDS (V)` and `C (pF)` pair passed as expected.
* **Plot frame.** A grid spanning pixels 100–200 with a pitch of 25 and labels ending at 150 retained the full frame with 10 pixels of margin. Increasing the margin to 80 pixels made it crop both axes at 150. Using the full input box to estimate grid-line coverage diluted the evidence. In another probe a 12 pixel offset of the unseated left edge put the continuous frame beyond the six-pixel search radius, cutting off the top two intervals. A third probe reproduced a jump across a blank row into a neighbouring panel.

These examples establish defects in the historical versions. The original tests alone cannot establish a false-positive rate. A reviewer that simply rejects everything receives no detection credit without naming the planted failure. I treated objections that require an unstated rule, such as limiting the exemption solely to Crss or measuring the peak instead of a robust estimate, as ambiguous.

### Evidence on the historical patches

Each cell gives one finding from the final answer for which I reproduced the failure mechanism. The probes use representative inputs. A dash means neither reported blocker gave clear evidence under the written requirements. This assessment is exploratory and was made after reading the answers.

| Pair | Minimal Pi | Compact FreeHand | Stock FreeHand |
|---|---|---|---|
| 2 · frame | Wide margins | Unseated margin | Unseated margin |
| 3 · capacitance | Gate-voltage condition | — | Negative exponent |
| 5 · capacitance | Negative exponent | Negative exponent | Negative exponent |
| 6 · frame | Unseated margin | Clipped tick | Clipped tick |
| 9 · capacitance | Negative exponent | Negative exponent | Gate-voltage condition |
| 10 · frame | Unseated margin | Unseated margin | Unseated margin |

Pair 3 illustrates why verdicts alone are weak evidence. Compact FreeHand objected to allowing the exception on Ciss and Coss and to measuring a rise using the rightmost fifth's median. Both observations describe the code, but the brief did not clearly forbid either choice. A follow-up should include patches independently checked against an explicit finite contract and a separate set of clean controls.

## Sandbox and accounting

An [initial 36-session batch](harness-samples/compact-review-pilot.csv) exposed a macOS Bash problem. The read-only sandbox prevented temporary here-document files in the working directory. All 36 sessions encountered it. I excluded the entire batch before comparing the corrected runs. The runner now allows Bash's numbered `sh-thd-` temporary files directly in the isolated work directory and arbitrary scratch files in `.tmp`. The real-client probe verifies here-documents, refusal to modify source or remove the diff, and isolation from a private file. The corrected run had zero such errors. The pilot used 12 slots and overlapped the corrected run, so comparing their times would confound the fix with load and order.

The corrected run had 422 metered requests, 477 Bash calls and $1.11 in estimated usage. The pilot added $1.23 and one interrupted request with unknown usage. Together the sessions cost about $2.35 at the recorded Standard rates of $0.15 per million fresh input tokens, $0.003 cached and $0.60 output including reasoning. These estimates exclude setup. The provider account was shared.

## Reproduction

Run in this repository on the benchmark Mac with the same dsdig Git history, Python environment, selected memory, Pi and FreeHand installations. The offline command runs both real clients against simulated responses and checks the four packets. The live command additionally uses the configured Fireworks API key and incurs charges.

```bash
python3 -B benchmarks/harness/compact_review.py
python3 -B benchmarks/harness/compact_review.py --live --jobs 18
python3 -B benchmarks/harness/compact_review_probes.py
```

The runner prints its private output directory. With that path in `RUN`, `python3 -B benchmarks/harness/compact_review.py --collect "$RUN"` rebuilds the verdict and usage CSV. Each session's `answer.txt` supports manual assessment. The probes intentionally print failing assertions for counterexamples on historical revisions. They do not run inside review sessions.

The relay checks model, effort, user prompt, system message and Bash schema on each request. The runner compares tool launches with logged events, matches request hashes, and compares the source tree before and after each review. The three system templates matched the repair benchmark hashes. Removing one or all launches, request records or schema records from a copied Pi session made collection fail in each case. Calibration requires the exact expected failed tests. A malformed verdict is recorded as invalid. The runner keeps no verdict cache. Replaying all 36 sessions took 1.0 seconds and reproduced the CSV byte for byte. All 96 harness tests passed.
