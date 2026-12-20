# Do the two FreeHand instructions help outside Django?

[Decision and direct replication](harness-rules-replication.md)

19 December 2026 · [Pooled estimates](harness-samples/rules-mix.json) · [Four-way follow-up](harness-rules-factor.md)

**The 65-issue comparison gives little reason to switch prompts.** Adding both instructions saved an estimated 3.0% per verified fix. A 95% interval runs from 12.0% cheaper to 7.6% more expensive. The prompts differed on 11 of 195 paired attempts. Compact-both gained six and lost five. The estimated pass-rate difference was +0.5 percentage points, with an interval of −1.5 to +3.1 points.

| Across three rounds | Plain compact | Compact-both |
|---|---:|---:|
| Verified fixes | 166/195 | 167/195 |
| Total estimated USD | 2.73317 | 2.66702 |
| USD per verified fix | 0.01646 | 0.01597 |
| Model requests | 3,337 | 3,246 |
| Bash calls | 3,968 | 3,741 |
| Worker seconds per fix | 111.2 | 110.0 |

The [first 36 issues](harness-rules-nondjango.md) showed a 5.2% saving. Across the next 29, plain passed 72/87 and compact-both 70/87. Both cost about $0.01375 per fix, a difference of 0.01%. The 20-issue batch showed a 9.5% saving and the nine-issue supplement an 18.1% increase. This instability matters more for a deployment decision than the small pooled average.

| Repository | Issues | Plain passes | Both passes | Plain USD/fix | Both USD/fix |
|---|---:|---:|---:|---:|---:|
| SymPy | 28 | 70 | 73 | 0.02111 | 0.01960 |
| xarray | 10 | 26 | 27 | 0.01030 | 0.01334 |
| Astropy | 9 | 24 | 23 | 0.01269 | 0.01275 |
| Sphinx | 8 | 24 | 24 | 0.01105 | 0.01140 |
| Pylint | 3 | 6 | 6 | 0.01424 | 0.01327 |
| Matplotlib | 2 | 6 | 6 | 0.01449 | 0.00844 |
| scikit-learn | 2 | 3 | 3 | 0.01653 | 0.01218 |
| Seaborn | 2 | 4 | 2 | 0.04736 | 0.06921 |
| Flask | 1 | 3 | 3 | 0.00211 | 0.00132 |

## Sensitivity

- Omitting SymPy turns the saving into a 0.6% increase. Omitting scikit-learn leaves a 2.6% saving.
- Giving each repository equal weight yields 10.0% lower cost per fix and 3.35 percentage points fewer passes. The two Seaborn issues alone contribute −3.70 points to this weighted pass difference. Small repositories get substantial weight, and the within-repository bootstrap cannot vary which Flask issue is included.
- Adding the 11 non-Django issues from the [prior comparison](harness-rules-35.md) yields [76 distinct issues](harness-samples/rules-mix-prior.json), a 2.7% saving and a 95% interval of −10.7% to +6.5%.
- Two interrupted compact-both attempts from the first batch add at least $0.10775 outside scored trials. Charging their known overhead makes compact-both at least 0.9% more expensive per fix. Omitting both affected issues entirely leaves a 1.0% saving.

## Methods and scope

The [analysis](../benchmarks/harness/rules_mix.py) pools total estimated spend including failures and divides by total passes. It uses 10,000 paired bootstrap draws, resampling whole issues within each repository and keeping all three rounds. The equal-weight calculation averages spend per attempt and pass rate over repositories before division. Intervals describe variation conditional on this repository mix. They cannot establish equivalence or predict an arbitrary new repository.

Use the same model, high effort, FreeHand tool descriptions, 900-second budget and historical grader as the [36-issue study](harness-rules-nondjango.md). The only prompt change adds two paragraphs about when to edit and when to test. The additional runs shared compute with other experiments, so interpret elapsed time cautiously.

| Batch | Screen rows | Eligible new issues | Trials | Estimates |
|---|---:|---:|---|---|
| [SymPy, Sphinx and pytest](harness-samples/rules-nondjango-screen.csv) | 75 | 36 | [216](harness-samples/rules-nondjango.csv) | [JSON](harness-samples/rules-nondjango.json) |
| [Seven other repositories](harness-samples/rules-wide-screen.csv) | 94 | 20 | [120](harness-samples/rules-wide.csv) | [JSON](harness-samples/rules-wide.json) |
| [Supplement](harness-samples/rules-extra-screen.csv) | 32 | 9 | [54](harness-samples/rules-extra.csv) | [JSON](harness-samples/rules-extra.json) |

