# Do independent checks improve repair quality?

**Keep compact-both as the default.** The evidence instruction improved results on previously difficult, variable issues, then made no difference on the fresh sample. Independent review changed 14 of 73 patches and gained one fix for 1,378 extra model requests. The workload-based selective rule missed that fix. Neither review policy earns its extra cost here.

| Cohort | Issues | Baseline | Evidence | Always review | Selective review |
|---|---:|---:|---:|---:|---:|
| Previously mixed, difficult | 37 | 10 | 17 | 11 | 10 |
| Fresh, two repositories | 36 | 15 | 15 | 15 | 15 |

Counts are verified passes. The cohorts differ in selection and repository mix. The pilot cannot estimate the benefit on ordinary unseen work. For a follow-up, use unseen issues with an explicit signal of scope ambiguity, such as a behavior implemented by multiple parsers. Decide eligibility from the initial issue and repository before observing a repair. This hypothesis comes from a single recovery.

## Design recorded before pilot scoring, 20 December 2026

The [earlier experiment](harness-neighbor.md) found that an extra request to check a neighboring case increased model traffic without a detectable accuracy gain. Here the question is how the worker determines what the answer ought to be.

### Offline diagnosis

Of 1,494 earlier attempts, 739 passed, 16 timed out and five were rejected for test edits. Among 734 remaining failures, 702 missed at least one target regression while preserving all required existing behavior, 23 missed both kinds of check, three missed only preservation tests and six failed the process exit requirement despite passing the listed tests. Those 702 are candidates for better reasoning about the task. This classification does not establish that an unsupported assumption caused each failure.

Of 249 issue IDs, 101 always failed, 102 always passed and 46 had mixed results. Choose all 37 with one to four successes among six attempts, no timeout and no rejected test edit. Calibrate again and retain only verified issues. This enriches the pilot for difficult yet demonstrably recoverable failures. Never reuse past model outputs as a pilot arm.

### Arms and decision

Use FreeHand compact-both, Bash only, Fireworks DeepSeek V4.1 Flash 1214 Standard high, fixed wrapper, same tools and historical scorer, with 900 seconds per worker. Run one fresh pair per issue with alternating submission order after shuffling with seed 20261220. Then run one independent reviewer per baseline patch, with a new session and checkout and no grader results or original worker explanation.

- **Both** uses the unchanged compact-both prompt.
- **Evidence** adds an instruction to establish expected behavior from existing project evidence and identify ambiguity before writing a check.
- **Review** starts from the exact baseline patch applied as uncommitted changes. The independent reviewer can correct it directly. Charge both workers to this strategy. It has up to twice the budget. The shared first pass is charged once when accounting for actual inference.

Primary outcome is repair success. Report paired gains and losses against the baseline, 95% whole-issue bootstrap intervals and exact two-sided McNemar tests. Secondary outcomes include price per success including failures, requests, calls to Bash and reference agreement of extractable checks. Unpriced calls make cost a lower bound. Keep timeouts and test edits as failures. Preserve and replace interrupted provider attempts only. Independently regrade distinct eligible patches.

As an exploratory policy, use the review result only if the baseline made at least 30 requests or had no test-runner or inline Python match on a turn after its first apparent write. This observable workload proxy flagged 209 of 747 earlier baseline trials, with 140 failures among flagged trials versus 237 among 538 others. The rule was chosen using earlier results. It does not directly measure ambiguity.

Reserve 36 fresh eligible issue IDs for a separate replication, taking all available Sphinx issues first then filling from SymPy in the original seeded order. Only those two repositories have remaining candidates after excluding the previous screen, matching titles, base commits, reference patches and test patches. Evaluate all three strategies again, even if the pilot has no clear winner. A default change would require a reproducible accuracy improvement at an acceptable cost. Treat these small samples as exploratory.

### Guard review

1. Invalid controls, absent plan entries, nonfinite metrics or duplicate trials invalidate a comparison.
2. Missing attempts cannot improve a measured rate. Keep scored failures and report incomplete pricing.
3. Exercise real base and reference repairs before scoring and smoke the model route and tools.
4. Bind the eligible roster, runner, baseline patches, tools and prompts to the manifests. Use the same frozen grader as the earlier experiment.
5. Keep partial runs separate and verify completed results before resuming.
6. State the difference between observed and replayed policies, shared costs and partial metering.
7. Test malformed tables and altered inputs. Measure verification time.
8. Keep the original grader and test lists intact.

## Pilot results

[First passes](harness-samples/evidence-pilot-pairs.csv) · [Reviewer calls](harness-samples/evidence-pilot-review.csv) · [Strategy costs](harness-samples/evidence-pilot.csv) · [Paired analysis](harness-samples/evidence-pilot.json) · [Selective review](harness-samples/evidence-pilot-policy.json)

All 37 issues qualified across ten repositories. The evidence instruction gained nine passes and lost two. Its improvement was 18.9 percentage points (paired bootstrap interval +2.7 to +35.1). Only 11 outcomes differed, and the two-sided exact test gives p = 0.065. With a small discrete sample the percentile bootstrap and exact test differ at the 5% threshold. Use the exact test for that question and treat the pilot as a screen.

| Strategy | Passes | Model requests | Estimated USD | USD per pass |
|---|---:|---:|---:|---:|
| Compact-both | 10/37 | 995 | 0.897 | 0.0897 |
| Evidence | 17/37 | 1,027 | 1.015 | 0.0597 |
| Always review | 11/37 | 1,704 | 1.515 | 0.1377 |
| Selectively review, replayed | 10/37 | 1,414 | 1.278 | 0.1278 |

