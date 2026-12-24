# Five coding harnesses on 500 historical Python issues

DeepSeek V4.1 Flash 1214 Ultrafast on Fireworks · High reasoning effort · December 24, 2026

We compared five coding harnesses on the same 500 historical repairs. Each harness received three attempts per issue with a 900-second worker deadline. We measured the share of attempts passing independent tests and the model cost of all graded attempts per pass.

**The two Pi configurations had similar costs and solve rates.** After regrading patches affected by test startup failures, Bash-only Pi cost 12.3% less per solve than FreeHand compact-both (95% paired interval 8.4–16.1%). The solve-rate advantage was 0.67 percentage points (−0.87 to +2.20). The evidence supports a cost advantage over FreeHand, DSH and OpenHands. It does not establish a quality winner or equivalence.

## Audit of test startup failures

A [Harbor replay pilot](../benchmarks/harness/luna500/ops/HARBOR-PILOT.md) uncovered a discrepancy in a saved scikit-learn grade. We then checked the stored grading logs. In 141 attempts on 24 issues, imports failed before any expected test result was recorded. Those attempts had been scored as failures. We replayed all 141 unchanged patches twice on fresh offline checkouts using the frozen grader and pinned PGX images. No model was called. The original grades and costs are preserved.

Both replays agreed on all 141 verdicts. One failing scikit-learn patch had a different preservation-test count. Of 65 Astropy cases with a logging initialization failure, 30 passed on replay. Of 76 memory-protection import failures, 21 of 46 Matplotlib and 12 of 30 scikit-learn patches passed. The table below substitutes the replay verdicts only for these 141 cases. This is a post hoc sensitivity analysis. The audit cannot rule out other environment differences.

| Harness | Additional passes | Audited passes / graded | Solve rate (95% interval) | Matched cost per solve (95% interval) |
|---|---:|---:|---:|---:|
| Bash-only Pi | 12 | 845 / 1,500 | 56.33% (52.27–60.47%) | 9.15¢ (8.09–10.35¢) |
| Stock Pi | 10 | 832 / 1,498 | 55.54% (51.44–59.60%) | 9.20¢ (8.11–10.45¢) |
| DeepSeek Harness | 13 | 834 / 1,500 | 55.60% (51.60–59.67%) | 10.33¢ (9.13–11.70¢) |
| OpenHands SDK | 13 | 840 / 1,500 | 56.00% (52.00–60.07%) | 10.41¢ (9.14–11.85¢) |
| FreeHand compact-both | 15 | 835 / 1,500 | 55.67% (51.60–59.80%) | 10.43¢ (9.20–11.83¢) |

Solve rates use every graded attempt. Cost intervals use 497 issues with all 15 grades and complete metering. Excluding all 24 issues affected by import failures instead leaves 473 fully observed issues. Bash-only Pi then costs 13.1% less per pass than FreeHand.

![Audited DeepSeek costs per solve and paired differences from stock Pi](../plots/deepseek-500-audit.svg)

## Where the issues came from

The chart covers 497 historical GitHub issues from the full SWE-bench test split. Agents repaired Python projects from a pinned source commit. A fresh checkout evaluated the patch against tests for the reported problem and tests for existing behavior. The issues span 11 repositories, led by Django (229), Sphinx (73), SymPy (66) and pytest (54).

Of those 497 issues, 74 also occur in SWE-bench Lite, 9 in SWE-bench Verified and 1 in both. This leaves 415 outside both subsets. We matched issue IDs, repositories, base commits, problem statements, reference patches and test patches against local copies of the three test splits. The complete 500-issue roster has the same Lite and Verified overlap. The chart excludes two Sphinx issues with missing grades and one SymPy issue with incomplete usage. Membership in these datasets does not make this a leaderboard submission.

## Original grades before the audit

The frozen verifier accepted 7,498 attempts, including 12 scored timeouts. The run covered every scheduled slot. Two stock Pi attempts failed during event parsing and remain ungraded. This is an interim analysis pending their disposition.

| Harness | Passes / graded | Solve rate (95% interval) | Requests | Known cost | Known cost / pass | Timeouts |
|---|---:|---:|---:|---:|---:|---:|
| Bash-only Pi | 833 / 1,500 | 55.53% (51.53–59.60%) | 26,867 | $78.16 | 9.38¢ | 2 |
| OpenHands SDK | 827 / 1,500 | 55.13% (51.13–59.20%) | 32,014 | $88.30 | 10.68¢ | 2 |
| Stock Pi | 822 / 1,498 | 54.87% (50.80–58.92%) | 26,475 | $77.12 | 9.38¢ | 4 |
| DeepSeek Harness (DSH) | 821 / 1,500 | 54.73% (50.73–58.80%) | 29,115 | $87.26 | 10.63¢ | 2 |
| FreeHand compact-both | 820 / 1,500 | 54.67% (50.60–58.80%) | 31,574 | $88.49 | 10.79¢ | 2 |

