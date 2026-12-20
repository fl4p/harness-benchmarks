# Does an investigation prompt help Pi on harder reviews?

17 December 2026 · [Runner](../benchmarks/harness/hard_reviews.py) · [Analysis](../benchmarks/harness/hard_review_summary.py) · [Research CSV](harness-samples/hard-studies.csv) · [Historical CSV](harness-samples/hard-controls.csv) · [Manifest](harness-samples/hard-reviews.json)

**Keep native minimal Pi high for sole and final reviews.** On open-ended research reviews, `--prompt native-investigate` saved 29% of estimated cost but missed more of the specified issues. On focused historical reviews, it caught one extra firmware bug at similar cost. Neither difference in coverage was conclusive. The [earlier 7–4 lead](harness-reviewer-effort.md#fresh-reviews) gives little basis for a general change.

For a budget-limited research pass with independent follow-up, the investigation prompt is a reasonable option. When coverage matters most, check the evaluation denominator and competing explanations directly. Low effort remains a preliminary option from the earlier experiment. Both prompts here used high effort. All 60 reviews together cost an estimated $1.87.

The [follow-up on effort and precision](harness-review-precision.md) compares 60 fresh native reviews and independently checks the 89 extra findings reported here.

## Seven real research reviews

| Prompt | Hits / 48 | Mean family recall | Known trap alarms | Estimated USD | USD per hit | Total s | Median s | Tools |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Native high | 36 | 77.3% | 0 | 0.5525 | 0.01535 | 2,131 | 112.6 | 539 |
| Native-investigate high | 31 | 67.7% | 0 | 0.3945 | 0.01273 | 1,544 | 99.1 | 397 |

With investigation instructions, **spend was 28.6% lower and summed time was 27.6% lower**. Reviewers found five fewer targets across the two rounds, a 10.4 percentage point drop in pooled recall. The extra instructions reduced cost per hit by 17%. For a single important review, that trade can leave the parent unaware of a result-changing omission.

| Task | Native hits | Investigate hits | Native USD | Investigate USD |
|---|---:|---:|---:|---:|
| Edge geometry | 6/6 | 4/6 | 0.0432 | 0.0401 |
| Fusion | 5/6 | 5/6 | 0.0936 | 0.0478 |
| Selective ranking | 3/4 | 4/4 | 0.0966 | 0.0573 |
| Role binding | 6/6 | 4/6 | 0.0536 | 0.0518 |
| Support policy | 7/10 | 7/10 | 0.2167 | 0.1591 |
| Paired comparison | 3/8 | 1/8 | 0.0381 | 0.0280 |
| Label verdict | 6/8 | 6/8 | 0.0107 | 0.0104 |

- Native led 17–16 in the first round and 19–15 in the second. Counting each target only once across both rounds gives 20/24 versus 18/24. Seeing the same target twice helps estimate repeatability, without adding an independent defect.
- Both native edge reviews identified the conflation of consensus snapping and a half-pixel shift. Neither investigation review explained that attribution problem. Both native paired-comparison reviews caught charts silently skipping the intervention while staying in the denominator. The investigation reviews missed it. On selective ranking, the investigation prompt caught one more coverage issue.
- The investigation variant cost less in 9/14 pairs and all seven family totals, and ran faster in 8/14 pairs. Omitting the long support study leaves 29 vs 24 hits at $0.336 vs $0.235. Overall, model requests fell from 377 to 286, uncached input from 1,346,430 to 976,206 and reasoning tokens from 405,257 to 298,019. This measures the combined prompt change. It does not isolate a causal sentence.
- Paired family sign flips give p = 0.016 for cost, 0.063 for seconds and 0.25 for target hits. The cost result is the strongest signal here. The sample leaves the magnitude and even the direction of the recall effect uncertain.
- As a sensitivity check, the existing [regex grader](../benchmarks/harness/dsdig_review_grade.py) returned 38 vs 35. Its code sets differed from blind grading on 15/28 responses. For example, it credited a query-coverage defect to an answer about stale artifact hashes and uneven batch sizes. The blind grades require the specified mechanism and consequence. One prior-label example describes the correct bypass but gives a reproduction that would return early. It received credit for the mechanism. A correct description of the selective cutoff override is distinct from falsely claiming that the comparison is inverted.

**Would a second review help?** In a retrospective comparison, one pass with each prompt in the same round covered 21/24 distinct targets in round one and 20/24 in round two. Two native passes covered 20/24. Both investigation passes identified a weaker conflicting prediction that native missed, while both missed the evidence bypass on previously accepted names. Even all four passes together covered only 21/24. The reviews were independent and no reviewer revised an earlier answer.

## Eight historical changes and their regression tests

| Prompt | Hits / 11 | Mean family recall | Target alarms / 11 | Estimated USD | USD per hit | Total s | Median s | Tools |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Native high | 6 | 58.3% | 3 | 0.4533 | 0.07555 | 1,832 | 113.8 | 209 |
| Native-investigate high | 7 | 70.8% | 2 | 0.4677 | 0.06681 | 1,873 | 106.7 | 206 |

The only additional catch came from Fugu. After a voltage pin was released twice while cell data was late, the controller halved a limit that already included the previous reduction. The hidden host test measured 2.5 A where the first 10 A cap should have held. The investigation answer traced the feedback through the current-limit calculation. Native discussed stale telemetry and missed the repeated halving.

| Family | Native hits | Investigate hits | Target also flagged on corrected code |
|---|---:|---:|---|
| RDS title dashes | 1/1 | 1/1 | Neither |
| Merged grid rule | 1/1 | 1/1 | Both |
| Crop and plot hint | 0/2 | 0/2 | Neither |
| Daylight discharge | 1/1 | 1/1 | Neither |
| Delayed cell telemetry | 0/1 | 1/1 | Neither |
| Superscript powers | 0/1 | 0/1 | Investigate |
| Line and marker export | 2/3 | 2/3 | Native on unmarked vertices |
| Missing panel refusal | 1/1 | 1/1 | Native |

Both missed the crop crossing a column, damage to the plot frame or hint, misread raised exponents and the unverified axis leaving a bound curve marked OK. Both found that unsupported vertices could enter the data and that unbound paths could leak into CSV. I counted displaced marker evidence and misindexed exported samples as instances of the unsupported-vertex target. If that borderline target is omitted, the scores become 5/10 and 6/10.

**Interpret alarms cautiously.** The rubric groups related risks. Both reviewers pointed to an antialiased edge that might defeat the new merged-rule guard. Native also flagged a marker close to the wrong vertex and a caller with error reporting disabled. Investigate flagged an en dash in a superscript. These inputs differ from the calibrated regression tests. I counted those matches as alarms, without concluding that the claims were false. If credit requires that the same prompt also cleared the target on its correction, coverage falls to 3/11 and 6/11 respectively. Only one of 16 reviews of corrected code returned `CLEAN`. A generic finding gives weak evidence that the historical bug survived.

Investigate cost 3.2% more and took 2.2% longer in total. It cost less on 5/16 inputs and ran faster on 6/16. Requests fell from 178 to 153, but uncached input rose from 1,030,276 to 1,043,376 and reasoning from 454,988 to 477,660 tokens. Paired family sign flips gave p = 1 for hits, 0.84 for cost and 0.90 for time. Eight families and one differing catch leave substantial uncertainty.

## What changed in these reviews

Every trial started a fresh minimal Pi 1.10.0 reviewer using Fireworks DeepSeek 1214 Standard high, read-only offline Bash and no separate memory file. Both arms received the same task and files. Only `--prompt native-investigate` added the last two [investigation paragraphs](../skills/delegate/assets/compact-investigate.md) about batching, scoping searches, direct evidence and stopping when evidence is unavailable. The [earlier bounded-reading experiment](harness-dsdig-review-bench.md) used different instructions. There was no overall session deadline.

**Research studies.** Seven real [review briefs](../benchmarks/harness/dsdig_review_bench.py) span two to six named files apiece. Reviewers could follow dependencies in the same 833-file dsdig research snapshot. Four briefs had the original one-command restriction removed in the earlier benchmark. Two contain the same short project reminder in both arms. No independent memory lookup occurred. The prompts include real constraints such as limiting the number of findings. The rubric can include more targets than a response permits. Its 24 targets include methodological limitations, and three families also have a known false assertion to check. Several targets group related mechanisms, so the counts describe coverage of the rubric.

I ran two paired rounds. Seed 121428 randomizes task and arm order with the two longest support comparisons scheduled early. The second round reverses which prompt is submitted first per task. The first pair ran by itself and the remaining 26 used up to ten concurrent clients. Repetitions share the code and targets. Each arm has 48 opportunities over 14 reviews.

**Historical regressions.** Eight different [focused review assignments](../benchmarks/harness/hard_cases.py) cover six Python and two C++ changes. For each I supplied a small group of related production files from the parent revision or the correction. Both revisions use the same brief. There is no diff or test code in the review environment. Prompts ask about a particular behavior and sometimes point close to the bug. These are targeted static audits. They cannot establish how often an unprompted reviewer will spot a defect in a whole repository.

Seed 121429 shuffles the 16 inputs. Within each family the buggy and corrected inputs reverse the submission order of the two prompts. Up to six clients ran concurrently. Each arm reviewed eight earlier revisions with 11 target issues and eight corrected controls. Corrected controls add time and spend. They contribute zero recall opportunities. A target alarm means a finding on the correction matched the same rubric category. Other valid or invalid claims are outside the target score. Neither suite establishes overall precision.

**Measurement.** The two batches overlapped. Submission order, arrival order and completion order can differ. The timer includes child startup and Bash tools as measured by the delegate runtime. Summed seconds are individual review times. [Estimated costs](harness-costs.md) use $0.15 per million uncached input tokens, $0.003 cached and $0.60 output. Cached tokens are included in input and reasoning in output. The estimates exclude development, grading and parent work.

The primary readout is blind coverage of specified targets, checked alongside target alarms and estimated cost per hit. For paired two-sided sign flips, each task family contributes a single difference after adding repetitions or both revisions. I enumerate every sign assignment. This is exploratory with only seven and eight families, shared source and concurrent loads. Families within a project need not be statistically independent. One family can carry several targets. No pooling with earlier experiments or between these two suites.

## Reproduction

The summary runs on the committed CSVs without private data or a provider. The live comparison needs this Mac's local histories, dsdig research worktree, virtual environment, host compiler, delegate installation and provider configuration. The source tree used for the studies is pinned by content. The current checkout alone may no longer recreate the untracked study files. The original snapshots, private responses and grading keys remain local.

```bash
/bin/bash <<'BASH'
set -euo pipefail
for suite in studies controls; do
  python3 -B benchmarks/harness/hard_review_summary.py "docs/harness-samples/hard-$suite.csv"
done
BASH
```

These commands start paid reviews. Use separate private directories for each suite. Run the pilot first. The control preparation executes local regression probes before launching any reviews.

```bash
/bin/bash <<'BASH'
set -euo pipefail
umask 077
ulimit -c 0
d=$(mktemp -d "$HOME/.local/state/delegate/hard-reviews.XXXXXXXX")
echo "$d"
runner=benchmarks/harness/hard_reviews.py
python3 -B "$runner" "$d" --live --limit 2
python3 -B "$runner" "$d" --live --workers 10
python3 -B "$runner" "$d/controls" --controls --live --workers 6
BASH
```

The example runs batches sequentially. For the export commands, set `d` to the printed directory and `runner` to `benchmarks/harness/hard_reviews.py` in the same Bash shell. In each directory, grade `blind.json` using the [rubric](../benchmarks/harness/hard-grading.md) and save `grades.json` before consulting `key.json`. Use `python3 -B "$runner" "$d" --grades "$d/grades.json"` in Bash to export the first CSV. For controls use `python3 -B "$runner" "$d/controls" --controls --grades "$d/controls/grades.json"`. Both exports cross-check the private launch log.

## Verification and limitations

1. An incomplete launch, missing meter, altered fixture, missing grade or mismatched answer stops export. Local test timeouts never count as a reproduced defect.
2. I changed a telemetry input by one token and then to ten billion. Both failed. Missing and duplicate pairs and nonfinite costs failed in the offline tests.
3. I verified the runtime sandbox on both fixture layouts. It could read its own source but could not read the plan, another answer or the calibration file. The relay checked model, Bash-only tools and high effort on outgoing requests.
4. The [manifest](harness-samples/hard-reviews.json) records source and output digests. The 833-file snapshot has the same digest as the earlier multi-file worker experiment. It differs from the original 828-file reviewer snapshot. Compare the concurrent arms here, without treating earlier rows as a paired baseline.
5. The runner rechecks existing launches on resume and uses a fresh reviewer for each new trial. Two independent preparations reproduced identical test outcomes and assignments. All six Python regression groups failed on their earlier code and passed on their corrections. Firmware host tests reproduced the named failures and passed on the fixes. Two other candidate firmware test programs could not compile against the earlier APIs and were dropped before review.
6. Grades use shuffled identifiers and omit arm, trial order and revision. Code and wording can still suggest which revision a review describes. Findings outside the target list are unadjudicated. All timing and price statistics include misses.
7. I checked the export against the launch log. Verifying a completed record took about 57–76 µs on average over 1,000 calls per suite with the log in memory. Rehashing the study snapshot took about 65 ms on average over five passes.
8. An independent reviewer identified a possible path to the answer keys and a reproducible mismatch for carriage returns. The sandbox denied the reads. The export now preserves original answer bytes when decoding UTF-8. A regression test reproduces the previous mismatch. I also corrected the analysis worker's initial token aggregation, which added cached input and reasoning twice.
