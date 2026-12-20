# Do independent checks agree with reviewers?

**Skip automatic review on this evidence.** The same 11 of 20 repairs passed the full historical suite in every group, including the starting patches. No revision rescued any of the nine failures. When review is requested, ordinary review remains the cheaper choice. These results do not establish that routine revision helps either.

| Outcome | Starting patch | Revision alone | Ordinary feedback | Counterexample feedback |
|---|---:|---:|---:|---:|
| Independent check | 17/17 | 17/17 | 16/17 | 16/17 |
| Direct historical targets | 13/20 | 13/20 | 13/20 | 12/20 |
| Full historical suite | 11/20 | 11/20 | 11/20 | 11/20 |
| Both independent and full | 11/17 | 11/17 | 11/17 | 11/17 |
| Changed patch | — | 4/20 | 6/20 | 9/20 |
| Revision cost | — | $0.2037 | $0.1717 | $0.1900 |
| Review plus revision cost | — | $0.2037 | $0.4904 | $0.6528 |
| Requests including review | — | 280 | 621 | 766 |

[Per-patch results](harness-samples/acceptance-trials.csv) · [Paired comparisons](harness-samples/acceptance-stats.json) · [Independent scores](harness-samples/acceptance-scores.csv) · [Reviewer script replays](harness-samples/acceptance-cross.csv)

**There was no headroom on the primary endpoint.** Both feedback arms had zero gains and one loss against revision alone. The loss on Sphinx 7760 reflects option naming and default behavior, as the diagnostic below shows. All primary, full, direct and joint comparisons with revision alone have two-sided exact paired p = 1.00. With at most one discordant pair per comparison, the study cannot establish equivalence.

## Did revisions satisfy the reviewer?

I replayed each of the 12 saved reviewer scripts on all three new revisions. Here a success means only a zero exit status. Some scripts print mismatches without failing.

| Script source | Revision alone | Ordinary feedback | Counterexample feedback |
|---|---:|---:|---:|
| Four ordinary scripts | 4/4 | 3/4 | 3/4 |
| Eight counterexample scripts | 1/8 | 3/8 | 8/8 |

The counterexample arm gained seven script successes and lost none against revision alone (exploratory exact paired p = 0.0156). These scripts were selected by reviewers who flagged a defect, and only the counterexample arm received those exact examples. Seven of eight also failed on the reference repair. The result shows that feedback strongly influenced which examples the revisions satisfied. It gives little evidence about correctness beyond those examples.

Of the eight counterexample cases, seven had calibrated independent checks. All seven passed independently before revision. Six passed after counterexample feedback, with the configuration mismatch accounting for the seventh. On the excluded Sphinx 9128 issue, the counterexample revision exited successfully on its reviewer script and lost both historical alias targets. All three groups continued to fail an existing duplicate-handling test on that issue.

For comparison, the [earlier revisions](harness-countercheck.md) scored 17/17 each on the new checks and 11/20 each on the full suite. Their ordinary and counterexample arms passed 13 and 12 direct targets respectively. They share the starting patches and review text with this experiment. I kept the earlier revisions separate.

The 60 new revisions used 782 metered model requests costing an estimated $0.5654. The table charges the original reviews once per workflow for comparison. They cost $0.3187 and $0.4628 respectively and were reused here. Including those reviews, the two workflows cost 2.41 and 3.20 times as much as revision alone. Costs exclude initial repair, independent test authoring, local grading and audit.

**Next experiment.** Select fresh repairs with a reproducible behavioral failure before assignment. Require a working reference, check that the user-facing interface matches the issue, and test a nearby behavior that should stay unchanged. Keep a separate group of passing patches to measure regressions. Compare revision alone with feedback on the same inputs and keep the acceptance cases hidden. This would give both rescue and regression rates meaningful denominators.

## Design recorded before scoring, 20 December 2026