Independent review changed eight patches, fixed one baseline failure and broke no passing submissions. It left the other 29 patches byte-identical. On Sphinx 8117, the baseline repaired only the C parser and missed the C++ attribute regression. Both the evidence worker and the independent reviewer extended the repair to the C++ parser. The selective rule flagged 15 tasks and missed this one.

All 111 submissions matched on [independent replay](harness-samples/evidence-pilot-replay.csv) of 81 distinct issue and patch combinations. [Ten interrupted provider attempts](harness-samples/evidence-pilot-overhead.csv) affected six issues. [Removing those issues](harness-samples/evidence-pilot-sensitivity.json) gave 8, 15 and 9 successes out of 31 for baseline, evidence and review respectively. All scored requests were priced. Actual scored spend was approximately $2.53 because the observed baseline was shared. Smoke tests and interrupted calls added at least $0.123 in estimated usage.

## Fresh replication

[Screening and assignment](harness-samples/evidence-roster.csv) · [First passes](harness-samples/evidence-fresh-pairs.csv) · [Reviewer calls](harness-samples/evidence-fresh-review.csv) · [Strategy costs](harness-samples/evidence-fresh.csv) · [Paired analysis](harness-samples/evidence-fresh.json) · [Selective review](harness-samples/evidence-fresh-policy.json)

Of 167 unseen candidates, 107 passed the historical controls. Eight Sphinx and 28 SymPy issues entered the replication. All three live arms solved the same three Sphinx and 12 SymPy issues. The first request hashes differed for every baseline and evidence pair. The evidence prompt added 46 first-request tokens per issue. Patches differed in 31 of 36 pairs. Review changed six baseline patches.

| Strategy | Passes | Model requests | Estimated USD | USD per pass |
|---|---:|---:|---:|---:|
| Compact-both | 15/36 | 1,020 | 0.9465 | 0.0631 |
| Evidence | 15/36 | 1,079 | ≥1.0101 | ≥0.0673 |
| Always review | 15/36 | 1,689 | 1.5169 | 0.1011 |
| Selectively review, replayed | 15/36 | 1,354 | 1.3159 | 0.0877 |

The evidence arm timed out on SymPy 13744. Its last call had no price. The USD fields for that attempt and evidence totals in the exported tables and JSON are lower bounds. Removing that whole issue left identical success counts with 6.5% higher evidence spend per pass. The selective rule flagged 12 issues. Actual scored spend was at least $2.527 before [smoke calls](harness-samples/evidence-fresh-overhead.csv).

There were no discordant outcomes. The exact paired tests give p = 1. Resampling observed pairs inevitably yields a zero-width interval here. That interval cannot establish equivalence. For perspective, a sample of 36 independent, identically distributed issues with zero discordances allows a discordance probability as high as 8.0% at a one-sided 95% bound. The selected repository mix limits that interpretation.

The [independent replay](harness-samples/evidence-fresh-replay.csv) reproduced all 107 submitted verdicts across 72 distinct issue and patch combinations. The timeout remained a scored failure. The pilot had 14 Sphinx and five SymPy issues, with four net evidence gains in Sphinx and zero in SymPy. Differences in repository mix alone cannot establish why the gain disappeared.

## Did the workers' checks predict success?

[Pilot checks](harness-samples/evidence-pilot-checks.csv) · [Fresh checks](harness-samples/evidence-fresh-checks.csv)

I replayed the last eligible inline Python script per attempt in a clean environment against the original code, submission and reference implementation. The script had to parse, include an import and an assert, and pass a text screen excluding operations such as explicit file writes, subprocess calls and absolute scratch paths. Scripts ran offline without held-out tests and with Python hash seed 1220. Some scripts were exploratory or depended on previous setup. A nonzero exit includes runtime errors. Missing scripts and test runners are outside this diagnostic.

| Arm | Scripts | Passed on submission | Of those, also passed on reference |
|---|---:|---:|---:|
| Baseline | 35 | 34 | 14 |
| Evidence | 21 | 20 | 11 |
| Review | 27 | 26 | 11 |

Of 80 checks that passed on their own patch, 44 failed on the reference. Nineteen of those 44 came from submissions accepted by the grader. In the opposite direction, 19 of 36 scripts passing on both versions accompanied a failed grade. Seven passed on both the unmodified code and the worker patch. This illustrates both overly specific checks and incomplete coverage. The extraction rates differ by arm, and each arm generated its own checks. These figures do not isolate a causal effect on verification quality.

## Reproduction and audit

[Runner](../benchmarks/harness/evidence_run.py) · [Exporter](../benchmarks/harness/evidence_report.py) · [Statistics](../benchmarks/harness/evidence_stats.py) · [Fingerprints](harness-samples/evidence-provenance.json)

The local bundle `~/.local/share/harness-research/evidence-20261220.zip` contains the frozen sources, selection and audit scripts, control tables, input data, model patches, grades and selected scripts. All 1,473 members matched their source files. Regrading requires the matching runtime images. The telemetry and model connection are separate. The statistical comparison needs only the local CSVs. From the repository root run

```bash
/bin/bash -e -o pipefail <<'BASH'
for cohort in pilot fresh; do
  file="docs/harness-samples/evidence-$cohort"
  python3 -B benchmarks/harness/evidence_stats.py "$file.csv" | cmp - "$file.json"
done
BASH
```

All scored trial and strategy tables reproduced byte for byte. The focused tests rejected malformed prices, missing and duplicate cells and verified that the patch is applied only in the review context. Eleven tests took 0.10 seconds excluding interpreter startup in one local run. The review system prompt explicitly treats a sound existing patch as satisfying the task's edit requirement. Before each review phase the runner verifies the baseline manifest, task text and saved patch hashes. Neither the installed prompt nor the provider configuration changed.
