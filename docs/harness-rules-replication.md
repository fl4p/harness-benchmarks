# Should FreeHand drop the grouping instruction?

19 December 2026 · [Factorial results and replication plan](harness-rules-factor.md) · [Direct comparison](harness-samples/rules-direct.csv) · [Estimates](harness-samples/rules-direct.json)

**Keep compact-both as the default.** The instruction about when to edit appears useful, especially on SymPy. Removing the second instruction about grouping related changes did not produce a reliable saving. Edit-only used fewer requests in a fresh comparison but also fixed fewer issues. The uncertainty is large enough that either prompt could be cheaper.

## Direct replication

Run three rounds on the 21 non-Django issues in the [original harness comparison](harness-four.md). These are nine Sphinx, nine SymPy and three pytest issues, disjoint from the [70-issue factorial experiment](harness-rules-factor.md). Both arms are fresh. They differ only in the second paragraph.

| Outcome | Compact-both | Edit only |
|---|---:|---:|
| Verified fixes | 46/63 | 44/63 |
| Estimated total USD | 1.41972 | 1.38089 |
| Estimated USD per verified fix | 0.03086 | 0.03138 |
| Requests | 1,683 | 1,584 |
| Bash calls | 2,036 | 1,925 |

Edit-only cost **1.7% more per verified fix**, with a 95% interval from 17.6% cheaper to 26.3% more expensive. The two-sided sign-flip p-value was 0.881. The estimated pass difference was −3.2 percentage points (−11.1 to +3.2). These estimates do not establish equivalence.

The prompts disagreed on only four paired attempts. Edit-only lost twice on Sphinx 8638 and once on Sphinx 9658. It gained once on SymPy 17318. All four losing attempts applied cleanly and preserved the required existing tests. Each failed a target regression. For example, on 9658 edit-only changed the code rendering the mock, while compact-both fixed the mock's qualified name. These examples show what differed in the patches. They cannot establish that the grouping instruction caused those choices.

## How this changes the decision

Adding the first paragraph lowered estimated cost per fix by 10.3% in the factorial study when averaging over the presence or absence of the second paragraph. Whether to remove the second paragraph from the existing prompt is a separate question.

| Edit-only versus both | Edit-only passes | Both passes | Cost change and 95% interval |
|---|---:|---:|---:|
| [70 new issues](harness-samples/rules-factor-contrasts.json) | 186/210 | 179/210 | −8.1% (−15.9 to +1.4) |
| [21 older issues](harness-samples/rules-direct.json) | 44/63 | 46/63 | +1.7% (−17.6 to +26.3) |
| [91 issues pooled](harness-samples/rules-direct-91.json) | 230/273 | 225/273 | −6.0% (−14.0 to +3.1) |

The pooled estimate is exploratory. It uses only edit-only and both from the four-way study and the fresh direct replication, one set of three attempts per prompt per issue. The harder 21 issues cost roughly twice as much per fix and carry substantial weight in total spending. No older trial has been recounted as a new issue.

## Separate plain versus both replication

The [parallel run](harness-samples/rules-original.csv) used different compact-both attempts. On the same 21 issues plain passed 46/63 at $0.03118 per fix and compact-both passed 44/63 at $0.03131. The [estimated change](harness-samples/rules-original.json) was +0.4% (95% interval −11.3 to +14.6%, p = 0.950). Combining it with the [65-issue comparison](harness-rules-outside-django.md) gives [86 distinct issues](harness-samples/rules-plain-86.json) and a 2.5% saving (−9.7 to +6.0%).

The two independent compact-both runs on these 21 issues differed on two of 63 matched attempts. On the 65 new issues, comparing the original two-arm run with the factorial run at the same issue and round gave 13 of 195 different verdicts for compact-both and 15 for plain. Round numbers align attempts but do not fix model randomness. Small pass-count differences should be treated cautiously.

## Verification

The [calibration](harness-samples/rules-original-controls.csv) verified all 21 cases, and all untouched checkouts yielded empty patches. Separate graders reproduced all 252 verdicts using 100 distinct issue and patch combinations in the plain comparison and 105 in the direct comparison. All 6,516 scored requests were metered. No interruptions needed replacements. Worker times reflect concurrent work.

The [runner](../benchmarks/harness/rules_direct.py) preserved the tools, normalized wrapper, model, effort and prompt hashes of the factorial experiment. Submission order alternated across rounds. The [analysis](../benchmarks/harness/rules_direct_report.py) uses 10,000 paired issue-bootstrap draws, preserving both arms and three rounds. The two-sided sign-flip check enumerates all 2,097,152 issue-wise label exchanges under an exchangeability assumption. It is a sensitivity analysis because the actual schedule alternated submissions. Local snapshots reside under /private/tmp/rules-original-1219 and /private/tmp/rules-direct-1219.

### Guard review

