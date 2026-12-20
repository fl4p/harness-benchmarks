# Does checking related implementations improve repair quality?

**Keep FreeHand compact-both unchanged.** Asking the agent to look for parallel implementations produced two extra passes in 59 multi-file pairs and four in 71 SymPy pairs. Only one of the four remained on the 54 issues absent from the older verification table. On issues selected because past repairs omitted important changes, the scope instruction lost three passes over three rounds. None of the three comparisons established a reliable advantage. A blinded review also found that five of the eleven repeat issues had no target test directly measuring the reported symptom.

First check whether hidden tests directly exercise each reported bug. Then run a [blinded review of fixed patches](#proposed-follow-up) on the issues that meet that criterion. Ask a reviewer to name one concrete behavior the patch leaves wrong and produce a failing check before allowing a revision. Compare against an equally budgeted ordinary review. Measure detection on the original patches first, including false alarms on known passes. Then measure verified gains, regressions and cost after revision on held-out issues. Naming the same files often led to different edits.

## Results from 326 trials

The first two panels have one pair per issue. The repeat panel has three new pairs per issue on 11 of the primary issues. Up, down and tied count issues by the change in total passes. Differences are scope minus baseline in percentage points. Keep the three estimates separate.

| Sample | Baseline | Scope | Issues up/down/tied | Difference in pp [95% CI] | Exact p |
|---|---:|---:|---:|---:|---:|
| [Multi-file](harness-samples/scope-multi.json) | 19/59 | 21/59 | 2/0/57 | +3.4 [0.0, 8.5] | 0.500 |
| [SymPy](harness-samples/scope-fresh.json) | 30/71 | 34/71 | 7/3/61 | +5.6 [-2.8, 14.1] | 0.344 |
| [Repeat](harness-samples/scope-repeat.json) | 5/33 | 2/33 | 0/2/9 | -9.1 [-24.2, 0.0] | 0.500 |

Eight repeat issues failed in all six attempts. Baseline won one round on Sphinx 7831 and two on Sphinx 8058. Sphinx 7906 split one round each with a shared pass in the other. See the [round-by-round results](harness-samples/scope-repeat-paths.csv). These are selected difficult issues and give a poor estimate of general repair rates.

### Did the instruction reduce missed changes?

For each eligible failed submission that edited some but not all reference Python files, I appended just the untouched reference Python changes and reran the tests. This uses the reference solution solely as a diagnostic after submission. Counts here are attempts, including repeated identical patches. The earlier archive analysis below counts distinct patches.

| Panel | Baseline rescued / partial failures | Scope rescued / partial failures |
|---|---:|---:|
| Multi-file | 8/29 | 8/31 |
| SymPy | 2/12 | 2/9 |
| Repeat | 22/23 | 22/24 |

In each panel the [diagnostic replays](harness-samples/scope-new-rescue.csv) rescued equal numbers of baseline and scope attempts. All 128 combined patches applied cleanly. The two arms sometimes failed on different issues. On all eight primary issues, both arms omitted exactly the same reference files. Seven of those eight pairs had different patch hashes. In the repeat panel, scope named all reference paths before the first apparent write in [27 of 33 attempts](harness-samples/scope-repeat-mentions.csv), compared with 21 at baseline. Yet in 19 of its 22 rescued attempts, it had already named every omitted path at some point. Baseline did so in 15 of 22. A command may mention a file without reading it. The write heuristic looks for common shell and Python edit patterns and can miss other methods.

Across all trials, the [primary](harness-samples/scope-multi-mentions.csv) and [SymPy](harness-samples/scope-fresh-mentions.csv) command records show much smaller shifts in naming all reference paths before the first apparent edit, from 39 to 41 and 58 to 60 respectively. The [SymPy ledger](harness-samples/scope-fresh-paths.csv) shows 50 baseline and 55 scope attempts touching all reference paths. The repeat ledger shows eight and six.

### Do the tests measure the reported problem?

A separate reviewer evaluated the 11 repeat issues using the issue statement, test diff and target names, without access to model outcomes. I checked the distinctions against the test patches. This is a retrospective assessment on a deliberately difficult sample.

* **Five had no direct target for the stated symptom.** Sphinx 7351, SymPy 13441 and SymPy 22383 are detailed below. Pylint 6556 had a relevant functional fixture in the test diff, but its two named targets covered message blocks and deprecation. Sphinx 7906 checked suppressed index entries with a new `:noindexentry:` option. Its targets did not check cross-references or permalinks using the reported `:noindex:` option.
* **Two measured a related case.** Seaborn 3202 tested empty data without the reported partially crossed facets. Sphinx 7831 exercised an annotated context manager function instead of the reported method with a type comment.
* **Four included direct behavior checks.** Seaborn 2979 covered wrapped labels, Sphinx 8058 checked merged catalog content, Sphinx 8362 checked decorated class signatures and SymPy 21527 used the problematic coefficient in a linear system.

A direct target can coexist with extra conditions. Four issues showed the same pattern across all eight attempts each, counting the original pair and three repeat pairs. Each attempt missed exactly one target test, preserved the existing tests, and passed after appending the same omitted reference changes for that issue. The table compares the original issue with the test that still failed. These are exploratory observations from the archived grades and test patches. No scores were changed.

| Issue | What the issue described | What was still failing in all eight attempts |
|---|---|---|
| Seaborn 2979 | Distinct X labels with wrapping set to two | A single row of Y subplots with wrapping set to one |
| Sphinx 8362 | Autodoc signature of a decorated class | The default signature of a wrapped bound method in the inspection helper |
| Sphinx 7351 | Silent choice between source files with the same stem | Deduplication of repeated formatted warnings |
| SymPy 13441 | Slow `count_ops` on large expressions | Inverse combination of symbolic expressions containing infinity |

On Seaborn 2979, all eight attempts passed both hidden label checks. On Sphinx 8362, all eight passed the decorated-class check. Every one of these 16 attempts named all reference paths before the first apparent edit. They still missed a related requirement. On Sphinx 7351 and SymPy 13441 the sole target test measured the behavior in the right column. That leaves the user-visible file choice and performance questions unresolved by the score.

The test-edit rule also interacts with task selection. All nine rejected submissions came from two SymPy issues. Issue 22383 asked to drop Python 3.6 from CI. Seven of eight attempts edited `bin/test_travis.sh`, which the harness classifies as a test. The sole target test checks how `Float` handles underscores. Issue 24353 concerned a broken benchmarking command. Both attempts edited benchmarking code under `sympy/testing/`, a prohibited directory. These issues were ties and remain in the denominators. A task may have reliable base and reference grades yet be poorly suited to judging the requested change.

The reviewer also examined the 12 issues with different outcomes in the two single-round panels, still without seeing which arm passed. The two primary issues both had at least one direct target. On pytest 9475, both arms passed the direct `deselected` target. Only the additional warning check separated them. Xarray 4750 directly checked the row cap, although the assertion would allow an empty result.

Three of the seven scope wins in SymPy had only indirect targets. Issue 15685 checked the scale of a printed base unit instead of the reported voltage-to-current conversion. Issue 17067 used a reduced trigonometric transformation without testing the reported simplification. Issue 17103 tested generated TensorFlow code without asserting that the deprecation warnings disappeared. Among the seven SymPy disagreements with at least one direct target, scope won four and lost three. The three indirect wins were all outside the older verification table. Of the four disagreements both absent from that table and judged to have a direct target, scope won SymPy 18744 and baseline won 13301, 13309 and 16221. These four post hoc cases are too few to estimate a treatment effect. This breakdown concerns the disagreements alone. The 61 tied SymPy issues were not reviewed for this classification.

For a new sample, inspect test relevance and whether the task can be completed under the edit restrictions before seeing model output. Record direct reproductions, related cases, and requirements absent from the issue separately. That would make a failed grade easier to interpret.

### Cost and verification

| Trials | Requests | Tools | Metered USD | USD per pass | Unmetered requests |
|---|---:|---:|---:|---:|---:|
| [Multi-file baseline](harness-samples/scope-multi.csv) | 1679 | 2161 | 1.6725 | 0.0880 | 0 |
| [Multi-file scope](harness-samples/scope-multi.csv) | 1731 | 2313 | 1.7395 | 0.0828 | 0 |
| [SymPy baseline](harness-samples/scope-fresh.csv) | 2015 | 2275 | 1.8285 | 0.0609 | 0 |
| [SymPy scope](harness-samples/scope-fresh.csv) | 1988 | 2321 | 1.8783 | 0.0552 | 1 |
| [Repeat baseline](harness-samples/scope-repeat.csv) | 964 | 1155 | 0.8237 | 0.1647 | 0 |
| [Repeat scope](harness-samples/scope-repeat.csv) | 1050 | 1315 | 0.9252 | 0.4626 | 0 |

The table includes failed trials. Metered usage across scored trials came to **$8.868** at the study rates, rounded. One SymPy scope request lacked usage. Six smoke checks cost $0.00144 in total and interruption retries added at least $0.10177 with 83 unmetered requests. Together these add up to about $8.971 in recorded usage. The [primary](harness-samples/scope-multi-overhead.csv), [SymPy](harness-samples/scope-fresh-overhead.csv) and [repeat](harness-samples/scope-repeat-overhead.csv) overhead records are separate. Treat small shifts in cost per pass cautiously because so few outcomes changed.

**Cost per verified fix remains uncertain.** Scope cost 5.9% less per pass on the primary panel, with a paired bootstrap interval from 24.5% less to 15.8% more. On SymPy the metered estimate was 9.4% less, with an interval from 29.7% less to 15.0% more. Neither establishes savings. Scope cost 181% more per pass on the repeat panel, where 3,475 of 10,000 resamples had zero passes in at least one arm. A finite interval based only on the remaining draws would be misleading.

For this exploratory calculation, initialize Python's `random.Random(20261220)` separately per panel. Draw the original number of issues with replacement using `choices` on sorted IDs, retaining all trials for each drawn issue. Sum metered spend in integer nanodollars including failed trials, divide by passes within each arm and compute the percentage change relative to baseline. Use the linearly interpolated 2.5th and 97.5th percentiles over 10,000 draws. These intervals describe variation across the measured issues and omit any additional spend for missing usage.

Five worker timeouts and nine disallowed test edits counted as failures. All 312 eligible submissions reproduced their verdicts in independent grading, with 111 distinct issue and patch combinations in the primary panel, 123 in SymPy and 55 in the repeats. Repeated identical submissions within a panel share a replay. Two combinations recurred across panels, giving 289 independent replay jobs and 287 globally unique issue and patch combinations. One timed-out worker also left an empty patch, so the grade reason for that record is empty patch. Among eligible submissions, one primary scope patch and two SymPy patches in each arm missed at least one preservation test. No repeat submission missed one. A passing grade covers the calibrated tests only.

### How robust is the difference?

| Sample | Baseline | Scope | Issues up/down/tied | Difference in pp [95% CI] | Exact p |
|---|---:|---:|---:|---:|---:|
| [Multi-file without provider interruptions](harness-samples/scope-multi-uninterrupted.json) | 18/56 | 19/56 | 1/0/55 | +1.8 [0.0, 5.4] | 1.000 |
| [SymPy without older matches](harness-samples/scope-fresh-54.json) | 26/54 | 27/54 | 4/3/47 | +1.9 [-7.4, 11.1] | 1.000 |
| [SymPy without provider interruptions](harness-samples/scope-fresh-uninterrupted.json) | 29/68 | 32/68 | 6/3/59 | +4.4 [-4.4, 13.2] | 0.508 |
| [SymPy without slowdown overlap](harness-samples/scope-fresh-contention-excluded.json) | 30/69 | 33/69 | 6/3/60 | +4.3 [-4.3, 13.0] | 0.508 |
| [Repeat without slowdown overlap](harness-samples/scope-repeat-contention-excluded.json) | 2/21 | 0/21 | 0/1/6 | -9.5 [-28.6, 0.0] | 1.000 |

The SymPy result depends on sample composition. Three of the four net gains were on 17 issues seen in the older verification table. On the other 54, scope gained four and lost three. This overlap does not establish that the agent had access to earlier work. It limits how much independent evidence the 71 issues provide. Only one of the four net gains came from the 16 multi-file SymPy issues, where baseline passed two and scope passed three.

Provider interruptions occurred during a DNS outage and affected three primary and three SymPy issues. Eight of the 80 interrupted attempts had metered usage. The interruption analysis excludes all trials of each affected issue. The slowdown sensitivity excludes any issue with a trial overlapping 14:06–14:15 Madrid, using a conservative window chosen after observing slow container responses. A second grader timeout occurred later on SymPy 23808. Removing all six flagged SymPy issues, including this timeout, leaves [28 baseline versus 30 scope passes in 65 pairs](harness-samples/scope-fresh-combined-exclusion.json), exact p = 0.73.

In both grader timeouts the worker had submitted a patch. Both submissions were regraded unchanged with the original 300-second limit and then checked independently. The Sphinx 7906 baseline in repeat round one failed the same four tests twice. The SymPy 23808 baseline passed both times. The worker elapsed field `worker_s` is missing for these two records. No model resampling was used to replace grading failures.

### What the winners changed

The [paired differences](harness-samples/scope-differences.csv) split each winning patch, where possible, into changes on files edited by both agents and changes on files edited only by the winner. Each portion was tested on the original checkout. These exploratory replays use model patches only. Outcomes describe the measured tests, which may omit important behavior.

* **SymPy 15685** concerned unit conversion. Both agents named the units definitions file. Only the scope agent changed it. That change alone passed, setting the scale of the kilogram to one and the gram to one thousandth. Its changes to three other modules failed without it.
* **SymPy 17103** concerned TensorFlow deprecations. The scope agent edited the printer and `lambdify.py`. The printer changes alone passed. The extra file alone failed.
* **Sphinx 7831, repeat round one** went the other way. The baseline change to `sphinx/util/inspect.py` alone passed. Both agents had named that file. The scope agent edited only the type comment module.

The useful distinction is between finding a location, deciding it matters, and producing a change that works there. A file mentioned in a shell command is weak evidence of the first step. Passing after isolating its edits tells us more about the third.

### A case where the winner reversed

On **Sphinx 7906**, both agents named all four reference domain files. Scope passed in rounds one and two, baseline in rounds two and three. In the two rounds with different outcomes the losing patch omitted C and C++. To isolate the effect, I transferred changes between the two agent patches within each round. These combinations contain only worker edits.

| Changes transferred from winner into losing patch | Round 1, scope won | Round 3, baseline won |
|---|---|---|
| [C and C++ domains](harness-samples/scope-sphinx.csv) | JS and Python tests still fail | JS and Python tests still fail |
| [All four domains](harness-samples/scope-sphinx-four.csv) | JS still fails | JS still fails |
| [All four plus shared directives](harness-samples/scope-sphinx-five.csv) | Pass | Pass |

[Withholding each file in turn](harness-samples/scope-sphinx-omit.csv) revealed one exception. In round three, the losing JavaScript module worked with the winning shared directive change. A [two-by-two check](harness-samples/scope-sphinx-factor.csv) held the winning C, C++ and Python changes fixed and varied which patch supplied JavaScript and shared directives. Round one required both winning versions. In round three the winning shared directive sufficed with either JavaScript version. This is specific to these patches. It helps explain why directing an agent to search more files may leave the defect in place.

## Study design recorded before scoring, 20 December 2026

In the [evidence study](harness-evidence.md), an independent review fixed one issue where the first attempt repaired the C parser and missed its C++ counterpart. Test whether a short scope instruction can catch gaps in the original worker session.

> Before editing, trace the reported behavior to its implementation. Look for other entry points or parallel implementations that share the same contract. Use project evidence to decide which are affected. Check each affected path and keep unrelated behavior unchanged. If one shared fix covers them, prefer it.

Compare this addition with unchanged FreeHand compact-both using the same normalized wrapper, Bash tool, Fireworks DeepSeek V4.1 Flash 1214 Standard high, 900-second budget and historical checkouts. Alternate the first arm in a seeded shuffle. Each issue receives a new attempt in each arm. Workers receive only the ordinary issue and source tree. No reference paths, patches, grades or prior trajectories are given to them.

* Primary cohort of 59 previously seen issues across eight repositories. Select all 61 from the 249-issue neighboring-check study with at least two non-test Python files in the reference diff, excluding motivating Sphinx 8117 and overlapping pytest 5559. This retrospective selection measures potential on known multi-file repairs. It cannot be used for routing real tasks.
* Separate holdout of 71 SymPy issues unused in the neighboring and evidence comparisons, the entire remaining calibrated pool from the evidence study. Include single-file and multi-file cases. This is a generalization test within one project. Selection used historical controls. No model outcomes were used to choose these issues. Before scoring, an independent review identified 17 matching IDs in the [older verification study](harness-samples/verification-attempts.csv). Keep all 71 in the planned analysis and report a separate sensitivity for the remaining 54.
* Repeat base and reference calibration, require empty starting patches, keep worker timeouts and test edits as failures. Preserve and replace incomplete provider runs. Independently regrade distinct submitted patches.

Primary measure is the difference in verified success rate, with issue-paired resampling and a two-sided exact sign-flip test. Secondary measures include requests, tools, observed cost per pass including failures, reference file coverage, extra paths and preservation regressions. Unmetered requests make cost a lower bound. Keep cohorts separate. If time permits, use fresh repeated attempts on a seeded subset as a stability check, separate from the primary analysis.

### Fixed-patch diagnostic

Use all 1,473 submitted trials in the earlier neighboring-check study. Flag failed patches touching some but not all of at least two Python source files changed by the reference repair. For each distinct issue and patch hash, append only the reference diff sections for untouched Python source files, then regrade. These are diagnostic counterfactuals using privileged information. Never count them as autonomous fixes. A rescue demonstrates that specific omitted changes suffice in combination with the submitted patch. A failed combination can reflect incompatible implementations. File overlap gives only a rough measure of scope.

### Guard review

1. Failed probes and absent inputs cannot count as passed controls. An incomplete pair invalidates the comparison.
2. Keep all failures, including timeouts and disallowed edits. Test missing and repeated cells, malformed values and altered fingerprints.
3. Exercise the clean checkout, base, reference and real model route before scoring.
4. Save the frozen runner, source data, grading inputs and hashes of the code, prompts and tools.
5. Preserve interrupted attempts separately. Check hashes, transcripts and grades before accepting resumed trials.
6. Label diagnostic patches and incomplete billing separately from measured live trials.
7. Test deliberate corruptions and measure verification time.
8. Keep the held-out tests and repair budget fixed.

### Stability check specified before scoring, 11:41 Madrid

Use archived replay results only to identify issues in the primary cohort with at least one rescue by adding untouched reference files. Draw at most 14 in sorted-ID order shuffled with seed 20261221. Run three additional matched rounds on each selected issue if time permits. Alternate order within issue and cluster by issue. Keep these repeats separate from the primary comparison. The motivating Sphinx case remains excluded.

## Where the original repairs fell short

[Archived submissions](harness-samples/scope-archive.csv) · [Combined and isolated patch results](harness-samples/scope-rescue.csv) · [Command mentions](harness-samples/scope-archive-mentions.csv)

The earlier sample contains 360 eligible submissions on the 61 multi-file issues. Of the 229 failures, 187 changed some but not all of the reference Python paths, 11 changed none and 31 changed all. Sixty-seven of the 131 successes also skipped at least one path. Matching a reference file list is an imperfect measure of solving a task.

The 187 partial failures collapse to 172 distinct issue and patch combinations on 42 issues. Adding the missing Python source sections from the reference repair applied cleanly in all 172 cases and **rescued 42 patches on 13 issues**. Two further checks used the 13 distinct sets of omitted changes, grouped by issue.

| Test on each rescued combination | Distinct patches |
|---|---:|
| Omitted reference changes pass alone | 29 |
| Only the combination of worker and omitted changes passes when testing those two parts separately | 13 |
| Reference repair still passes after dropping the omitted files | 0 |

For example, the missing logging change in Sphinx 7351 passed by itself. On Sphinx 8117, the omitted C++ and shared parser changes failed alone and passed when joined to the original worker changes. This distinction helps separate a missed location from an incomplete repair spanning implementations. The results describe these particular combinations. They do not imply that copying the reference design is necessary.

The 42 rescued patch hashes represent 51 worker attempts, including repeated identical patches. In 35 of those attempts, the worker already named every omitted file in a Bash command. In four more it named some of them. The other 12 named none. This is a literal path match, so it can include a search argument or miss a relative path after changing directories. Naming a file does not establish that the worker inspected it or understood its role.

All [198 distinct diagnostic replays](harness-samples/scope-rescue-fixed.csv) agreed when rerun with `PYTHONHASHSEED=1220`. These cover the 172 combinations, 13 omitted portions and 13 reference remainders.

## What changed in the two primary wins?

Both pairs edited exactly the same files in both arms. The [path ledger](harness-samples/scope-multi-paths.csv) shows 106 of 189 reference Python file occurrences edited at baseline and 101 with scope. Baseline edited every reference Python file on 16 issues and scope on 15. Both touched additional paths on 21 issues each. These counts include failed trials. A path outside the reference Python set can be a valid alternative.

* **Xarray 4750** asked to limit displayed data variables. Baseline rounded up the row count at both ends of a truncated display and included a tail even for a limit of one. The winning patch rounded the tail down and skipped it for one. In [five local variants](harness-samples/scope-xarray.csv), replacing the baseline tail block with the winning logic, which also removed the separate ellipsis line, fixed all three failing cases. Adding just the winning header did nothing. Conversely the winning patch passed without its header change, and rounding its tail up broke the limits of 11 and 35. This isolates an odd-limit boundary condition.
* **Pytest 9475** involved the default for `deselected` in `assert_outcomes`. Both patches made that count optional in the same two modules. The scope patch also did so for `warnings`. The only failing baseline test was `test_pytester_assert_outcomes_warnings`. This is consistent with recognizing another parameter governed by the same rule. This pair included a restarted scope attempt.

These are post hoc explanations of particular patches. A single stochastic pair cannot establish why the model chose a different implementation.

### Could issue wording identify multi-file work?

An exploratory screen searched issue text outside fenced code blocks for comparison words such as “both”, “other”, “same” or “equivalent”. In the [roster](harness-samples/scope-roster.csv), it flagged 36 of 61 historical multi-file issues and 105 of 188 others. In the 71 SymPy issues, it caught only 2 of 16 multi-file issues while flagging 30 of 55 others. Do not route work using this word list.

## Audit and reproduction

The main comparison uses a two-sided exact sign flip on the paired difference in pass counts for each issue. Each bootstrap resample draws issues with replacement, carrying both arms and all rounds together. Intervals use 10,000 draws and seed 20261220. In the primary cohort only two pairs differed. Neither was a loss, so the percentile bootstrap has no losses to draw and its zero lower endpoint cannot rule out harm. Under a fair sign flip, two differences have four equally likely sign patterns. Two favor the same arm on both issues, giving a two-sided p-value of 0.50. The repeat interval has the analogous limitation in the opposite direction. The selected repeat panel has only eleven independent issue clusters.

The [trial scheduler](../benchmarks/harness/scope_run.py), [repeat scheduler](../benchmarks/harness/scope_repeat.py), [path accounting](../benchmarks/harness/scope_mentions.py) and [paired analysis](../benchmarks/harness/scope_stats.py) are local. From the repository root, recompute the primary statistics with `/bin/bash -c 'python3 -B benchmarks/harness/scope_stats.py docs/harness-samples/scope-multi.csv'`. The same command accepts the fresh and repeat CSVs.

A clean primary manifest reconstruction took 0.18 s. Perturbing the calibration bytes changed the expected manifest, and contaminating the starting patch raised an error. Both probes plus the clean run took 0.40 s. Full primary export, measurement and repeated analysis took 3.05 s after grading. All 75 related tests passed, including 11 focused tests for this study. The offline tests include missing and duplicated trial cells, invalid metrics, scheduling, and the boundary between search and edit commands.

The [provenance file](harness-samples/scope-provenance.json) records hashes of exports, controls, code and the private local archive at `~/.local/share/harness-research/scope-20261220.zip`. After unpacking, run `/bin/bash -c 'python3 -B reproduce.py'` from the archive root to compare statistical results, patch hashes, grade records and saved independent verdicts. The archive supports patch inspection and statistical reproduction. Reconstructing the original model traffic and running a fresh historical grade require separate local traces and container images. The [slowdown exclusions](harness-samples/scope-contention.csv) preserve observed file times, which may change on extraction.

## Proposed follow-up

1. **Screen the task before assigning workers.** Give a reviewer the issue and target tests, excluding model outputs, reference edits and arm labels. Record which assertion reproduces the reported symptom, any additional conditions, and whether the edit restrictions block the requested work. Freeze the sample and exclusions before running workers.
2. **Measure detection on identical patches.** Give two fresh reviewers the same unlabelled patch and issue under matched budgets. One performs ordinary review. The other must propose a concrete counterexample and executable check, or explicitly report that it found none. Neither receives the hidden tests. Include known passes to measure false alarms.
3. **Validate the counterexample independently.** Check whether the candidate fails and the reference passes the proposed check. Reject checks that depend on the exact reference implementation or assume behavior unsupported by the issue. Keep reviewers blind to validation results.
4. **Separate revision from detection.** In another matched stage allow revisions, then report direct symptom fixes, passes on all calibrated tests, regressions, requests and metered spend per verified fix. Use the same issue clusters for every comparison and leave the present cases out of the confirmatory sample.
