# Can an executable counterexample improve independent review?

**Keep ordinary review as the default when a review is requested.** Requiring a counterexample added 118 requests and 20.8% in metered cost across review and revision. Both arms finished with the same 11 passing repairs out of 20 that they started with. Neither converted any of the nine full failures. The probe arm lost direct symptom coverage on one issue. This pilot gives no reason to add either review automatically to every task.

The key distinction is between fixing a reviewer’s example and fixing the reported problem. All eight probe revisions with a defect flag passed their own reviewer’s script. **Seven of those scripts also failed on the reference repair.** Some found real behavior outside the grading criteria. Others assumed a particular interface or an unsupported requirement. A passing reviewer script alone is weak evidence that a revision helped.

## Paired results

[Fixed inputs](harness-samples/countercheck-inputs.csv) · [Trial counts](harness-samples/countercheck-trials.csv) · [Paired statistics](harness-samples/countercheck-stats.json) · [Per-issue grades and evidence](harness-samples/countercheck-details.csv)

| Outcome | Ordinary | Probe | Exact paired p |
|---|---:|---:|---:|
| Flagged on initially failing patches | 3/9 | 4/9 | 1.00 |
| Flagged on initially passing patches | 2/11 | 4/11 | 0.50 |
| Confirmed counterexamples on failing patches | 1/9 | 0/9 | 1.00 |
| Confirmed counterexamples on passing patches | 0/11 | 1/11 | — |
| Revised patch changed | 6/20 | 8/20 | — |
| Direct symptom targets passed, initially 13 | 13/20 | 12/20 | 1.00 |
| All calibrated tests passed, initially 11 | 11/20 | 11/20 | 1.00 |

The probe reviewers flagged the same five issues as ordinary reviewers plus three more. Their one additional flag on a failing patch concerned SymPy 14627. The check added assumptions about substitution at a singularity and failed on the reference too. Both revisions still failed the binomial target. The two additional flags on calibrated passes concerned a module-level classmethod crash in pytest and the interaction of relative and absolute tolerances in Astropy. A passing grade does not preclude a defect. The machine-readable field `false_alarms_on_passing_patches` denotes potential false alarms only.

Only one pair differed on the final direct outcome and none on full passes. The exact test returns 1 for both. With so little disagreement this does not demonstrate equivalence. There was no randomized comparison with an independent revision that received no review. Changes relative to the starting patch include any effect of the second worker.

| Incremental model usage | Ordinary | Probe |
|---|---:|---:|
| Review requests | 365 | 520 |
| Revision requests | 315 | 278 |
| Total tool calls | 849 | 945 |
| Review cost | $0.3187 | $0.4628 |
| Revision cost | $0.2370 | $0.2085 |
| Total cost | $0.5558 | $0.6713 |
| Cost per final pass | $0.0505 | $0.0610 |

The review stage alone used 42.5% more requests with probes. Shorter revisions offset some of that increase. All 1,478 scored model requests had usage records. The two arms cost $1.2271 combined, plus a $0.0002 smoke check. These are estimated model costs at the study rates and exclude the original repair, local grading, development and independent audit. Cost per additional full pass is undefined because both arms gained zero.

In an exploratory cost analysis, probe review plus revision cost more on 17 of 20 issues, with no ties. The two-sided sign test gives p = 0.0026 for the direction of the cost difference. The 95% paired bootstrap interval for the increase in total metered spend was 6.5% to 39.5%. To reproduce it, initialize Python `random.Random(20261221)` once and use `choices` on sorted task IDs to draw 20 whole pairs with replacement 10,000 times. Compute the probe total divided by the ordinary total minus one for each draw, then use linearly interpolated 2.5th and 97.5th percentiles. This analysis was added after scoring. It measures spending on this sample and does not establish a quality difference.

## What the scripts measured

Both reviewers could report a concrete defect based on inspection. Ordinary reviewers could save a script and probe reviewers had to try to produce one. The review sessions all left their input patches unchanged. All 40 verdicts were parseable. Only a defect flag passed a saved script into revision. One ordinary flag had no script. A separate reviewer assessed the 12 submitted checks from issue text and script alone, without labels or scores. Each script ran on the original candidate and reference repair in separate checkouts without hidden tests. The primary confirmation rule required a nonzero candidate exit, zero reference exit and a supported behavioral expectation.

I also ran [all 12 scripts on both final patches](harness-samples/countercheck-cross.csv). The eight probe scripts all failed on the initial patch. Two passed after ordinary revision and eight after probe revision. This comparison favors the arm that received those scripts. It is an exploratory measure of how closely workers followed their own feedback.