1. Reject missing, duplicate, wrong-cohort or unmetered rows before estimating the direct comparison.
2. Test a single missing trial, an entire one-round subset, 1,000 repeated matrices and a substituted issue.
3. Exercise the real control CSV, archived run manifests and complete plan.
4. Verify the raw run manifest and telemetry before export. Compare exported keys with the independent control roster.
5. An invalid CSV raises an error and does not produce an estimate.
6. Keep the two sets of compact-both attempts separate. Retain the trial-level data and estimates.
7. The earlier analysis accepted an incomplete 42-row subset. It now rejects that subset. Checking a complete design took 0.14 ms on average over 1,000 calls, before bootstrapping.
8. The check enforces the planned design without changing any trial or grade.

## Full non-Django campaign

These studies comprise 1,482 scored attempts on 91 distinct issues in ten repositories. The 70 new cases account for 1,230 trials. The 21 previously studied cases account for the two final 126-trial comparisons. There are 343 unique opening request hashes and exactly one per issue and prompt, including across independent runs. Prompt hashes were stable within the matching normalized wrapper.

| Experiment | Issues | Trials | Metered requests | Estimated USD |
|---|---:|---:|---:|---:|
| Plain versus both on new issues | 65 | 390 | 6,583 | 5.40019 |
| Four-way comparison on new issues | 70 | 840 | 13,914 | 10.37660 |
| Plain versus both on original issues | 21 | 126 | 3,249 | 2.81194 |
| Edit versus both on original issues | 21 | 126 | 3,267 | 2.80061 |
| Total | 91 distinct | 1,482 | 27,013 | 21.38934 |

The [overhead ledger](harness-samples/rules-overhead.csv) records another $0.00682 for smoke checks and $0.22046 in known costs for nine archived attempts. Including those brings the estimated amount to at least $21.61663. Eight interrupted requests had no price. These figures cover model inference at the local rates, excluding compute and unrelated experiments.

Use the [pooled analysis](../benchmarks/harness/rules_pooled.py) to regenerate the three exploratory JSON summaries from CSV. It accepts factor-contrasts for the 70-issue pairwise estimates, direct-91 for edit-only versus both, or plain-86 for both versus plain. The estimates use the same paired bootstrap as the individual comparisons, resampling whole issues across the pooled set.

### Reproducibility

Every trial's grade matched an independent replay. The nine scored CSV files also reproduced byte for byte from the saved snapshots and local telemetry. The focused runner, grading and analysis suite passed 55 tests.

After deduplicating by issue and patch hash across all studies, 869 distinct submissions remained. I reran the [91 base and reference controls](harness-samples/rules-hash-controls.csv) with Python's hash seed fixed at 1219, covering 143 regression and 5,834 preservation test IDs. All controls qualified. All [869 patch verdicts](harness-samples/rules-hash-replay.csv) matched, including 670 passing and 199 failing submissions.

Across repeated attempts and prompts, 66 issues always passed, ten always failed and 15 had both outcomes. On those 15 I reran the controls and grading with Python hash randomization disabled. All controls qualified and all [184 patch verdicts](harness-samples/rules-hash-disabled.csv) matched again. These checks test grading stability. They do not prove that the local tests capture every valid interpretation of an issue.

## Where another experiment could help

Ten issues consumed $4.06, or 19% of scored spend, without a verified fix. All 150 attempts applied successfully, passed the required preservation tests and failed at least one target regression. The reference patches passed those regressions. Sphinx 9229 and xarray 7229 alone consumed $1.49. On both issues a worker reported reproducing the example and passing a broad local test run. I reran all 30 distinct patches for these two issues and compared the full assertion failures.

- On Sphinx 9229 all 12 patches emitted an extra alias description when the class alias already had a documentation comment.
- On xarray 7229 all 18 patches kept coordinate metadata from the condition. Seventeen first failed on a scalar input where the result should have carried no coordinate metadata. One failed earlier on an array input where the result should have inherited metadata from the first value array.

These two cases show how an implementation can pass an example and still fail a closely related input.

A useful next comparison would ask the worker to identify one neighboring case before declaring success and verify it alongside the supplied example. Use fresh issues for that comparison because these failures informed the recommendation.

| Issue | Attempts | Distinct patches | Estimated USD |
|---|---:|---:|---:|
| Sphinx 9229 | 12 | 12 | 0.8362 |
| xarray 7229 | 18 | 18 | 0.6502 |
| SymPy 21596 | 18 | 15 | 0.4279 |
| SymPy 20428 | 18 | 7 | 0.4154 |
| SymPy 20438 | 12 | 12 | 0.3457 |
| Sphinx 7748 | 12 | 12 | 0.3372 |
| pytest 5840 | 12 | 8 | 0.2943 |
| Pylint 4970 | 18 | 18 | 0.2569 |
| scikit-learn 25747 | 18 | 17 | 0.2515 |
| SymPy 21930 | 12 | 6 | 0.2423 |