Bash-only Pi passed 13 more attempts than FreeHand in the [planned primary comparison](../benchmarks/harness/ultra500/PLAN.md). Its paired solve-rate advantage was **0.87 percentage points** (95% interval −0.67 to +2.40). It won on pass count for 48 issues, lost on 39 and tied on 413. Against stock Pi the observed difference was +0.66 points (−1.01 to +2.40). Counting both missing stock outcomes as failures or as passes bounds its rate between 54.80% and 54.93%.

## Matched model costs before the audit

We used the [original paired analysis](../benchmarks/harness/ultra500/report500.py) on the 497 issues with all 15 grades and complete metering. Every harness has 1,491 attempts in this table. Costs include failed attempts. Positive savings mean Bash-only Pi was cheaper per pass.

| Harness | Cost per pass (95% interval) | Bash-only Pi savings (95% interval) |
|---|---:|---:|
| Bash-only Pi | 9.28¢ (8.20–10.51¢) | Reference |
| Stock Pi | 9.31¢ (8.20–10.59¢) | 0.4% (−4.2 to +4.8%) |
| DeepSeek Harness | 10.49¢ (9.26–11.90¢) | 11.6% (7.9–15.1%) |
| OpenHands SDK | 10.57¢ (9.28–12.05¢) | 12.2% (8.1–16.4%) |
| FreeHand compact-both | 10.62¢ (9.36–12.04¢) | 12.6% (8.8–16.4%) |

FreeHand made 31,190 requests against 26,620 for Bash-only Pi. Its additional 4.10 million output tokens cost $6.16, accounting for 63% of the $9.79 spend difference. Fresh input added $2.53 and cached input $1.11. This comparison varies several harness features together, so it cannot isolate the effect of the prompt. Keeping all 499 issues with complete prices for just these two harnesses gives a similar saving of 12.6% (8.7–16.3%).

![Original cost estimates before replay, with paired 95% confidence intervals](../plots/deepseek-500.svg)

## Comparisons with stock Pi before the audit

These secondary comparisons use the same 497 fully observed issues. Each estimate subtracts stock Pi from the named harness. Positive values mean more solves or higher cost. All intervals are paired 95% intervals.

| Harness | Solve-rate difference, percentage points | Cost difference per pass, US cents |
|---|---:|---:|
| Bash-only Pi | +0.74 (−0.94 to +2.48) | −0.03 (−0.47 to +0.38) |
| DeepSeek Harness | −0.07 (−1.68 to +1.61) | +1.18 (+0.75 to +1.62) |
| OpenHands SDK | +0.34 (−1.21 to +1.88) | +1.26 (+0.84 to +1.72) |
| FreeHand compact-both | −0.13 (−1.74 to +1.48) | +1.31 (+0.88 to +1.78) |

## Issue selection and repeatability before the audit

| Harness | New issues | Previously exercised issues | Passes in rounds 1 / 2 / 3 |
|---|---:|---:|---:|
| Bash-only Pi | 471 / 750 (62.8%) | 362 / 750 (48.3%) | 277 / 274 / 282 |
| Stock Pi | 463 / 750 (61.7%) | 359 / 748 (48.0%) | 274 / 268 / 280 |
| FreeHand compact-both | 469 / 750 (62.5%) | 351 / 750 (46.8%) | 270 / 273 / 277 |
| DeepSeek Harness | 458 / 750 (61.1%) | 363 / 750 (48.4%) | 279 / 269 / 273 |
| OpenHands SDK | 463 / 750 (61.7%) | 364 / 750 (48.5%) | 274 / 280 / 273 |

The new cohort contained 229 Django, 11 SymPy, 4 Sphinx, 3 Astropy, 2 Seaborn and 1 Matplotlib issue. The earlier cohort contained 71 Sphinx, 56 SymPy, 54 pytest, 17 xarray, 17 Pylint, 13 Seaborn, 9 Astropy, 7 Matplotlib, 5 scikit-learn and 1 Flask issue. The repository mix differs sharply, so we cannot separate the effects of repository mix and prior exposure. These results apply to the locally selected historical sample.

## Accounting and uncertainty

- Prices are USD estimates per million tokens, using $0.375 for fresh input, $0.0075 for cached input and $1.50 for output. These omit compute and smoke checks.
- Of 146,045 scored requests, 146,040 had usage. Five timeouts on SymPy 21271 each lack one request. The first table includes the available portion. Its cost totals are lower bounds at the assumed prices, except for fully metered FreeHand.
- The graded attempts account for $419.34 of known usage. The two ungraded stock Pi runs on Sphinx 9459 and 7760 add $0.12. Another 26 archived interruptions add $2.11 of known usage. Across these records, $421.57 is accounted for and 26 requests lack usage. No ungraded record earns a score.
- Intervals use 20,000 percentile bootstrap draws with seed 20261221. Each draw resamples issues and keeps the harnesses and repetitions together. On the full roster the denominator is the number of graded attempts in each draw. Intervals describe issue sampling, with no adjustment for multiple comparisons, missing telemetry or changes in future model behavior.
- Workers moved from the Mac to PGX during the run, and concurrency changed. Timing and deadline behavior may differ. The grading and model effort stayed fixed. The same issue can contribute up to three passes per harness.