Use all 20 previously selected [countercheck inputs](harness-samples/countercheck-inputs.csv). These are known historical issues. Prior grades informed the motivation. No issue is selected or discarded on the basis of a revision outcome.

Four separate test authors receive only original issue text and general test instructions. They have no reviewer feedback, model patches, historical test diffs or grades in their briefs. Use one standalone behavioral check per issue. Calibrate on clean base and reference checkouts only. Allow repairs to broken fixtures, incompatible invocations or unsupported assumptions before freezing. Require a reproducible failure tied to the symptom on the base and a pass on the reference. Exclude ambiguous checks from the independent endpoint and retain all 20 issues for the original calibrated endpoint. A check that targets only part of an issue cannot establish complete correctness.

Run three fresh revisions per issue. Use the same FreeHand compact-both configuration with DeepSeek 1214 Standard high, 600 seconds, clean historical tree, identical initial patch and issue. One worker gets no feedback, the other two receive the frozen ordinary or counterexample reviews from the prior experiment. Keep the new checks outside the workers' environment. Randomize issue order and balance arm order across issues with seed 20261222. Retain all outputs. Reusing the reviews isolates the effects of giving these particular reviews to new revisers. It does not sample review variability.

Primary outcome is independent check success. Compare each feedback arm with revision alone by paired gains, losses and an exact two-sided sign test. Also report combined independent and full historical success, original grades, changes from the starting patch, cost including prior review if used, and agreement with the reviewer's own checks. Separate the earlier revisions from the new comparison. Treat the results as exploratory given the sample size.

### Guard review

1. Missing inputs and infrastructure errors cannot earn a pass. A successful check must reach its final marker.
2. Fail incomplete or duplicate comparisons. Test missing outputs and damaged hashes.
3. Exercise the clean checkout, deliberately broken base, reference and model route.
4. Save the check, runner, patch and evidence hashes with the results.
5. Preserve interrupted runs. Reuse an outcome only for identical issue, environment, test and patch inputs.
6. Disclose all excluded checks and unresolved evidence. Keep model timeouts and test edits as failures.
7. Time verification and report the known-bad calibration.
8. Keep checks fixed after calibration and require actual behavior to change. No edits to benchmark targets.

## What the independent checks cover

The [calibration table](harness-samples/acceptance-controls.csv) identifies the [exact scripts](../benchmarks/harness/acceptance_cases). Each script ran on the unmodified checkout and on the reference repair, twice each. All 20 failed on the unmodified checkout. Seventeen passed on the reference. The three excluded Sphinx cases reproduced two index entries for 7395, a duplicate StringIO warning for 9128 and inconsistent warning colors for 9982 even after applying the reference. The historical tests remain in the comparison for all three.

Before freezing, I filtered Sphinx extension setup noise for 7380 and 7395. For 7760 I used the reference configuration name and quiet mode, and required the missing function's name in the warning stream. For Astropy 13734 I used a file-like buffer and retained the named-column round trip. The reference did not support the proposed units-only invocation. These choices favor compatible interfaces. The graders had access to reference behavior during calibration. The revision workers received none of the new checks or their results.

**Every eligible starting patch already passed its independent check.** Six still failed the historical suite. The table shows how the tests differ in scope. A historical failure can reflect an extra requirement, a compatibility issue or a genuine missed case.

| Issue | What passed independently | What the failing historical targets cover |
|---|---|---|
| Sphinx 7380 | Rendering three C++ template examples | Broader expression and class definition cases |
| Sphinx 7760 | A quiet build warns about the missing function | Normal and quiet coverage output |
| SymPy 20169 | Magnitudes for thick and plano lenses | Signed numeric results and symbolic formulas |
| SymPy 14627 | A positive integer symbol in binomial(n, n) | Other assumptions and binomial(n, n−1) |
| Astropy 12962 | Conversion to ImageHDU and a manually assembled file | The CCDData writer with the new option |
| Astropy 13734 | Named columns and units round-trip | Several header formats and existing no-header behavior |