* **Sphinx 9128** explains the drop in direct passes. Both reviewers flagged the same initially failing repair. Ordinary review showed that legitimate duplicate definitions in different documents no longer warned. That check passed on the reference and the ordinary revision. The probe called an internal method with a keyword absent from the reference and imposed its own precedence rules. Its revision satisfied that script but lost both alias targets. Both final repairs continued to miss the existing duplicate-handling test.
* **SymPy 14038** illustrates a real gain outside the score. The initial solution passed the original infinite-product test. Probe review found another convergent product incorrectly reduced to zero. The reference and both revisions passed this check. Ordinary review also found a related defect, but its script asserted that the defect was present. Reversing the assertion in a separate replay distinguished the candidate and reference. The original script stays unconfirmed.
* **Pylint 4703** shows a limitation of the reference. Both reviewers found that an import in the runtime `else` branch of a type-checking guard stopped participating in cycle detection. The reference showed the same behavior. Both revisions restored the warning while preserving the type-only case. This is a plausible improvement even though every calibrated grade already passed.
* **Sphinx 7760** shows why wording matters. The probe required particular warning strings, which the reference did not use. A [supplemental check](harness-samples/countercheck-behavior.csv) tested whether warnings for the missing objects switched on and off, allowing either option name. All four versions supported the toggle. Only the reference and probe revision defaulted to off. Neither revision passed the full calibration.

The next useful experiment is to test review feedback against independent examples of the same behavior. Write and freeze the acceptance checks before review, keep them hidden from reviewers, and include a revision-only arm. Measure how often reviewer scripts and independent checks disagree. The present results suggest that accepting a revision solely because its own script passes would miss regressions.

## Design frozen before patch selection, 20 December 2026

Follow up the [scope experiment](harness-scope.md). Use archived non-Django issues absent from the scope trials and evidence panels. This tests a new intervention on previously attempted repairs. It cannot establish performance on entirely unseen work.

From 160 single-source-file candidates, shuffle sorted IDs with seed 20261221. Take the first 32 with issue text at most 5,000 characters, test diff at most 4,500 characters and one to four target tests. A reviewer saw only the issue, test diff and target names. Require direct symptom coverage, a sufficiently specified request and no apparent need for a prohibited edit. I further excluded proxies, a conditional dependency and overlapping cases. The [screen](harness-samples/countercheck-screen.csv) freezes 20 issues and the tests used for the direct outcome. Some tests bundle extra assertions, so even this outcome is a proxy.

Use the first completed, nonempty, test-clean compact-both submission in round order from the neighboring-check archive. Require repeated clean base and reference controls, an unchanged patch hash and a matching independent initial verdict. Keep every eligible pair regardless of that verdict. Do not select by pass rate.

Give two new FreeHand compact-both sessions the same issue and patch in isolated historical checkouts, with DeepSeek 1214 Standard high, Bash and 600 seconds each. Alternate arm order after a seeded shuffle. Ordinary review may choose its evidence. Probe review must seek one executable counterexample or report none. Neither can edit the patch. Record defect flags before revision. Count an executable finding only when it fails on the candidate, passes on the reference and tests a supported behavior. Keep the validation result hidden. A flag on a calibrated pass is a potential false alarm, since hidden tests are incomplete.

Allow both arms a fresh 600-second revision with identical instructions, the original patch and only their own review. Report direct and full passes, gains, regressions, requests, tools and metered cost per final pass including failures. Include both stages, exclude shared archived worker cost. Use exact two-sided paired sign tests for discordant outcomes on the same issues. This is a small pilot with multiple exploratory measures.

### Guard review

1. Missing inputs, broken checks and infrastructure errors cannot confirm a defect or pass a repair.
2. Reject invalid metrics, duplicates, incomplete pairs and inconsistent original grades, including extreme invalid values.
3. Exercise the actual checkout, clean base, reference repair and review route before scoring.
4. Save identities of prompts, runner, inputs, patches and calibrated tests.
5. Keep original interrupted records separate. Resume completed work only with matching evidence.
6. Disclose absent usage and unresolved findings. No inferred pass from an absent report.
7. Test a malformed pair and measure the analysis runtime.
8. Keep the test selection fixed. A timeout or prohibited revision fails. A review timeout counts as no usable detection and provides no feedback. No reviewer receives hidden test evidence.

## Verification and reproduction

All 32 candidates passed the base and reference controls. The 20 selected patches came from round one. Their grades matched the archive and each of the 80 sessions began with a byte-identical copy of its assigned input. There were no timeouts or prohibited test edits. Regrading the 29 distinct final issue and patch combinations matched all 40 submitted verdicts, including missing targets and preservation counts.

The [runner](../benchmarks/harness/countercheck_run.py), [analysis](../benchmarks/harness/countercheck_stats.py) and [provenance](harness-samples/countercheck-provenance.json) are local. From the repository root, recompute the main JSON with `/bin/bash -c 'python3 -B benchmarks/harness/countercheck_stats.py docs/harness-samples/countercheck-trials.csv'`.

The private archive at `~/.local/share/harness-research/countercheck-20261220.zip` contains the frozen code, inputs, calibrated grades, reviewer scripts, replay results and derived tables. In a fresh extraction, `/bin/bash -c 'python3 -B audit.py && python3 -B verify_exports.py'` verified the saved results. Reconstructing the original model traffic requires separately retained local traces. Running the historical tests again requires the local container images.

The 15 focused tests covered missing and duplicated cells, invalid totals, a full pass with a failed direct outcome, altered patch bytes and changed feedback state. They took 0.17 seconds including interpreter startup. The complete export and review of metering records took 0.72 seconds after grading. All 90 related tests passed.
