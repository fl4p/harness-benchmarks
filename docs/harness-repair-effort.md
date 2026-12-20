# When should a FreeHand repair move from low to high effort?

18 December 2026 · [74 attempts](harness-samples/repair-effort.csv) · [Manifest](harness-samples/repair-effort.json) · [Reproduction](#reproduction)

**Low had the lowest observed cost per verified repair. The public check missed seven of low’s eight failures.** I would use low for routine work with an independent acceptance gate and keep high available for a concrete failure. I would keep the existing production default while testing better checks. This experiment provides little evidence for automatic escalation from a single reproduction.

| Policy | Verified | Estimated spend | USD per verified repair | Median time | Summed minutes | Tools |
|---|---:|---:|---:|---:|---:|---:|
| Low | 28/36 | $0.5398 | **$0.0193** | 73.9 s | 51.4 | 837 |
| Low with one high revision on failure | 29/36 | $0.6167 | $0.0213 | 75.9 s | 57.7 | 908 |
| High | 29/36 | $0.6231 | $0.0215 | 77.1 s | 53.0 | 913 |

![One column per issue. Low and high differed on three outcomes. Two low attempts received revisions and one additional issue passed.](harness-samples/repair-effort.png)

Low spent 13.4% less than high and cost 10.3% less per verified repair. The two high revisions consumed 92% of the difference in spend. Adaptive saved only $0.0064 against high and needed 8.9% more summed time, even though its median was slightly lower. The cost of writing and calibrating examples would further reduce that saving.

The [independent verification follow-up](harness-repair-verification.md) compares this public check with generated tests and minimal Pi reviews on the same 72 baseline patches.

The [three-round effort comparison](harness-repair-effort-transfer.md) extended the sample to 102 additional issues in 11 repositories. Low cost 32% less per verified repair. After correcting for generated files in the original checkout, low verified 264 of 306 attempts versus 273 at high.

## What the public check caught

| Low result | Hidden pass | Hidden fail | Decision |
|---|---:|---:|---|
| Public check passed | 27 | 7 | Accept the low patch |
| Public check failed | 1 | 1 | Revise at high effort |

The public check accepted **34/36** low patches. Seven of those 34 failed hidden grading. A passing example alone left a 20.6% observed failure rate among accepted patches. The high baselines passed 33 examples, with five hidden failures among those passes. Both revisions passed both checks.

- **Sphinx 9229** was the one recovery. Neither initial effort passed the class-alias test. Showing the failed example and keeping the low patch led to a verified fix for another $0.0568 and 178 seconds.
- **Sphinx 8548** failed our inherited attribute lookup example but both original efforts passed the hidden tests. Its revision cost $0.0202 and 97 seconds and satisfied both criteria. It improved the public symptom without adding a hidden pass. This disagreement illustrates why either check alone can give an incomplete picture.
- **The seven misses** were Django 11400, pytest 5840 and 10051, Sphinx 7748, and SymPy 17318, 20438 and 21930. For example, the Django example exercised admin ordering while the hidden checks also exercised field choices directly. The SymPy set example checked inclusion while the hidden suite also checked equality. The next experiment should test an additional caller or compatibility case written independently of these outcomes.

The two revision candidates were both Sphinx tasks. With Sphinx omitted, adaptive made exactly the same submissions as low and still paid for the checks. The experiment cannot separate the effects of another attempt, higher effort, and the added example. Both examples required calibration against the historical fix, so the one observed recovery may overstate what an automatically generated example could achieve in production.

## How strong is the result?

| Comparison | Wins / losses / ties | Difference in pass rate, 95% interval | Cost per pass ratio, 95% interval |
|---|---:|---:|---:|
| High versus low | 2 / 1 / 33 | +2.8 pp [−5.6, +11.1] | 1.115 [0.888, 1.406] |
| Adaptive versus low | 1 / 0 / 35 | +2.8 pp [0.0, +8.3] | 1.103 [1.000, 1.209] |
| Adaptive versus high | 2 / 2 / 32 | 0.0 pp [−11.1, +11.1] | 0.990 [0.744, 1.265] |

Each exact paired test returned **p = 1.0**. High alone solved pytest 10051 and SymPy 17318 among the two baseline arms. Low alone solved Django 13837. The small number of differences leaves substantial uncertainty. Equal totals for adaptive and high conceal four different outcomes. A bootstrap interval with just one observed gain and no losses cannot capture unseen regressions.

| Subset | Low | Adaptive | High |
|---|---:|---:|---:|
| Django | 14/15 | 14/15 | 13/15 |
| pytest | 1/3 | 1/3 | 2/3 |
| Sphinx | 7/9 | 8/9 | 7/9 |
| SymPy | 6/9 | 6/9 | 7/9 |
| Multi-file reference fixes | 10/14 | 10/14 | 11/14 |
| Human estimate of 1–4 hours | 9/11 | 10/11 | 8/11 |

The last two subsets overlap the repository rows. Low had the lowest or tied lowest cost per verified repair after omitting each repository in turn. On the 18 issues scheduled low first, low and high each solved 13. On the other 18, low solved 15 and high solved 16.

## Resource use

| Policy | Requests | Uncached input | Cached input | Cache share | Output | Reasoning within output |
|---|---:|---:|---:|---:|---:|---:|
| Low | 726 | 1,502,491 | 16,483,962 | 91.6% | 441,543 | 309,032 |
| Adaptive | 775 | 1,821,648 | 18,218,316 | 90.9% | 481,308 | 337,941 |
| High | 706 | 1,919,960 | 16,776,640 | 89.7% | 474,665 | 335,059 |

Lower uncached input accounts for about 75% of the baseline cost gap at the recorded rates. Low issued more model requests despite fewer tools. The public check added a median 2.08 seconds and a total 99 seconds across the 36 low patches. Across the 74 distinct model launches, all 1,481 requests were metered, with 1,821 tool calls, no timeouts and estimated spend of $1.2398.

## What the three policies buy

The [historical suite](harness-historical-repairs.md) contains 36 issues from Django, pytest, Sphinx and SymPy. Fourteen reference fixes change multiple Python files. Eleven have a one-to-four-hour human difficulty estimate. This is a selected Python sample with public issues and local ARM64 dependency environments.

I used FreeHand `compact-both` with Fireworks DeepSeek 1214 Standard (`accounts/fireworks/models/deepseek-v4p1-flash-1214`). Both baseline arms got identical issue text, Bash access to separate offline source checkouts and no memory excerpts. The relay checks the requested effort on every call. I scheduled one attempt per effort per issue with four concurrent slots, shuffling tasks with seed 20261218. Each block of four first attempts had two low and two high. The second pass reversed the effort on each task. I allowed 900 seconds per launch, following the [earlier in-container study](harness-swebench-bench.md).

- **Low** and **high** each ship their single attempt.
- **Adaptive** starts with the same low attempt. It runs one small public reproduction on the submitted source in a fresh container. When the example fails, a new high-effort worker gets the original issue, the example, visible diagnostics and the low patch already applied. An empty, invalid, timed-out or test-editing submission starts the revision from clean source. The revision is final even if it breaks something that previously worked.
- The adaptive arm has extra information and sometimes a second attempt. Its difference from low measures that whole workflow. Comparing the two single attempts isolates the effort change more closely. The adaptive and low policies share launches, so adding the three policy budgets double-counts work.

### Public checks and hidden scoring

The [public reproductions](../benchmarks/harness/repair_probes/) are issue-specific examples written for this study. They are separate from the upstream test patches. Each example had to fail on the original code and pass with the reference fix. I adjusted examples that did not distinguish those versions before using them on worker patches. These are calibrated examples, so deployment would require an equivalent runnable symptom and the cost of obtaining it. The baseline workers saw only the issue, with its original examples. Only a revision got the extra executable example.

Several probes have narrower coverage than the report that motivated them. pytest 5840 simulates path case folding on Linux. SymPy 17318 varies a constant so this checkout reaches the failing simplifier. Sphinx 7748 uses a continuation between overloads, 8548 checks inherited documentation at lookup time, and 9229 includes a documented class alias. I consulted the behavior of the historical fixes to calibrate these checks. A public pass can still miss a different input or an unrelated regression.

The launcher wrote the patches and metrics without invoking the hidden grader. The router repeated each usable low check in a second clean container for the audit. It required agreement on the decision and stored a fingerprint of all decisions before revision. Only after routing and revision did the grader apply the held-out upstream tests in separate containers. A verified repair needs a completed source-only submission, successful patch application, exit zero and explicit passes on every regression and preservation check. See the [score definition](harness-historical-repairs.md#scoring-and-safeguards).

### Reading the numbers

Dollar figures use the [local estimator](../skills/delegate/scripts/telemetry.py) at $0.15 per million uncached input tokens, $0.003 cached and $0.60 output. They are estimates. Reasoning is included in output. The cache share is cached input divided by all input, aggregated over calls. Dollars per verified repair include spend on failures. The figures exclude creating the examples, calibration, auditing and grading.

Latency is elapsed worker-client time including tool use. Adaptive adds the measured time of the first public check, including its container setup, and any revision client time. The audit repeat and hidden grader are outside the policy. The CSV also records per-attempt wall time including worker-container creation and teardown. Timing is sensitive to concurrent load on the shared machine and provider. The same issue appearing twice can also benefit from provider caching.

The unit of analysis is a task. I used an exact two-sided paired sign test on discordant outcomes and 10,000 paired task bootstrap draws for percentile intervals. Intervals describe sensitivity to this task mix. There is only one pair per issue, tasks within a project may be related, and the intervals cannot measure repeat-to-repeat variance on the same issue.

## Reproduction

Use the [local prerequisites](harness-historical-repairs.md#reproduce-the-controls). To recompute policy estimates from the checked-in attempts without model calls, run this from the repository root.

```bash
/bin/bash -c 'python3 -B benchmarks/harness/repair_effort_report.py'
```

A fresh experiment requires configured Fireworks access and incurs charges. This sequence creates a private directory and writes new results there. The second launch command runs only the revisions selected by the public checks.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
run=$(mktemp -d)
echo "$run"
cd benchmarks/harness
python3 -B repair_public.py "$run" --calibrate --jobs 2
python3 -B repair_effort.py "$run" --jobs 4 --live
python3 -B repair_public.py "$run" --jobs 2
python3 -B repair_effort.py "$run" --jobs 4 --revisions --live
python3 -B repair_effort_report.py --grade "$run" --jobs 3 --csv "$run/attempts.csv"
BASH
```

I overlapped calibration with the first launches. The scripts above run those two independent steps sequentially for convenience. Source patches, answers, diagnostic tails and raw worker records stay in the private run directory.

To redraw the outcome grid from the checked-in table, use `/bin/bash -c 'python3 -B benchmarks/harness/repair_effort_plot.py'` with Matplotlib installed.

## Verification notes

1. **Missing evidence.** Every public example must distinguish base and fixed code, with assertions enabled. A checkout failure or a missing completion marker cannot become a pass. Cost estimates require complete metering.
2. **Failure severity.** An invalid source patch gets a fresh high attempt. An applied patch with a failing example gets a revision. A failing revision replaces the low result even if the low attempt would have passed hidden grading. No policy chooses the better hidden score after the fact.
3. **Preconditions.** The private evidence audit checks the model, effort, prompt, source patch, stage identity and usage totals. All 72 baseline prompts matched within pairs, including the original line endings, and the same system prompt hash was observed across all 74 launches.
4. **Provenance.** The [manifest](harness-samples/repair-effort.json) records the randomized order, code hashes, public check hashes and timings, decision fingerprint and CSV fingerprint. The [historical catalog](../benchmarks/harness/historical_repairs.json) pins the data, source commits and container images.
5. **Persistence.** A second route computation requires a fresh decision record. The grader checks the stored decisions against the pre-revision audit and checks submissions again after grading. The launch script leaves a failed or incomplete attempt in place for inspection.
6. **Independent checks.** Supplementary public checks on high and revised submissions measure reproduction success. They do not affect routing, final acceptance or the policies' latency. The hidden tests were applied only after both revisions finished.
7. **Known failures and runtime.** On a disposable copy, the audit rejected a flipped route, a changed source patch, an appended revision instruction and conversion of CRLF to LF. Ten full evidence audits had a median runtime of 28 ms. Invalid patches were rejected in Django and Sphinx containers. The 72 public controls took a median 3.67 seconds per invocation under load.
8. **Fix validation.** The older Django environment treated `PYTHONOPTIMIZE=0` as enabling optimization and skipped assertions. The runner now unsets the variable and verifies `__debug__` before executing the reproduction. I reran all 36 pairs of public controls and obtained the expected failure and pass for every one. All 260 harness tests passed.