Other blind spots include missing year labels in the Xarray assertions, no positive control for a genuine Pylint import cycle and permissive warning matching in pytest 10552. Astropy 12962 checks one proposed API and 14371 asks for both explicit tolerance and dtype-sensitive defaults. The frozen checks can miss defects and can reject alternative interfaces. I retained them unchanged after seeing these limitations.

## Additional archive analysis

After seeing the starting scores I added a descriptive check of the same scripts against both arms and all three repetitions of the earlier neighbor experiment for the 17 calibrated issues. This includes the 17 starting patches. The [archive results](harness-samples/acceptance-archive.csv) reuse the historical grades and verify the corresponding patch hashes. Repeated repairs of one issue are correlated. This analysis is separate from the randomized order comparison and cannot establish a feedback effect.

Of 102 archived submissions (86 distinct issue and patch combinations), 65 passed both, 31 passed only the independent check, and six failed both. The independent checks therefore detected just 6/37 historical failures. All six came from two issues. Three Astropy 13734 repairs rejected the `header_rows` argument, and three Sphinx 7760 repairs did not emit the expected warning with the reference setting. Two of those Sphinx repairs explicitly registered the option name suggested in the issue. Even a failed independent check may reflect API choice.

All six issues in the table above failed historical grading in every one of their six archived attempts. They account for 36 of the 37 failures. Counting attempts as independent evidence would greatly overstate the diversity of the failures.

## Sphinx 7760 diagnostic

After scoring this issue, I reran the same fixture with the default and both option names set explicitly on and off. The [25 diagnostic runs](harness-samples/acceptance-sphinx.csv) leave the frozen scores unchanged. Each cell below says whether the missing function appeared in warnings.

| Patch | Default | Reference name on / off | Issue name on / off |
|---|---|---|---|
| Reference | No | Yes / No | No / No |
| Initial and revision alone | Yes | Yes / Yes | Yes / No |
| Ordinary and probe feedback | No | No / No | Yes / No |

The reference uses `coverage_show_missing_items`. The issue suggested `coverage_print_missing_as_warning`. The starting patch used that spelling and enabled it by default. It passed even when I explicitly disabled the reference setting. Both feedback arms changed the default to off, retained working opt-in support under the issue spelling, and failed the frozen check. This explains the measured loss. Whether the default should change is a separate product decision.

## Verification and reproduction

All 60 revisions used the same reported model, `accounts/fireworks/models/deepseek-v4p1-flash-1214`. I verified starting patch hashes, the frozen reviews and prompt identity for the feedback arms. No timeouts, test edits or missing usage records occurred. Historical regrading matched all 60 outcomes across 34 distinct issue and patch combinations. Repeating the independent checks matched all 102 scored versions across 43 distinct combinations, including starts and prior revisions. These repeats test reproducibility of grading only.

The [runner](../benchmarks/harness/acceptance_run.py) uses the frozen prior workspace. The [analysis](../benchmarks/harness/acceptance_stats.py) runs offline on the exported files. From the repository root, recompute the statistics with `/bin/bash -c 'python3 -B benchmarks/harness/acceptance_stats.py docs/harness-samples'`. The [provenance file](harness-samples/acceptance-provenance.json) records the source, export and archive hashes.

The private archive at `~/.local/share/harness-research/acceptance-20261220.zip` contains the graders, checks, patches, grades and replay evidence. In a fresh extraction, `/bin/bash -c 'python3 -B audit.py'` regenerated the tables and verified the retained evidence in 0.16 seconds. The original prompt and traffic audit took 1.13 seconds with the separately retained local traces. Running historical tests again requires the local container images.

All 96 related tests passed. The 21 focused tests took 0.35 seconds including startup and covered missing trials, duplicate arms, changed hashes, eligibility mismatches and invalid metrics. Ruff passed for the new source files.
