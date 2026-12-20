# Does one neighboring check improve repairs?

**Keep FreeHand compact-both unchanged.** Asking for one more closely related check led to more model requests without a detectable improvement in repairs. The small gain in the first cohort reversed in the replication. I left the installed prompts and configuration unchanged.

| Fresh non-Django issues | Issues | Compact-both passes | Extra check passes | Difference in percentage points (95% interval) | Change in requests |
|---|---:|---:|---:|---:|---:|
| Primary | 158 | 233/474 | 235/474 | +0.42 (−2.53 to +3.38) | +6.4% |
| Replication | 91 | 137/273 | 134/273 | −1.10 (−4.03 to +1.83) | +3.7% |
| Combined, exploratory | 249 | 370/747 | 369/747 | −0.13 (−2.28 to +2.01) | +5.4% |

Each issue received three attempts with each prompt. The combined interval still allows roughly two points of benefit or harm. The extra instruction used 954 additional model requests (95% interval for the relative increase +1.8% to +9.0%). The extra checks sometimes reinforced an unsupported expectation. On xarray 7229 one worker wrote an assertion that passed on its own incorrect patch and failed on the reference repair. [The diagnostic](#why-one-more-check-can-miss-the-bug) shows why the source of the expected result matters. These are local results with a fixed model, tool set and grader. They do not rank the harnesses in the original screenshot.

## Plan recorded before scored trials, 19 December 2026

The [earlier non-Django campaign](harness-rules-replication.md) found repeated misses on cases adjacent to the supplied example. Test a single extra paragraph appended to FreeHand compact-both.

> Before declaring success, pick one closely related case where the expected behavior could differ. State the expected result, run a focused check for that case as well as the reported one, and fix any discrepancy you find.

Compare the unchanged prompt (both) with this addition (neighbor). Keep model, effort, normalized environment header, tools, 900-second budget and historical grader fixed. Use three fresh rounds per issue with alternating submission order. Primary endpoint is neighbor minus both in verified pass rate, with a paired 95% bootstrap interval and a two-sided issue sign-flip sensitivity check. Keep repeated attempts together within each issue. Cost per pass including failures, model requests, worker time and tool counts are secondary. Use the pooled complete sample. Report wave estimates as exploratory. No prompt selection based on interim outcomes.

Use the [full SWE-bench test split](https://huggingface.co/datasets/princeton-nlp/SWE-bench), excluding Django and every issue ID or base commit in Verified. These cases do not have the same manual curation as Verified. Sample in a seeded order (12192026) within repository, at most 18 candidates per repository per wave for three waves. Screen nonempty disjoint target and preservation groups with at most 300 tests, available Git commits and compatible local test commands. Exclude cases with potentially sensitive issue descriptions during selection. Use the exact source commit with a pinned local runtime. Require all expected target failures and preservation passes before repair and all passes with the reference patch. Reject nonempty untouched worker patches. Do not repair or relax test lists after seeing trial results. Report any incomplete waves separately. Keep training examples, prior prompt experiments and the two motivating issues out of the scored set.

Local model prices are estimates. Track incomplete provider calls and smoke tests separately. Preserve the raw archives. Independently grade distinct submissions before treating results as final. No installed prompt or production configuration changes.

### Screening and accounting details

Use FreeHand 0.1.3 with Fireworks DeepSeek V4.1 Flash 1214 Standard high. Prices are local estimates of remote inference. Scored 900-second timeouts remain failures. Report missing usage and suppress cost comparisons affected by missing prices. Separate provider interruptions that produce no gradable submission from scored trials. Preserve both before retrying only interrupted attempts.

The input parquet SHA-256 is db4f70ef735b3162c74801ddcdf8d7bae8d704193788c6d844f898c20b571cbb. The derived file excludes Verified IDs and commits, adds a null difficulty column and sorts by ID. Candidate selection omits Requests, Astropy before 4, scikit-learn outside 1.x and test groups with more than 300 IDs. The 766 candidates with available commits yield 390 planned controls after the repository caps. Distinct issues can share source commits. Report any such overlaps among included cases.

Before scoring, a content comparison against Verified and the other sampled issues found three duplicates despite distinct IDs and base commits. Exclude pytest 5281 (same test patch and targets as Verified 5262), Sphinx 7501 (same description as Verified 7440), and Astropy 13745 (same description as the earlier sampled 13803). Keep the first seeded occurrence and do not replace exclusions. The roster retains control results and the duplicate ID.

### Additional replication plan, 13:18 Madrid

Before comparing primary outcomes, reserve candidates 55–108 per repository in the original seeded order for a separate replication. Only Sphinx, SymPy, Matplotlib and pytest have candidates left, giving 189 additional controls across three batches. Keep the same prompt, paired design, screen and primary endpoint. Remove repeats by description or matching test patch and target set against Verified, the original screen and earlier seeded candidates. Do not replace exclusions. Report this narrower cohort separately and label pooled estimates exploratory.

## Primary comparison

[Screening roster](harness-samples/neighbor-roster.csv) · [Wave 1](harness-samples/neighbor-1.csv) · [Wave 2](harness-samples/neighbor-2.csv) · [Wave 3](harness-samples/neighbor-3.csv) · [Paired results](harness-samples/neighbor.json) · [Sensitivity analysis](harness-samples/neighbor-sensitivity.json)

The extra instruction gained 20 matched attempts and lost 18. The other 436 verdicts agreed. The change in pass rate was **+0.42 percentage points** (95% interval −2.53 to +3.38 points, two-sided issue sign-flip p = 0.890). The interval accommodates small changes in either direction. On total passes per issue, neighbor won 11 issues and lost ten. The net differences by round were −1, 0 and +3 fixes.

| Metric across 158 issues | Compact-both | With neighboring check |
|---|---:|---:|
| Verified fixes | 233/474 | 235/474 |
| Pass rate | 49.16% | 49.58% |
| Model requests | 10,812 | 11,509 |
| Bash calls | 13,405 | 14,265 |
| Timeouts | 0 | 2 |
| Estimated spend in USD | 9.64195 | at least 10.45669 |
| Worker seconds per fix | 300.7 | 328.9 |

The additional instruction increased requests by 6.4% (95% interval +2.6 to +10.5%) and Bash calls by 6.4% (+2.9 to +10.3%). Worker time rose by 9.4% per fix. Other work shared the machine, so timing is secondary. One outstanding request at the Sphinx 7923 deadline had no price. Omitting all six trials on that issue left +0.42 points on accuracy and an estimated 7.3% increase in spend per verified fix (−0.3 to +15.6%).

Only 27 issues had a mix of passes and failures. Both arms passed every attempt on 66 issues and failed every attempt on 65. The rate of fixes cannot be compared directly with the earlier Verified experiment because the selection and source population changed. The 158 issues represent 157 distinct commits. Resampling Sphinx 7350 and 7351 together retained the same interval to two decimals.

### Did the instruction change the work?

The [command counts](harness-samples/neighbor-behavior.csv) match the request and tool totals for all 948 trials. The [classifier](../benchmarks/harness/neighbor_behavior.py) identified a first apparent write in every trial. The augmented prompt used 123 fewer requests to reach those turns and 820 more afterward. Commands matching a test runner or inline Python pattern on later turns increased from 2,343 to 2,849. This accounts for 506 of the 860 extra calls.

The marker captures attempts, including temporary writes. Inline Python can edit code, inspect objects or run checks. Only eight baseline attempts and 13 augmented attempts used explicit neighboring or edge-case language in a tool description. These counts establish a change in effort but cannot establish how often a distinct case was correctly identified and tested.

### Verification

Of 390 candidates, 158 qualified for the primary cohort across ten repositories. All had empty initial patch collections. The two timeouts remained failures. Independent regrading of 344, 280 and 155 distinct issue and patch combinations reproduced the 946 submitted verdicts. The additional check of base and reference repairs with Python hash seed 1219 covered all eligible issues, including the later replication. See the [control replay](harness-samples/neighbor-fixed-controls.csv).

## Replication

[Screening roster](harness-samples/neighbor-repeat-roster.csv) · [Wave 4](harness-samples/neighbor-4.csv) · [Wave 5](harness-samples/neighbor-5.csv) · [Wave 6](harness-samples/neighbor-6.csv) · [Paired results](harness-samples/neighbor-repeat.json) · [Sensitivity analysis](harness-samples/neighbor-repeat-sensitivity.json)

Of 189 further candidates, 91 qualified. The sample comprised 36 Sphinx, 28 SymPy, 25 pytest and two Matplotlib issues. Across both cohorts, 253 of 579 candidates passed calibration. Nine candidates duplicated earlier content, including four that had passed calibration. This left 249 eligible issue IDs.

A post-hoc comparison of normalized titles identified one overlapping report across cohorts. Pytest 5559 and 5555 share the opening stepwise failure example. The full descriptions, source commits, patches and target tests differ. All six attempts failed on 5559 and all six passed on 5555. [Excluding both](harness-samples/neighbor-title-overlap.json) left 247 issues, a difference of −0.13 points (−2.29 to +2.02) and 5.35% more requests.

The extra check gained ten matched attempts, lost 13 and tied 250. It won five issues, lost nine and tied 77 on total passes. Pass rates were 50.18% for compact-both and 49.08% for neighbor (two-sided p = 0.633). Both arms timed out seven times. Requests rose from 7,010 to 7,267 (−2.7% to +10.5% interval). Bash calls rose from 8,467 to 8,938. The [command counts](harness-samples/neighbor-repeat-behavior.csv) show 1,526 versus 1,637 commands matching a test runner or inline Python pattern on turns after the first apparent write. One attempt per arm had no detected write.

Two baseline calls on Sphinx 10353 were unpriced. Omitting that issue gave an estimated 6.2% increase in cost per pass (−5.2% to +19.0%).

| Wave | Issues | Compact-both passes | Extra check passes |
|---|---:|---:|---:|
| 1 | 72 | 105 | 113 |
| 2 | 53 | 72 | 69 |
| 3 | 33 | 56 | 53 |
| 4 | 37 | 65 | 62 |
| 5 | 33 | 35 | 37 |
| 6 | 21 | 37 | 35 |

## What the combined results mean

[Full roster](harness-samples/neighbor-all-roster.csv) · [Combined results](harness-samples/neighbor-all.json) · [Sensitivity analysis](harness-samples/neighbor-all-sensitivity.json)

The extra instruction gained 30 attempts and lost 31. The remaining 686 matched attempts agreed. Across issues, 16 favored the extra check, 19 favored compact-both and 214 tied. With an odd net difference, flipping the signs of issue differences always produces an absolute difference of at least one pass. That explains the exact two-sided p = 1.00. The confidence interval is more informative about plausible effect size. Grouping by the 244 distinct base commits gives nearly the same interval (−2.28 to +2.01 points).

| Compact-both passes in three attempts | Neighbor 0 | Neighbor 1 | Neighbor 2 | Neighbor 3 |
|---|---:|---:|---:|---:|
| 0 | 101 | 8 | 3 | 1 |
| 1 | 6 | 5 | 2 | 1 |
| 2 | 0 | 3 | 6 | 1 |
| 3 | 0 | 4 | 6 | 102 |

Both prompts passed all six attempts on 102 issues and failed all six on 101. Neighbor solved at least once on 142 issues versus 136 for compact-both. It solved all three times on 105 versus 112. These post-hoc counts are uncertain (paired two-sided exact p = 0.238 and 0.092 respectively). They do not establish an advantage for either retry policy.

The only 0-to-3 reversal was Seaborn 3202. All six patches gave NumPy an explicit output type for empty input. All three augmented patches also skipped yielding an empty axes data frame in the ungrouped plotting path. The baseline patches either still yielded it or made exceptions for cases such as a wholly empty input. All three missed the hidden `test_empty` check. This is a useful example of the requested behavior, with no evidence that the extra instruction reliably produces it across issues.

### Resource use and interruptions

The prompts used 17,822 versus 18,776 model requests, 21,872 versus 23,203 Bash calls (+6.1%, interval +2.9% to +9.4%), and 326 versus 349 worker seconds per pass (+7.3%). Requests rose on 143 issues, fell on 98 and tied on eight. Of the 954 extra requests, 517 came from issues where all six attempts failed, 330 from issues where all six passed and 107 from issues with mixed outcomes. This split describes the observed runs. It cannot predict which issues will benefit in advance. Worker seconds sum concurrent work. Secondary intervals are exploratory and have no multiplicity correction.

The recorded portion of estimated inference charges for scored trials was $32.92, rounded to cents. Three unpriced calls prevent a complete cost comparison. Removing both affected issues leaves 247 issues with an estimated **6.8% increase in cost per pass** (+0.3% to +13.9%). This subset omits expensive timeouts and should be treated cautiously.

The longer prompt added exactly 42 first-request input tokens in each of 747 pairs. Across fully priced issues, total estimated spend increased from $15.407 to $16.408. Of that $1.002 difference, $0.584 came from 972,999 more output tokens, $0.263 from 1,752,557 more uncached input tokens and $0.155 from 51,639,128 more cached input tokens. These apply the local per-million rates of $0.60, $0.15 and $0.003 respectively. Output alone accounts for 58% of the difference. This accounting cannot separate the effects of extra turns, longer outputs and cache behavior.

The [overhead ledger](harness-samples/neighbor-overhead.csv) records 12 smoke trials, 17 interrupted provider attempts with 18 unpriced calls and ten attempts interrupted by Podman. Four of the latter have only a task record. Known usage across these categories adds about $0.919. We preserved partial attempts and resumed missing slots. A saved patch from the Podman interruption on SymPy 24455 passed independently, as did its replacement. Two later grading interruptions on SymPy 16988 and 16331 used the exact saved patches without new inference. Both failed. Their round-three neighbor worker times are estimates from task and patch file timestamps.

The [exclusion analysis](harness-samples/neighbor-exclusions.json) drops complete issues from both arms. Excluding all interruptions and grading recoveries leaves 227 issues with exactly tied pass rates (−2.35 to +2.35 points). Also excluding issues affected by timeouts or test edits leaves 222 issues with a difference of −0.15 points (−2.55 to +2.25).

All five test-edit rejections were on SymPy 22383, a Python version maintenance task. The path filter caught `bin/test_travis.sh` and two attempts also touched `release/test_install.py`. The sixth failed a target regression. The original filter stayed in force. The maintenance issue illustrates how test restrictions and the selected regressions can fit some tasks poorly. These results use historical checkouts with calibrated local runtime images and are separate from official SWE-bench Verified scores.

## Why one more check can miss the bug

In a [separate diagnostic](harness-samples/neighbor-diagnostic.csv) both prompts failed three times each on both motivating issues. These 12 earlier-seen issue attempts used 545 requests (about $0.535, plus $0.0004 for smoke trials) and are excluded from all fresh cohorts. Independent replay reproduced all 12 failures. Every required preservation test passed.

- On Sphinx 9229 all six patches still added an alias line when a class alias already had a documentation comment.
- On xarray 7229 all six patches retained coordinate metadata from the condition. Five first failed on a scalar first value, where no coordinate attributes were expected. One first failed on an array first value, where attributes should come from that array.

The third augmented xarray attempt illustrates the problem. It *did* test a neighboring case. It checked that a scalar result inherited no variable attributes, then explicitly asserted that its time coordinate **should** inherit the condition's metadata. The issue asked to preserve coordinates but the example supplied the same array twice and a scalar condition. It left the source of metadata ambiguous for other inputs.

I replayed that worker's check on the original code, its submitted patch and the reference repair, adding only an observation of the two values. The unmodified code failed an earlier dataset assertion. The submitted patch passed the whole check. The reference repair failed the worker's final assertion, returning an empty dictionary where the worker expected `{"standard_name": "time"}`. The held-out check also requires empty metadata for a scalar first value paired with an array. This is a concrete case where an extra check reinforced the wrong expectation relative to the grader.

I also [crossed all six checks with all six submitted patches](harness-samples/neighbor-xarray.csv) and the original and reference versions. Each column is a worker-authored inline Python script with an assertion and an `xr.where` call. Rows are code versions. Zero means success. All six scripts failed on the original code and passed on their own patch. Five passed on the reference. Four of the six incorrect submissions passed **every** worker script. Even combining those checks would miss most of these failures.

A useful follow-up would test whether workers can derive the expected result from independent evidence. For an ambiguous transformation, identify which input should supply each output property, find support in the project or related tests and vary those inputs independently. Measure whether the resulting checks agree with the reference behavior before trying another global prompt change. This example does not estimate how often workers choose the wrong expectation.

### How often did worker checks agree with the reference?

I selected two repositories for a post-hoc check, xarray because of the earlier failure and Seaborn because of the 0-to-3 reversal. For each attempt I took the last parseable Python or Python 3 here-document containing a literal `import xarray` or `import seaborn`, respectively, and a Python `assert` statement. This misses checks run from files, test runners, alternative imports and print-only checks. The selection includes exploratory scripts, even when the worker later changed the patch. The exported tool index starts at zero.

Each extracted script ran in a fresh offline checkout of the original code, the submitted patch and the reference repair, without the held-out tests. All 189 exit codes were identical in a second pass with Python hash seed 1219. The table counts only cases where the script succeeded on the submission in its last two columns.

| Repository | Attempts | Matching scripts | Passed on submission | Also passed on reference | Failed on reference |
|---|---:|---:|---:|---:|---:|
| [xarray](harness-samples/neighbor-xarray-fresh.csv) | 96 | 32 | 27 | 15 | 12 |
| [Seaborn](harness-samples/neighbor-seaborn-fresh.csv) | 78 | 31 | 26 | 19 | 7 |

Of the 19 checks that passed on the submission but failed on the reference, 11 came from submissions accepted by the grader. For example, two checks on xarray 4419 expected specific variable ordering beyond the dimension examples in the issue. Disagreement can expose differences in interfaces or assumptions. It does not by itself establish that the check is wrong. In the other direction, six scripts that passed on both the reference and submitted patch accompanied a failed grade. Two Seaborn scripts passed even on the original code. This is a selected sample, unsuitable for estimating general error rates or comparing the prompts causally.

Including the [39 earlier matching scripts](harness-samples/neighbor-earlier.csv) gave 102 script invocations across the same 63 attempts, with 101 distinct script hashes. The first matching script passed on its own submission in 36 attempts, of which ten failed on the reference. The last matching script passed on its own submission in 53 attempts, of which 19 failed on the reference. Counting any such disagreement across all the scripts still identified the same 19 attempts. All 306 script and code version runs repeated their exit codes with the [fixed seed](harness-samples/neighbor-inline-fixed.csv). Earlier checks may target an intermediate implementation, so these numbers describe how sensitive the observation is to script selection.

The [Seaborn 3202 cross-check](harness-samples/neighbor-seaborn.csv) shows why granularity matters. Compact-both round one counted six axes and passed on all six submissions. Neighbor round two checked how many plotted collections each axis contained. It detected one of the three failed submissions. Both checks passed on the reference and failed on the original code. Neither caught the remaining two failures involving a wholly empty plot. In this table, row labels identify prompt and round. Column prefixes identify the checks and suffixes 0 and 1 designate the standard and fixed-seed replays.

## Audit and reproduction

The [patch ledger](harness-samples/neighbor-replay.csv) covers 1,473 submitted trials with 1,216 distinct issue and patch hash pairs. Waves 1–6 contributed 344, 280, 155, 179, 158 and 100 distinct pairs. For each pair, the independent replay and another replay with `PYTHONHASHSEED=1219` reproduced the initial verdict and process exit code. The other 21 trials comprised 16 timeouts and five test-edit rejections, all scored as failures and checked against the archive. Replaying a grader establishes repeatability within the chosen environment. It cannot demonstrate that the tests cover every requirement.

The [fingerprints](harness-samples/neighbor-provenance.json) record the shared prompts, tools, normalized header, model options, code, data and individual wave inputs. The shared source hashes identify the frozen runtime. Three files in the current checkout differ from those versions, namely `rules_baseline.py`, `swebench_bench.py` and `swebench_container_runtime.py`. The replication snapshot expanded the list of excluded duplicates by six. This accounts for the changed runner hash. The normalized header was fixed at the earlier campaign date and shell description in both arms. Raw workspaces and frozen runner snapshots are local under `/private/tmp/neighbor-1219` and its `extension` and `diagnostic` subdirectories. Temporary archives may expire. A private local replay bundle at `~/.local/share/harness-research/neighbor-20261219.zip` preserves frozen code, datasets, control records, patches, grades and the selected fresh check scripts. It excludes transcript logs, model credentials and runtime images. Regrading requires the matching installed tools and historical images. The bundle SHA-256 is `a1ae11d629cbce39e5d13bb26432bd826e0b17d8626f645d87eae947de5b8f48`. I verified all 8,338 archive members against their sources, restored the bundle to a fresh directory, and regraded one pass and one failure from each wave. All 12 matched. Rerunning the 306 fixed-seed diagnostic comparisons from this restore also matched the exported tables byte for byte.

The local tables suffice to recompute the statistical summaries without worker transcripts or inference.

For the combined analysis, run these from the repository root. To repeat a cohort, use its roster and the corresponding three wave files. Bootstrap samples draw whole issues with replacement, preserving the three rounds and both arms. The interval uses the central 95% of 10,000 draws with seed 20261218. Issue sign flips operate on each issue's difference in pass counts. A separate 100,000-draw resampling with seed 1219202612 reproduced all three pass-rate intervals to two decimals. The combined request interval was +1.83% to +9.00% in that check.

All six trial exports, both command-count tables and the six primary and sensitivity summaries reproduced byte for byte. The 65 focused tests passed. The Bash commands below check the two combined summaries.

```bash
/bin/bash -e -o pipefail <<'BASH'
cd docs/harness-samples
python3 -B ../../benchmarks/harness/neighbor_effects.py --roster neighbor-all-roster.csv neighbor-{1,2,3,4,5,6}.csv | cmp - neighbor-all.json
python3 -B ../../benchmarks/harness/neighbor_sensitivity.py --roster neighbor-all-roster.csv neighbor-{1,2,3,4,5,6}.csv | cmp - neighbor-all-sensitivity.json
BASH
```

### Guard review

1. Missing evidence, changed inputs, duplicate trials and incomplete matched designs stop the analysis. Unpriced timeouts remain failures and suppress the affected cost comparison.
2. Tests cover one extra row, 100 copies, small and extreme control-count differences and a nonempty starting patch with a matching digest.
3. Base failures, preservation tests and reference passes ran in the historical environments. The runner verified initial patch collection before scoring.
4. The manifests bind the runner, grader, model inputs, prepared dataset, control records and roster. The analysis records input hashes. The separate fingerprint file identifies the analysis source.
5. The analysis reads the tables anew. It has no persistent verdict cache. Interrupted slots retain their evidence separately.
6. Replays, missing prices, replacement attempts and reconstructed times are reported separately. Smoke tests and previously seen diagnostic cases are excluded from scored totals.
7. Offline tests rejected the altered dataset, duplicated issue, dirty baseline and invalid meter count. Loading and checking primary cohorts took 0.07–0.15 seconds per wave in one local run. The full combined analysis took 1.73 seconds and its sensitivity analysis took 1.80 seconds.
8. The checks prevent invalid comparisons and preserve failed outcomes. No issue was rescued by weakening its test list or changing its timeout treatment after observing results.
