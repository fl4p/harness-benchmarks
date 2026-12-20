# Can the task brief tell us when to spend more on a worker?

**Keep high effort for general coding workers.** The text-based rule tied high on the 236 fresh repairs, with four wins and four losses. It used 14.0% less worker time per verified repair. On the 231 pairs with complete first-pass prices it saved an estimated 17.2% per verified repair. The uncertainty still allows more quality loss and less saving than we agreed to accept. On 30 reconstructed worker briefs the same rule chose high every time, leaving no saving at all.

**For repetitive documentation with a reliable check, try low explicitly.** Both efforts verified 26 of 27 attempts on nine related documentation assignments. Low cost 40.5% less per verified result. Keep this opt-in while the range of tasks is narrow. We left routing defaults unchanged.

**For a bug fix, ask for a reproduction that fails before the fix.** Even with the relevant test file names supplied, [existing tests](#can-existing-tests-tell-us-when-to-retry) let 95 of 104 testable low-effort failures through. Sometimes the intended change also makes an old assertion obsolete.

![Quality differences on all assignments and cost differences on uninterrupted pairs, with 95% paired bootstrap intervals](harness-samples/preflight-routing.png)

The quality chart shows two-sided bootstrap intervals. The decision uses the more conservative one-sided bound below. A point at zero for the benefit score on reconstructed code reflects the same high attempt on both sides.

## Fresh repairs across ten repositories

We asked whether the issue text alone could tell us when to spend more. The **benefit score** predicts the extra chance of a verified repair from using high effort. The **difficulty score** predicts the chance low effort will fail. Each policy chooses before the first tool call. All four policies use the same two independent submissions per issue, selecting exactly one submission with no revision.

| Policy | Assigned low | Verified out of 236 | Wins / losses vs high | Median worker time | Seconds per verified | Tool calls | Cost per verified on 231 uninterrupted pairs |
|---|---:|---:|---:|---:|---:|---:|---:|
| Always high | 0 | 116 | — | 97.6 s | 297 | 6,827 | 4.27¢ |
| Benefit score | 165 | 116 | 4 / 4 | 77.3 s | 255 | 5,735 | 3.53¢ |
| Difficulty score | 167 | 111 | 4 / 9 | 76.5 s | 264 | 5,805 | 3.68¢ |
| Always low | 236 | 112 | 6 / 10 | 70.4 s | 240 | 5,222 | 3.20¢ |

The [pair ledger](harness-samples/preflight-fresh.csv) and [original interruptions](harness-samples/preflight-interruptions.csv) together give the first-pass results. Verified means the submitted change applied and the complete hidden regression and preservation checks passed. Three workers reached the 900-second limit and one produced a disallowed test edit. All four count as failures. Time is summed worker time, including failed attempts. It excludes the separate grader and the effect of running workers concurrently.

**The hidden-test replay matched on 468 of 468 testable patches.** We reran the [sealed submissions](harness-samples/preflight-recheck.csv) once each with the effort order reversed. Verdicts, return codes, targeted and preserved test counts all agreed. Four invalid attempts had no replay. The 230 passes and 238 failures include the five additional starts used only for sensitivity analysis. The primary comparison still uses the original starts.

Of the 238 failures, [the paired test counts](harness-samples/preflight-counts.csv) show 229 failed a targeted test while preserving the listed regressions and seven also missed preservation checks. Both efforts on `sympy__sympy-23117` passed every listed check but failed an additional test in the same file, `test_issue_and_18715`. Requiring the test command to exit successfully caught both. Repeating the same grader can detect inconsistent outcomes but cannot rule out a shared blind spot in the tests.

### Why the rule did not clear the decision criteria

| Test fixed before the run | Requirement | Observed |
|---|---|---|
| Quality vs high | One-sided 95% lower bound above −3 points | Point estimate 0.00 points, lower bound **−3.82** |
| Cost per verified repair | Upper 95% limit at least 15% cheaper | On uninterrupted pairs, **17.2% cheaper**, interval 9.8% to 24.2% cheaper |
| Complete evidence | All relevant first-pass prices known | 7 requests unpriced on 5 repair assignments |
| Value of picking tasks | Evidence of improvement over simpler choices | Matching the high budget at random within each repository reached at least 116 in 6.55% of 10,000 shuffles |

The 71 assignments selected for high yielded 37 verified on high and 33 on low. On the other 165, high and low each verified 79. Random placement of the same high budget averaged 113.0 verified repairs. Always low was cheaper on uninterrupted pairs, saving 24.9% per verified result, but lost four repairs overall and its conservative quality bound was −6.72 points.

The benefit rule gained one net repair each on Matplotlib and Pylint and lost two on Sphinx. Dropping one repository at a time moved the quality difference from −0.45 to +1.18 points. Dropping one at a time from the priced subset put savings between 16.2% and 18.8%. Resampling whole repositories gave a quality interval of −1.65 to +3.03 points. With just ten repositories, treat that as a sensitivity check. Low ran first on 118 issues and high first on 118. The benefit rule gained one net repair in the former half and lost one in the latter.

### What drove the cost change

Across the 231 uninterrupted pairs the benefit rule saved 0.384¢ per assignment, 4.76 tool calls and 2.37 requests on average. Fewer reasoning tokens accounted for 39% of the cost reduction, fewer uncached input tokens for 38%, fewer cached reads for 12% and other output for 11%. These are accounting contributions. They do not identify a causal effect of caching.

| Sensitivity | Benefit score vs high | Cost per verified vs high |
|---|---:|---:|
| All first attempts | 116 vs 116 | Unknown, incomplete prices |
| Omit five interrupted pairs | 115 vs 116 | −17.2% |
| Substitute only the five additional starts | 117 vs 118 | −18.3% |

The policy selected three unpriced requests, high selected four, and one was shared. Known first-pass spend was $4.1355 for the policy and $5.0106 for high. Both are floors. With equal verified totals, another 12.35¢ or less on the policy side would still meet the 15% point target even if high incurred no extra charge. This calculation cannot establish a confidence bound. The [full accounting method](#replay-the-published-measurements-offline) includes all paid starts, with recovery costs reported separately from the policy comparison.

Across the two new studies we counted 658 model starts, including the six additional starts. The 477 repair starts cost at least $8.82584 at the study rates and the 181 reconstructed starts at least $4.84220. This gives **$13.66804 in estimated metered spend**, plus nine unpriced requests. Of that amount, $0.08580 came from 96 completed responses in the original interrupted starts. This excludes development, review and historical runs.

## Can existing tests tell us when to retry?

**A successful run of the existing tests gave little assurance that the reported bug was fixed.** We ran the same test commands without any of the hidden test changes. This grants the relevant file names in advance. We required a working baseline, a clean exit and continued success for every test that passed on the base. This experiment measured detection only. It did not send feedback to workers.

| Effort | Hidden passes with an existing test result | Hidden failures with an existing test result | Existing tests passed despite hidden failure | Existing tests failed despite hidden pass |
|---|---:|---:|---:|---:|
| Low | 88 | 104 | 95/104 | 6/88 |
| High | 94 | 95 | 88/95 | 8/94 |

Of the ten uninterrupted repairs where high alone succeeded, the low patch failed existing tests once, passed them eight times and had one unavailable baseline. Conversely, 14 patches on eight issues passed the hidden checks and failed existing tests. **For all 14 patches, the reference fix failed every one of the same tests.** The [reference comparison](harness-samples/preflight-conflicts.csv) matched exact test identifiers. An old test can encode behavior that the requested change replaces. Investigate the failed assertion before spending another worker attempt.

The [test ledger](harness-samples/preflight-existing.csv) starts with 231 uninterrupted pairs. There were 192 usable bases. Nine commands returned exit code 4 and 30 pytest project runs exited successfully but reported conflicting or duplicate test identities in the full console output. We skipped all 39 bases in the primary analysis. Three high submissions were invalid on usable bases. One invalid low submission belonged to an unusable base. The resulting 381 worker checks and 231 base checks took 2,837.3 summed seconds. Reference checks on the 18 issues with at least one failing worker test took another 67.7 seconds. Fifteen of these reference patches also failed an existing test.

The [supplementary check](harness-samples/preflight-outer.csv) recovered the 30 pytest bases by reading only the final test summary, excluding output from nested test runners. It added 59 worker checks and resolved the missing high-only win. **Existing tests passed on nine of the ten low patches where high could have recovered the repair.** Across the expanded sample, 107/117 low and 100/108 high patches that failed hidden verification passed existing tests. The reference comparison above covers the primary sample only.

We then ran the [reference fixes on all 222 usable bases](harness-samples/preflight-references.csv), regardless of either worker's result. **47 of 222 reference fixes (21.2%) failed an existing test** even though all 222 passed the updated suite. That includes 39 of 192 primary cases and eight of the 30 additional pytest cases. The benchmark file selection deliberately focuses on tests touched by a change. This percentage does not estimate how often a reference fix breaks an arbitrary repository test suite.

## Would more samples change the recommendation?

**Do not pay for more examples of this rule yet.** The [local assignment check](#what-the-rule-would-have-done-in-this-repository) found the same single-line problem outside the reconstruction. A larger repair panel would leave it unresolved.

For scale, [the planning calculation](../benchmarks/harness/preflight_planning.py) treats the study's observed effects as hypothetical population values. It assumes independent tasks and identical case mix. These are illustrations for a new fixed-size study. They do not change this study's thresholds.

- At four wins and four losses per 236 pairs, a new panel of 236 would have about a 31% chance of clearing the conservative quality criterion alone. At 472 pairs that rises to 72% and at 708 to 91%. The calculation sums the binomial probabilities of each disagreement count and the conditional win count.
- The economic threshold is harder if the true saving is near 17.2%. With the paired log cost-ratio variance estimated on the uninterrupted pairs, a normal approximation gives about 5,200 priced pairs for an 80% chance of a two-sided 95% upper cost-ratio limit below 0.85. At a hypothetical 20% saving it gives about 970 pairs, and at 25% about 230. This is a separate estimate for cost alone. It does not account for repository clustering, unknown prices or uncertainty in the assumed effect.

## What happened on reconstructed worker assignments

We reran 21 coding assignments three times each, with both efforts and identical parent-selected memory. This gives 63 paired observations on **21 distinct assignments**. Fifteen come from the same Python digitization project and the other six from two smaller task families. The [completed pairs](harness-samples/preflight-field.csv) use the installed launcher. Regrading the 180 completed code and documentation submissions reproduced every verdict.

| Policy | Low assignments out of 21 | Round 1 verified | Round 2 | Round 3 | Total out of 63 | Change vs high, points | Cost per verified on 62 uninterrupted pairs | Seconds per verified, all 63 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| High or benefit score | 0 | 7 | 8 | 8 | 23 | — | 11.35¢ | 479 |
| Difficulty score | 9 | 7 | 8 | 7 | 22 | −1.59 | 9.04¢ | 410 |
| Low on localized work | 12 | 4 | 9 | 7 | 20 | −4.76 | 10.96¢ | 485 |
| Always low | 21 | 4 | 9 | 5 | 18 | −7.94 | 9.63¢ | 454 |

Times include launcher overhead. We measured each shortlist lookup once, reused the selection and charged the same lookup time to every round and policy. The interrupted low start uses only its recorded request span. Verified counts are first-pass results. The cost column omits the entire interrupted pair. Neither effort verified that assignment in that round.

- **Difficulty looked promising on code.** It matched all high outcomes through round two, then lost `caption` in round three. The 95% interval by assignment for its quality difference was −4.8 to 0 points. On uninterrupted pairs its estimated cost per verified repair fell 20.4%, with a 95% interval from 8.4% to 30.0% lower. Both intervals include outcomes short of the targets.
- **Scope made poor choices.** On localized code, high alone solved four cases and low alone solved one. Two of high's wins were repetitions of `mlcc-powers`. Scope saved only 3.5% per verified repair and spent more time per verified repair than high.
- **Always low fluctuated across runs.** Low trailed by three, led by one and trailed by three. Against high it gained one outcome and lost six. It took fewer tools and less time per attempt, but only 5.3% less launcher time per verified repair. The cost interval ranged from 35.0% lower to 9.3% higher.

### Did the winning effort win again?

On the three reconstructed coding tasks where high alone succeeded in round one, **only one of six later pairs** favored high. The other five tied. No coding task favored the same effort in all three rounds. In the [earlier 102-issue study](harness-repair-effort-transfer.md), six tasks initially favored high. Just two of them favored high in all three rounds, accounting for all four repeat wins. The sole initial low win became two ties. A tie can mean either two passes or two failures.

This helps explain the prediction problem. Even when the task itself repeats, there are few examples of an effort advantage that persists. The [round comparison](../benchmarks/harness/preflight_repeats.py) is descriptive and keeps the original grouping even if the second round produces a different winner.

### Documentation was a separate case

The nine closely related documentation assignments produced 26/27 verified at both efforts, with a different miss each. Low reduced estimated cost per verified result from 0.911¢ to 0.542¢ (40.5% lower) and launcher time per verified result by 35.9%. The 95% quality interval was −11.1 to +11.1 points. This supports a low-effort trial for repetitive, easily checked documentation. Nine tasks cannot establish general quality parity.

### Compaction and the installed launcher

No documentation run compacted. Among the coding submissions, 13 of 62 completed initial low attempts and 23 of 63 high starts compacted at least once. High made 35 context edits against 13 at low. These counts include multi-request summaries. The association reflects the different trajectories and lengths of the runs. It cannot identify whether forcing or disabling compaction would save money.

The repair panel ran on a frozen checkout. The installed launcher used by the reconstructed work received changes for opt-in PGX batching and Pi reviewer reads during collection (`fcabbcb3` and `8f58a4bd`). Neither route was selected. We verified the model, effort, normalized system prompt and assignment for every completed run. The relay shutdown fix landed afterward in `d53ba287`.

## What the earlier issues tell us

The target is **where high effort helps**. A difficult issue can defeat both efforts. Spending more on it saves no repair. We therefore tried separate scores for the benefit of high effort and the risk that low effort will fail. Both use the text of the request alone.

The [historical ledger](harness-samples/preflight-history.csv) has 558 matched low/high observations on 354 issues at 352 base commits in 11 repositories. The 102 transfer issues each have three pairs. We averaged those pairs within an issue before adding results. A verified count in this table is the sum of issue-level success rates. Estimated model spend and worker time include unsuccessful starts. Time excludes the separate grader.

| Policy | Assigned low | Verified equivalents out of 354 | Cost per verified | Change vs high | Seconds per verified | Tools per assignment |
|---|---:|---:|---:|---:|---:|---:|
| Always high | 0 | 283 | 1.647¢ | — | 124.1 | 20.35 |
| Predicted benefit of high | 240 | 272 | 1.344¢ | −18.4% | 107.8 | 16.99 |
| Predicted difficulty | 262 | 275 | 1.269¢ | −23.0% | 100.0 | 16.61 |
| Always low | 354 | 273 | 1.158¢ | −29.7% | 96.2 | 15.33 |

**The benefit score spent the extra effort in the wrong places.** On the 114 issues it sent to high, low solved 92 and high solved 91. On the other 240, high solved 192 against 181 for low. The policy lost 3.11 percentage points versus high and cost more than always low. Randomly moving the same number of high assignments around within each repository averaged 275.42 verified equivalents over 10,000 draws. In 93.6% of draws random placement matched or beat the policy on quality. In 52.3% it also cost no more per verified repair.

Only 35 of 354 issues had different mean success at the two efforts. High did better on 23, low on 12. Among the 112 comparisons of one issue of each kind from the same repository, the benefit score ranked the high-favoring issue ahead just 38.4% of the time, allowing half credit for ties. Those comparisons reuse issues and are descriptive.

Low saved 25 seconds, five tools and 0.424¢ per assignment on average. Of that saving, 44% came from 3,132 fewer reasoning tokens, 32% from fewer uncached inputs, 12% from fewer cached reads and 11% from other output. The percentages round independently. The larger cost reduction per assignment shrinks when divided by the lower number of verified repairs.

Django contributed 209 of the issues. Dropping Django from the evaluation reduced the observed quality deficit to 0.23 points, with 20.9% lower cost. The new panel covers ten other repositories. Its results cannot settle what to use on Django.

Counting every pair equally instead gives 450/558 for the benefit policy, 465/558 for high and 449/558 for low. Against high, the benefit policy gained seven and lost 22. Its quality change was −2.69 points with a 95% interval of −4.91 to −0.69. Estimated cost per verified repair fell 20.8% with an interval of 15.6% to 26.0% lower. Those intervals resample whole issues and preserve all their repetitions. This weighting gives three times as much influence to each transfer issue.

We used the [documented corrections](harness-repair-effort-transfer.md) to 12 scikit-learn attempts and the completed transfer ledger. Its five earlier interruptions are outside these prices. Earlier studies varied in project guidance and verification. We knew their aggregate results before this experiment.

### How the score treats real briefs

On [30 reconstructed assignments](harness-samples/preflight-prior.csv), the benefit score selected high every time. That policy cannot save anything on this workload. All 30 requests were single lines. The historical issues ranged from two to 270 lines. Rewrapping the same words at 72 columns changed four decisions to low. Wrapping at 50 columns changed nine. Replacing just the line count with the training median changed 21. These are score diagnostics. No worker received a rewritten task.

### What the rule would have done in this repository

We also scored **30 distinct, previously delegated briefs** from this checkout. Every original was one line. The benefit rule chose high for all 30, so it would have saved nothing here either. Changing only whitespace affected both rules.

| Number sent to low, out of 30 | Original | Wrap at 100 columns | 72 columns | 50 columns |
|---|---:|---:|---:|---:|
| Benefit | 0 | 13 | 15 | 17 |
| Difficulty | 3 | 26 | 28 | 30 |

These are decisions only. We have no paired outcomes for these assignments. They are separate from the reconstructed set above. The journal lacks audited code and documentation labels for this sample, so we kept it together. It may include experiments outside the benchmark flag.

The [local coverage script](../benchmarks/harness/preflight_coverage.py) used initial FreeHand `compact-both` worker starts marked non-benchmark before 10:29:57 UTC on December 20, 2026. Of 234 starts, 57 lacked an available task file and 147 had a different working directory. We checked the recorded directory before reading the rest of the assignment. All 30 remaining files matched the offline launcher template. We removed everything through the launcher instructions, including memory, and deduplicated exact briefs. The script prints counts only. To repeat with the same private records, run `python3 -B benchmarks/harness/preflight_coverage.py "$HOME/.local/state/delegate" "$PWD"` in Bash at the original checkout root. Retention can change the sample.

Missing, unreadable and ambiguous records are excluded and counted. With no matches the diagnostic fails. Repeated start IDs also fail. We tested missing files, duplicate boundaries up to 100 copies, wrong directories, the cutoff and memory exclusion on synthetic data. A second extraction agreed on all 30. Review reproduced two failures. An unreadable file exposed its path in the error message, and a marker inside the context could be mistaken for the assignment. The script now counts read errors without printing paths and requires the marker after the context closes. The 30 assignments and decisions stayed identical. In 12 alternating runs per version, median selection and scoring time after loading training data went from 179 to 180 ms. There is no stored decision or change to the launcher.

### Removing the line-break effect

**The decisions became stable under wrapping. The savings were still too small.** In an exploratory replay we collapsed whitespace to single spaces before extracting features from both the 354 training issues and the evaluation inputs. Neither worker saw rewritten instructions. We kept both prediction targets, the ridge penalty, repository exclusions, training quantile and first-pass accounting fixed. We specified this change in `4995234c` **after** seeing the primary results.

| Sample | Score | Distinct tasks sent to low | Verified vs high | Savings per verified result on uninterrupted pairs |
|---|---|---:|---:|---:|
| Repairs | Benefit | 144/236 | 116 vs 116 | 14.6% |
| Repairs | Difficulty | 159/236 | 113 vs 116 | 13.0% |
| Reconstructed code | Benefit | 4/21 | 24 vs 23 | 7.3% |
| Reconstructed code | Difficulty | 17/21 | 18 vs 23 | 14.3% |
| Reconstructed documentation | Benefit | 0/9 | 26 vs 26 | 0% |
| Reconstructed documentation | Difficulty | 9/9 | 26 vs 26 | 40.5% |

On repairs the revised benefit rule won three and lost three. Its quality lower bound was −3.41 points and estimated savings ranged from 7.8% to 20.9% in the paired bootstrap. Its one extra success in reconstructed code came from one round on a single assignment. The difficulty rule lost five code attempts without gaining any. On the 30 earlier local assignments, the revised benefit and difficulty rules chose low 17 and 29 times respectively. All tested wraps now produced identical features. Those counts tell us nothing about correctness on the local assignments.

The [replay](../benchmarks/harness/preflight_whitespace.py) uses [620 public feature rows](harness-samples/preflight-whitespace.csv) and excludes the private assignments by default. It checks the full task roster and accepts feature columns only. Synthetic failures include duplicate tasks, missing tasks, a hidden label and a nonfinite count. Loading and replaying the published data took 2.4 seconds. Rebuilding the counts from both pinned datasets and original fixtures and running the local check took 7.9 seconds. There is no cache. The public file permits arithmetic replay, while independently checking extraction requires the source texts.

## What was held constant

We pinned the [candidate list](harness-samples/preflight-candidates.csv), [features and decisions](harness-samples/preflight-panel.csv) in `ef88eaf2` before the new model calls. The list comes from historical environment checks on the full SWE-bench test split. Six of 249 candidates were outside scope and six shared a base with a retained or earlier issue. We ran base and reference checks on the remaining 237. One base timed out, `sympy__sympy-16988`, and received no workers. The [control ledger](harness-samples/preflight-controls.csv) keeps all 237 results. These are new attempts on known public issues. This selection favors repositories with working test images and usable tests.

Both efforts used FreeHand `compact-both`, Bash, offline mode and Fireworks DeepSeek 1214 Standard. Estimated cost uses $0.15 per million uncached input tokens, $0.003 per million cached input tokens and $0.60 per million output tokens. Reasoning is included in output. These are the study's fixed accounting rates. There is no independent invoice reconciliation.

The repair workers used the same selected project guidance in each pair, drawn from a small controlled set of notes about the checkout and test runner. The reconstructed tasks used the installed launcher with parent-reviewed project memory in hybrid mode. The parent selected a relevant note for the nine documentation assignments and one coding assignment, leaving the other 20 selections empty. The repeat rounds reused these same choices. The [original no-memory runs](harness-worker-replay.md) are historical context. A difference between those and today's workers cannot be attributed to memory alone.

## Plan before collecting fresh attempts, 20 December 2026

Keep production settings unchanged. Test DeepSeek 1214 Standard FreeHand compact-both with offline Bash. Make the decision once, before the first worker, with no automatic retry. Our goal is at least 15% lower estimated model spend per verified repair than always high with a loss of less than three percentage points in verified repairs. Time per verified repair, median time, tools and tokens are secondary. Compare to always low and to spending the same number of high assignments at random within each repository. Faster failure alone is not a win.

### Training and offline checks

Use the 52 stock location issues, 102 effort-transfer issues, 100 adaptive repairs and 100 verification-depth repairs. Keep only the initial low and high attempts. Apply the documented scikit-learn corrections. Average repeated observations per issue for fitting, weight issues equally and keep all attempts of the same issue together. Retain the original context and grading differences. Use the completed-run ledger for effort-transfer and disclose its five earlier interrupted calls. The in-sample history has already informed our choices.

Predict from the issue statement alone. Use counts of words, characters, lines, code, paths, directories, symbols, requirements, error lines, explicit tests and broad scope terms. Never use outcomes, benchmark difficulty, reference patches, changed files, test metadata, model traces, repository identity or prior effort as features. They may inform auditing and evaluation. Repository familiarity isn't recorded consistently enough to use. Train a ridge regression on high pass minus low pass, with an unpenalized intercept. Transform counts with log(1+x), standardize on training issues and use a penalty of 0.1 times the training issue count on summed squared error. Start high above the training score's empirical two-thirds quantile (nearest rank) and low otherwise. Higher scores mean a larger predicted gain from high. Repeat with low failure as the target as a diagnostic. Report assignment shares, paired outcomes, concentration by repository and the number of cases in which either arm alone worked.

For each test repository remove it entirely from fitting, scaling and threshold selection. Use the same repository exclusion for the new paired runs. These are held-out predictions. Other research has already used these repositories and some issues. No tuning on evaluation feedback. Keep old data, new attempts and historical worker replays separate. An overall result that weights every attempt is distinct from an equal-issue result. Report both where repeats matter.

### New paired measurements

Take the verified entries from the [neighbor experiment](harness-neighbor.md) control roster, independent of worker results. Remove duplicate bases, matching problem statements or matching test patch plus target lists against training data and within the panel. Exclude out-of-scope subject matter. Archive the resulting IDs, environments, exclusions, score, threshold and decisions before launch. Recheck base and reference controls. Keep failed controls visible, with no post-score replacements. Use the pinned test images and full test split. Run one fresh low and one fresh high for each included case. Each sees the same task and project guidance. No test feedback is sent back to workers. Randomize paired order with seed 201230 and balance the first effort by repository. Interleave pairs in small blocks so interruption leaves a meaningful prefix. Freeze both submissions before independent grades. Use the existing 900-second per-worker limit. This time budget runs until 19:30 CET. If a batch cannot finish, report the completed prefix, outstanding attempts and costs explicitly. Never stop or add tasks based on grades.

Compare total spend divided by verified repairs including failed attempts. Use paired 10,000-draw task bootstrap intervals (seed 201230), plus a repository-cluster sensitivity and leave-one-repository-out comparisons. For the new single-draw pairs use a one-sided 95% quality lower bound formed by subtracting an exact 97.5% upper bound on loss probability from an exact 97.5% lower bound on gain probability. This conservative bound needs at least 122 independent pairs even at perfect agreement. For a strong recommendation require this lower bound above −3 points, the upper 95% paired bootstrap limit on relative spend per verified repair at or below −15%, complete evidence and evidence that choosing tasks improves the cost-quality tradeoff over simple alternatives. Report point targets separately. Paired differences on this panel do not establish deployment performance.

### Historical delegation

Replay first attempts on the earlier worker assignments. Separate code from related documentation tasks. Score the actual brief with the full SWE training set. When feasible, also exercise fresh workers with parent-reviewed project memory and the installed launcher. Relate those measurements to the original no-memory replay without attributing differences between runs to memory alone.

### Evidence and failure handling

1. Reject missing pairs, unexpected routes, contradictory counts, duplicate trial IDs and nonfinite usage. Mark ungradable results separately. An unresolved cost cannot prove savings.
2. Keep failures in the denominator of the success rate and all charged attempts in total spend. Missing checks never create a verified success. Report undefined ratios explicitly.
3. Require working base and reference tests and clean input trees. Confirm both requested effort and actual model traffic. Reconcile checks, timing and original receipts in private for fresh results.
4. Bind the input rosters, extraction and training code, model inputs, assignments, images, patches and grading results. The public CSVs can replay arithmetic without storing prompts or private files.
5. On restart reuse only matching complete records. Preserve partial attempts for inspection. Keep interruption costs separate from completed response prices where necessary.
6. Label retrospective, prospective and hypothetical comparisons. A chosen high outcome is the identical high attempt in both policies. No retry is credited as a first pass.
7. Test deliberate mismatches and invalid or missing values. Time the checks. Keep known failures in regression tests.
8. Treat exclusion of an issue as a change in coverage. Never convert an infrastructure failure to a passing result or select favorable worker runs.

### Additional field check fixed during the first round, 12:26 CET

The historical brief-only model assigned high to all 30 earlier worker tasks. The [existing scope labels](harness-worker-replay.md#does-scope-predict-the-best-setting) predate the current study. As a secondary diagnostic, assign low to localized tasks and high to multi-file and standalone work. This uses no outcomes from the new launcher measurements. The original task names and historical performance are already known. Include always low, always high and the difficulty score for context. Separate the 21 coding assignments (12 localized) from the nine similar documentation assignments. Neither subset can establish general equivalence.

Repeat all 30 fresh pairs twice more if time permits. Reuse the original checked fixtures and the same reviewed selections. Shuffle tasks with seeds 201231 and 201232, alternating which effort goes first for each task. No worker sees other runs, scores or feedback. Retain all metered starts, compactions, test failures and incomplete records. Treat these as repeated measurements of the same assignments. Show per-round results and a paired bootstrap by assignment. Count lookup time once per policy and assignment per round. Keep the existing no-memory observations separate. The cost target and primary prospective test stay unchanged.

### Interruption disposition fixed before restarting affected assignments, 12:42 CET

Six workers ended with the same local relay HTTP error in a short interval. Two of their relays were still waiting on an upstream socket after the clients had exited. The relay can map several upstream exceptions to the same status, so the cause is unknown. The five repair assignments are 32–36 in the control ledger. The other affected start is the first low `units` worker in round one of the reconstructed assignments.

Count each interrupted start as unverified. Retain the completed request charges and mark the remaining requests unpriced. Use observed worker time through the terminal error where cleanup stalls, and disclose that distinction. Do not treat unknown prices as measured zeroes or claim the economic criterion was met. Continue untouched assignments, including the other effort in each affected pair. Keep the original failed folders and trace evidence. For a separate sensitivity only, run the interrupted effort once more with identical input, no test feedback and the original settings. This applies only to terminal transport errors without a submitted result. No new sample for a timeout at the study limit, a bad patch or a failed test. Also report the paired subset with no interrupted start. Count all work in experiment totals. Preserve incomplete records if recovery itself fails.

## Reproduction and audit trail

### Replay the published measurements offline

From the repository root, use Python 3.14 and PyYAML. Matplotlib is needed only for the figure. These commands create local files and make no provider calls. In a clean checkout with an empty home directory and only PyYAML 6.0.3 available outside the standard library, all nine JSON reports reproduced byte for byte and all 55 focused tests passed. We reproduced the figure with Matplotlib 3.11.0.

```bash
/bin/bash <<'BASH'
set -eo pipefail
out=$(mktemp -d)
h=benchmarks/harness
d=docs/harness-samples
python3 -B "$h/preflight_report.py" > "$out/history.json"
python3 -B "$h/preflight_planning.py" > "$out/planning.json"
python3 -B "$h/preflight_whitespace.py" > "$out/whitespace.json"
python3 -B "$h/preflight_repeats.py" > "$out/repeats.json"
python3 -B "$h/preflight_existing_report.py" > "$out/existing.json"
python3 -B "$h/preflight_counts.py" > "$out/counts.json"
python3 -B "$h/preflight_report.py" --field "$d/preflight-prior.csv" > "$out/prior.json"
python3 -B "$h/preflight_report.py" --file "$d/preflight-fresh.csv" > "$out/fresh.json"
python3 -B "$h/preflight_report.py" --field "$d/preflight-field.csv" > "$out/field.json"
python3 -B "$h/preflight_plot.py" "$out/fresh.json" "$out/field.json" "$out/routing.png"
python3 -B -m unittest discover -s "$h" -p 'test_preflight*.py'
printf 'Results in %s\n' "$out"
BASH
```

The two fresh CSVs contain sealed pairs, including the additional starts needed to finish interrupted assignments. **Read them with the [interruption ledger](harness-samples/preflight-interruptions.csv).** The report restores the failed original effort, keeps its unchanged partner and checks the first-start order. The main result counts the failed original once. The additional start appears only in `sensitivity.complete_pairs` and the experiment total. The `uninterrupted_pairs` sensitivity omits affected pairs entirely. The reports suppress relative price comparisons with missing prices. They keep the available model charges as floors. The timed interval for an interrupted relay spans the first request through the final HTTP error. It excludes time the closed client spent waiting for relay cleanup.

Public files support arithmetic replay, including rebuilding the score from counts and checking the assignments. They cannot establish that the private transcripts and grades are authentic. The historical benchmark inputs and task environments require the pinned datasets, DuckDB and existing test images. Rebuilding the brief formatting diagnostic with `preflight_shift.py` requires the original fixture repositories. To regenerate normalized counts add `--rebuild "$FULL" --features "$out/new.csv"` to the whitespace command with a new output path and compare the file with the published CSV. The optional `--local "$HOME/.local/state/delegate" "$PWD"` adds counts for the private sample.

### Recreate or inspect the private experiment

1. The original controller used `ef88eaf2`, the grade script from `4d511bfc` and the empty-selection correction from `66d2bae3`. The commands below reconstruct that snapshot and the later audit scripts. The source hashes matter even for offline re-export. Issue extraction also requires the local verified split.
2. The live study used three or four worker slots, with both submissions sealed before grading. Add `--prefix` at export and report time for the contiguous graded prefix. This disables the decision. Use `preflight_inventory.py ROOT` to list pending, partial and additional starts.
3. Use a **Git checkout with history** for reconstructed worker assignments. The fixtures read earlier commits in this repository, the digitizer and the firmware project. A source archive alone failed at `git show 7619a595`. For an isolated copy, run `git clone --local . "$OUT/field-source"` in Bash from the original repository and check out `7e31fb57` in that copy. The two archives below are for the repair experiment. The public arithmetic replay needs none of these private checkouts.
4. From the worker checkout run `preflight_field.py --prepare BASE` with a private absolute path under `/private/tmp`. Review the shortlists and place only the selected excerpts in `BASE/memory/TASK.md`. Leave an empty selection absent. The first paid round uses `preflight_compaction.py BASE --live -j 1`. The next two use `preflight_rounds.py BASE --round 2 --round 3 --live -j 1`. Different rounds may overlap in distinct worktrees. Regrade with `preflight_field_export.py BASE --out OUT/preflight-field.csv`. The independent inventory uses `preflight_inventory.py BASE --field`.
5. The interruption ledger is specific to these runs. `preflight_interruptions.py RAW --out OUT/preflight-interruptions.csv` verifies five original archives plus the preserved raw journal for the stranded Matplotlib process. A new experiment needs its own incident accounting. Never merge its completions with this ledger.

Use absolute paths. Export `ROOT` for the private run directory, `FULL` for the full Parquet file and `OUT` for a new private output directory. The following block prepares both frozen source trees under `OUT`. The control run uses offline test containers. It can reuse receipts from an existing root. It makes no provider calls.

```bash
/bin/bash <<'BASH'
set -euo pipefail
umask 077
mkdir -p "$OUT"
mkdir "$OUT/controller" "$OUT/study"
git archive ef88eaf2 | tar -xf - -C "$OUT/controller"
git archive 7e31fb57 | tar -xf - -C "$OUT/study"
h=benchmarks/harness
git show "4d511bfc:$h/preflight_grade.py" > "$OUT/controller/$h/preflight_grade.py"
git show "66d2bae3:$h/preflight_empty.py" > "$OUT/controller/$h/preflight_empty.py"
cd "$OUT/study"
export PYTHONPATH="$OUT/controller/$h"
python3 -BP "$PYTHONPATH/preflight_data.py" "$FULL" --out "$OUT"
for ledger in history panel; do
    cmp "$OUT/preflight-$ledger.csv" "docs/harness-samples/preflight-$ledger.csv"
done
python3 -BP "$PYTHONPATH/preflight_controls.py" "$ROOT" "$FULL" --live -j 2
python3 -BP "$h/preflight_export.py" "$ROOT" "$FULL" --controls-only --out "$OUT"
BASH
```

**A fresh screen can produce a different study.** The repeat admitted 237 issues. The original replay expects 236 pairs and 472 receipts. The next block compares the task IDs, order, first effort and eligibility before any paid call. Stop the exact reproduction if they differ. For a new study, freeze its own roster and update the expected receipt count and incident accounting before launching.

The worker launch below incurs provider charges on a fresh matched panel. The remaining commands grade the submissions, repeat the tests and export the pairs offline. We tested the roster comparison with both recorded screens. The original matched and the repeat stopped at the changed SymPy row. The comparison reads the first four fields, which are comma-free in this export format. It takes less than a second and uses freshly exported controls.

```bash
/bin/bash <<'BASH'
set -euo pipefail
umask 077
cd "$OUT/study"
export PYTHONPATH="$OUT/controller/benchmarks/harness"
cut -d, -f1-4 docs/harness-samples/preflight-controls.csv > "$OUT/expected-order"
cut -d, -f1-4 "$OUT/preflight-controls.csv" > "$OUT/current-order"
cmp "$OUT/expected-order" "$OUT/current-order"
python3 -BP - "$ROOT" "$FULL" --live -j 4 <<'PY'
from preflight_empty import installed, launch
with installed():
    launch.main()
PY
python3 -BP benchmarks/harness/preflight_empty.py "$PYTHONPATH/preflight_grade.py" "$ROOT" "$FULL" --live
python3 -BP benchmarks/harness/preflight_recheck.py "$ROOT" "$FULL" "$ROOT/recheck" --run-tests --out "$OUT/preflight-recheck.csv"
python3 -BP benchmarks/harness/preflight_empty.py benchmarks/harness/preflight_export.py "$ROOT" "$FULL" --out "$OUT"
BASH
```

### Replay existing tests without launching workers

These commands use the original private repair root, the local dataset, the archived study and pinned images. Export an absolute path for `VISIBLE`, using a new directory on first execution. Remove `--run` to re-export the same receipts without running tests. Compare the resulting files with the published ledgers when re-exporting the original receipts. A new execution gets new times and receipt digests.

```bash
/bin/bash <<'BASH'
set -euo pipefail
umask 077
cd "$OUT/study"
h=benchmarks/harness
python3 -B "$h/preflight_existing.py" "$ROOT" "$FULL" "$VISIBLE" --run --out "$OUT/preflight-existing.csv"
python3 -B "$h/preflight_conflicts.py" "$ROOT" "$FULL" "$VISIBLE" "$OUT/preflight-existing.csv" --run --out "$OUT/preflight-conflicts.csv"
cp "$OUT/preflight-existing.csv" docs/harness-samples/preflight-existing.csv
python3 -B "$h/preflight_outer.py" "$ROOT" "$FULL" "$VISIBLE" --run --out "$OUT/preflight-outer.csv"
cp "$OUT/preflight-outer.csv" docs/harness-samples/preflight-outer.csv
python3 -B "$h/preflight_references.py" "$ROOT" "$FULL" "$VISIBLE" --run --out "$OUT/preflight-references.csv"
mkdir "$OUT/second-reference"
cp "$VISIBLE"/*-base.json "$OUT/second-reference/"
python3 -B "$h/preflight_references.py" "$ROOT" "$FULL" "$OUT/second-reference" --run --out "$OUT/preflight-references-repeat.csv"
BASH
```

The outer-summary script checks the base receipts against the existing-test ledger. The copies above update only the disposable archive under `OUT`. A changed set of excluded bases needs a new supplementary analysis. For re-export of an existing second reference run, omit the last directory creation and copy, and use the original repeat directory as the third positional argument.

### Relay shutdown

Two local clients returned errors but their relay threads remained blocked on an upstream socket. The launcher waits for those threads, so even a finished client could hold a slot indefinitely. The local HTTP 400 response does not identify the upstream fault. The cleanup change only addresses the observed wait after the client exits.

A loopback provider sent one completed stream and stalled before sending headers for the next call. The old gateway blocked until the test released the peer after two seconds, failing the regression in 2.347 seconds. Calling the existing upstream cancellation routine at teardown let the test finish in 0.221 seconds. A separate reproduction also failed before the change and passed afterward. Thirty normal mock streams per build retained all usage. Median gateway time was 54.4 ms before and 54.7 ms after. This is a local overhead check.

The check requires that the provider actually received the stalled request, that the client closed and that no upstream socket is still active after teardown. An incomplete stream cannot count as a completed response. The regression checks that both requests were attempted and only the first was metered. There is no cached success. A missing receipt keeps the price unknown. The change closes registered sockets before joining the request handlers. It does not impose a new timeout on running workers or bound DNS and connection setup.

### Repeatability check planned during collection, 15:30 CET

Repeat the hidden checks on every submitted repair patch once in a new container using the same pinned image, base, test patch, test inventory and 300-second limit. Reverse the effort order within each pair. The original verdicts stand even if the replay disagrees. This is a check for unstable outcomes, with the same test implementation and no extra model calls. Any invalid or missing patch stays invalid and gets no test run. Preserve a new private receipt bound to the patch and original grade. Compare the pass verdict, process return code and individual test counts separately. Flag missing replays and infrastructure errors. A match between two unavailable results establishes nothing. Exercise the comparison on deliberately different verdicts, including absent and incomplete evidence. Measure the extra test time.

The repeat took 1,612.6 summed grader seconds. Reading the 472 private receipts again, without running tests, took 6.2 seconds and reproduced the CSV byte for byte. A separate join checked the original run ID, patch and grade digests, the new receipt digest and the result fields other than timing and raw console output. It took 144 ms. Synthetic checks distinguish changed verdicts, changed test counts, unavailable results, invalid patches and missing grades.

The public [count replay](../benchmarks/harness/preflight_counts.py) joins the two sets of test counts by run, checks both inventories against the control and recomputes the verdict. It rejects changed return codes, negative pass counts and totals changed to zero or millions. To re-extract from the original private receipts use `python3 -B benchmarks/harness/preflight_counts.py --extract "$ROOT" "$ROOT/recheck" --out "$OUT/preflight-counts.csv"` in Bash with the original repeat directory. This took 0.35 seconds. Console logs and raw test identifiers stay private.

### Can an effort advantage repeat on the same assignment?

As a separate diagnostic, take the three-round panels and use round one to group tasks by which effort alone succeeded, or whether the two tied. Count how often the same effort wins, the opposite effort wins or both tie in the next two rounds. Check how many tasks favor the same effort in every round. Use corrected historical outcomes and first-pass field results. Keep documentation separate. This examines how stable the observed labels are. It never uses follow-up outcomes to train or change the original rule.

### Empty shortlist correction before the last 40 pairs, 16:07 CET

The original runner required a nonempty excerpt even though the launcher permits an empty reviewed selection. The first 196 pairs were already sealed. Before launching the rest we checked their shortlists. For `sphinx-doc__sphinx-9104` and `pydata__xarray-3905`, the only candidate was the irrelevant release note. Keep the recorded lookup, an empty file, zero bytes of memory and the usual hybrid setting on both efforts. Do not select a different note or repeat the lookup. Bind the supplemental audit to those two input records. Require the exact assignment after the environment header, with no added memory, and check the same wire traffic, model, tools, usage and prompt as on the other cases. An injected note or an unreviewed empty selection must fail. Report these two assignments explicitly.

### Checking the control screen again, 17:15 CET

The original screen excluded one issue because the base test hit the time limit. After the worker patch replay, repeat the original base and reference checks on all 237 issues from a new root, one container at a time, using the frozen code and the same 300-second limit. Compare the plan, task order, return codes, targeted counts, preserved counts and eligibility. Keep the original screen and every worker outcome fixed. Even if the excluded task passes the second screen, it has no worker submissions. Report any changed coverage separately. No new worker calls.

The [second screen](harness-samples/preflight-controls-repeat.csv) took 2,104.5 summed grader seconds. All 236 included issues reproduced their eligibility, targeted counts, preservation counts and return codes. The previously excluded `sympy__sympy-16988` passed calibration this time. Its base ran in 71.7 seconds, failed both targeted checks and preserved all 72 other checks. Its reference passed in 68.8 seconds. The different timing does not establish a cause for the original timeout. The issue stays outside the paired study.

### Can existing tests catch failed patches? Plan fixed at 18:07 CET

For the 231 uninterrupted repair pairs, use the same test commands and pinned images but omit the entire hidden test patch. This grants knowledge of the relevant test file names. It is an optimistic choice of where to look and does not simulate a worker finding the right suite. Do not select or change a test based on its result. Require a clean base with a successful exit and at least one unambiguous reported pass. Exclude missing or broken suites explicitly. Check both sealed efforts on that base in fresh offline containers. Invalid submissions remain separate. A green check needs a successful exit and all previously passing test identities still passing. Distinguish an observed test failure from missing evidence or a command error. Compare greens and failures with the original hidden verdicts. In particular, count how often a failing check at low would flag a case where high succeeded. This is a retrospective measurement of detection alone. Leave routing and the original grade unchanged.

An early Sphinx case produced a red result on an accepted patch. For context, replay the reference patch on every issue with at least one observed red worker result. Count exact failed test identifiers that the reference also fails. This is a follow-up on disagreements only. It cannot change a grade or estimate how often reference patches pass across the panel.

### Sensitivity to nested pytest output, 18:58 CET

The 30 excluded bases that exited successfully all came from pytest itself. Its tests can run other test suites and print their results. Inspecting the final outer summary alone gives a clean base for each of the 30. Run the same unmodified test check on both valid submissions for these 30 with the same final-summary parser. Keep this supplementary analysis separate from the primary comparison. Preserve the nine command failures. This also resolves the previously unobserved low attempt on `pytest-dev__pytest-9475` if its outer summary is usable.

The 59 added worker checks took 133.4 seconds. The 30 bases reused the original console logs and their receipt digests. One submission was invalid. The [arithmetic replay](../benchmarks/harness/preflight_existing_report.py) takes about 0.15 seconds. Re-exporting the original checks, reference comparisons and supplementary checks from raw receipts took 1.6, 0.8 and 0.8 seconds respectively. All three reproduced byte for byte.

### Reference fixes on all usable bases, 19:05 CET

The original reference comparison selected only cases where a worker failed an existing test. To remove that selection, run the reference source patch once on every usable base, including the 30 recovered pytest bases. Use the same parser as for that base and no hidden test changes. Use fresh containers even on the first 18 issues. Compare the observed test result with the first reference execution where both exist. Keep all earlier results unchanged. Report missing evidence separately.

The full comparison took 788.3 summed test seconds. The 18 overlapping issues matched the earlier reference results. A [second run on all 222](harness-samples/preflight-references-repeat.csv) took 759.8 seconds and reproduced all 175 clean exits and 47 failures with identical test counts. It reused only the baseline receipts. The public report checks distinct receipts, baseline identities and test counts and reports disagreements explicitly. Synthetic cases include a changed verdict, a missing repeat, a reused receipt and an impossible baseline overlap. The full public test comparison took 0.17 seconds.

The parser requires checkout and test markers and at least one unambiguous pass for a usable baseline. Red means an exit code of 1 and an observed test failure. A missing baseline pass cannot give a green result. We compared the reference against the final pytest summary to avoid counting output from an inner test run. Review reproduced a false match from nested output, an observed failure mislabeled as unavailable and an impossible number of missing tests. The corrected checks reject these examples. Further tests cover missing markers, empty results, duplicate output up to 1,000 copies, invalid receipts and charging the same reference check twice. The private records bind the original plan, worker patch, grade and execution code. The published counts cannot independently authenticate console output.