The screens cover 178 distinct candidate IDs. The supplement retried 23 failed controls with Dask for xarray and a different Pylint runtime. It added nine Matplotlib candidates. All scored issues are distinct across these batches. Selection favors issues with portable dependencies and exact test output. No Requests or pytest issue qualified in these screens.

The runner reconstructs each tracked tree at its recorded base commit in an offline ARM64 container. Dependencies may differ from the historical environment. xarray and Seaborn used local Python 3.11 images with NumPy 1.24.4, pandas 1.5.3 and SciPy 1.10.1. The xarray supplement added Dask 2022.12.1. Matplotlib used 3.7.5 native extensions, generated configuration and version metadata alongside the historical Python source. Other images may also retain compiled donor dependencies. Inclusion requires every target to fail on the base, every preservation test to pass, and the reference repair to pass all of them. These are local calibrated results, not official leaderboard scores.

## Grading correction and verification

An [untouched checkout](../benchmarks/harness/rules_baseline.py) produced an empty patch on 63 issues. On scikit-learn 14141 it included 20 generated Cython files, and on 25747 it included one. All 12 raw submissions on those issues failed to apply because the grader already contained those files.

The [correction](../benchmarks/harness/rules_correct.py) copied the run, verified image IDs, commits and baseline hashes and subtracted only complete byte-identical additions of generated .pxd or .pyx files. Every resulting patch applied. Each prompt regained three passes on 14141 and failed all three trials on 25747. The original submissions remain unchanged. See [baseline metadata](harness-samples/rules-baseline.json) and the [before and after patch hashes and verdicts](harness-samples/rules-wide-corrections.json).

All 6,583 scored requests were metered. Replaying 138 + 86 + 41 distinct issue and patch combinations in fresh graders reproduced all 390 trial verdicts. The two later batches had no interruptions and cost another $0.00096 for four smoke tests outside the estimates. Local evidence lives in the matching snapshots under /private/tmp/non-django-1218, /private/tmp/rules-wide-1219 and /private/tmp/rules-extra-1219. Reuse the snapshot when auditing a run because the wide loader was subsequently factored out for the supplement.

### Guard review

1. Reject missing controls, duplicate trials, incomplete meters, changed baseline evidence and unexpected patch entries. Undefined bootstrap ratios are counted explicitly.
2. Missing, altered and repeated generated sections all fail, including 1,000 repeats.
3. Exercise real worker startup, patch collection and the held-out grader on matching pinned images.
4. Bind screen, prompts, runner and code hashes to manifests. Retain baseline image and commit IDs, patch digests and the original and corrected hashes.
5. Keep incomplete attempts separate. Use a fresh destination for corrections and write the correction log only after the last grade succeeds.
6. Label donor runtimes, local images, interrupted attempts and corrections separately.
7. Test a failed reference, malformed paths, changed counts, incomplete billing and altered baseline sections. Comparing and subtracting the 12 actual patches took 0.092 seconds before grading. The pooled analysis took 0.26 seconds.
8. Require the remaining repair to apply and pass the same held-out tests. No test IDs or acceptance thresholds were relaxed.

Reproducing the raw export also requires the source parquet data, local telemetry traces and matching installed Pi and FreeHand files. The CSV-based analysis does not need those dependencies. A separate review reproduced the three CSVs and pooled JSON exactly. The correction tool now also verifies the full manifest before regrading. A deliberately empty plan failed before copying the source. Comparing the valid 348-trial plan took 0.003 seconds once instances were loaded.

## Where the requests went

The [command analysis](../benchmarks/harness/rules_behavior.py) found a write marker in all [390 trials](harness-samples/rules-mix-behavior.csv). Plain used 1,864 requests before the first marked turn and 1,278 after it. Compact-both used 1,917 before and 1,134 after. The first marked turn itself accounts for another 195 requests in each arm. The 91-request saving came after the first apparent edit. Compact-both took 53 more requests to reach that point.

A second write turn occurred in 69 plain trials and 67 compact-both trials. A marker indicates a command that looks like an attempted write, including Python write methods, inline edits and patches. It can match a temporary file or a failed command. The counts measure observable command syntax and cannot establish why the model changed its behavior.
