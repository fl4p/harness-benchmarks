# Do adversarial review and executable examples improve Astra’s recall?

**Keep general static review as the default.** On six historical dsdig patch families, executable review took about twice as long and cost 48% more. It caught the same defects on exactly the same repetitions as general review. Adversarial static review caught one additional defect once. Neither strategy caught any of the three defects missed by every model in the [model comparison](harness-patch-models.md).

I would reserve executable review for checking numerical claims where a reproducible example is valuable. A reviewer produced a new example of a published curve exceeding its error tolerance, and an independent calculation confirmed it. The benchmark gives no credit for that finding because it concerns a different defect.

## Results

All three strategies used GPT-6.3 Astra at medium effort through FreeHand 0.1.3. Each row covers 24 assignments, including the paired corrections. The ten hidden defects appear twice each on the earlier versions.

| Review | Hits per round, out of 10 | Hits / 20 assigned | Distinct / 10 | Earlier patches with a hit / 12 | Median seconds | Estimated total |
|---|---:|---:|---:|---:|---:|---:|
| General static, archived | 5, 6 | 11 | 6 | 9 | 47.4 | $7.65 |
| Adversarial static | 6, 3 | 9 | 6 | 7 | 67.5 | ≥$8.88 |
| Adversarial with Python probes | 5, 6 | 11 | 6 | 9 | 98.7 | $11.34 |

| Defect | General | Adversarial static | With probes |
|---|---:|---:|---:|
| Grid spacing compressed | 2 | 1 | 2 |
| Conflicting value on occupied OCR row | 0 | 1 | 0 |
| Decimal repair after range check | 2 | 2 | 2 |
| Single-segment branch missed | 2 | 1 | 2 |
| Caption bound to a disjoint column | 0 | 0 | 0 |
| Sparse labels block valid fills | 2 | 2 | 2 |
| Partial overlap despite missing caption center | 0 | 0 | 0 |
| Missing initial charge | 2 | 2 | 2 |
| Fitted slope understates uncertainty | 1 | 0 | 1 |
| Local charge or energy error missed by knot checks | 0 | 0 | 0 |

**Adding a second pass.** General plus adversarial static reached 7/10 distinct defects and 12/20 repeated targets for at least $16.53 combined. The extra finding came from eight Bash calls in round one. Given ticks at 10, 5 and 0 V, another read at 5.2 V on the occupied 5 V row can enter the fit and shift a 5 V plateau to 5.05 V. DeepSeek had already caught that defect in the earlier study. It remains a single hit in two attempts for each approach. General plus executable reached 6/10 and 11/20 at $18.99 combined.

**The timeout matters.** One second-round adversarial static session on the earlier grid patch hit 240 seconds. It had no verdict. Among answered targets adversarial static scored 9/19. Even if that grid session had found the defect, the resulting 10/20 would still trail the observed baseline. The cost and median include the interrupted session, with cost limited to its completed requests. Costs use the [local rate card](harness-costs.md) and represent API equivalents. The general baseline came from the [previous harness runs](harness-patch-review.md), including replacement sessions after host sleep. Timing and cache conditions can vary between batches.

## What the reviews actually checked

| Review | Target alarms on 20 correction opportunities | Findings on corrections | Total findings | Bash calls per attempt |
|---|---:|---:|---:|---:|
| General | 0 | 54 | 107 | 4–11 |
| Adversarial static | 0 | 59 | 111 | 5–11 |
| With probes | 0 | 57 | 113 | 8–12 |

Both new prompts asked the reviewer to identify assumptions, construct minimal realistic counterexamples, trace consequences to consumers and challenge its own conclusions. The executable variant also requested synthetic Python inputs, an observed result and at least one successful call to a changed function. It still allowed independently justified static findings. Neither prompt identified a target, a test name or a preferred file.

All 24 executable sessions successfully called a function containing an added line. Across 104 Bash calls invoking the probe, 91 produced a success marker and a matching function call. The other 13 received no execution credit. This is evidence of execution at the session level. It does not show that each finding was demonstrated by a probe. No session exceeded the 12-call limit. A Bash call can group several commands. The five-finding limit was reached in 19 of 23 completed adversarial static reviews and 18 of 24 executable reviews, so the benchmark also measures which findings reviewers prioritized.

I graded the answers by random ID, family and text, locking the first round and then the full scorecard before joining assignments. The [existing rubric](../benchmarks/harness/patch-grading.md) requires the concrete mechanism and behavior of a reproduced defect. Reports sometimes reveal the strategy or version through their descriptions. This was a single-grader assessment of ten distinct defects in one project. Sampling noise, overlapping patches and subjective matches limit the conclusions.

An alarm requires alleging the same target failure on its correction. Other claims may describe genuine problems. For example, an off-center grid rejected by the new filter can trigger a different synthetic crop fallback. That differs from accepting a panel on partial overlap. I also excluded a log-axis minor-rule scoring issue where the span changed by about 1.5% and the old excessive compression mechanism was absent. Counting that as a spacing alarm would add one executable alarm. The zero target alarms do not establish overall precision.

## Independent check of a new finding

Executable review 15 reported that the code checks charge using unrounded capacitances, then publishes rounded knots. I tested the correction at `f850e20` using [a separate replay](../benchmarks/harness/patch_rounding_replay.py). It integrates the exported piecewise-linear capacitances analytically at every sample, independently of the project’s integral checker. This is a historical result. I did not check the current dsdig revision or modify its checkout.

The synthetic trace spans 0–100 V in 0.1 V steps. Charge in pC is 1000.4 times voltage plus a step at 22.5 V, rounded to the nearest 0.1 pC. The table anchor is the last sample. The allowed charge error is 5% of the local charge plus 1% of full-scale charge. A ratio above one exceeds that allowance.

| Step, pC | Internal worst ratio | Exported worst ratio | Internal verdict |
|---:|---:|---:|---|
| 2,200 | 0.9744 | 0.9784 | Pass |
| 2,260 | 0.9993 | **1.0033** | Pass |
| 2,300 | 1.0159 | 1.0199 | Rejected |

At the middle step the served curve gives 22,500 pC against 24,769 pC at 22.5 V. The historical target tested whether a knot-only or full-scale comparison misses a substantial local charge or energy error. The new finding concerns rounding after a local check has run. It is separate from the target and from a false alarm about that target.

## Reproduction and validation

The [runner](../benchmarks/harness/patch_strategies.py) verified the same 12 fixture fingerprints and the same ten assertion failures and ten correction passes before launch. The two new strategies were shuffled together within each of two rounds, with six simultaneous sessions. The previous runner has since gained optional effort overrides. The [scorer](../benchmarks/harness/patch_strategies_score.py) checked the model and medium effort in the request frames, the initial prompt, sandbox profiles, source fingerprints and final records. The [manifest](harness-samples/patch-strategies-manifest.json) records the current runner and its dependencies. The [redacted scores](harness-samples/patch-strategies.csv) omit private session data.

From the repository root, the first two commands use the archived data and synthetic tests. The others require the local dsdig Git history and Python environment on macOS.

```bash
python3 -B benchmarks/harness/patch_strategies_score.py --report docs/harness-samples/patch-strategies.csv
python3 -B -m unittest discover -s benchmarks/harness -p 'test_patch_strategies.py'
python3 -B benchmarks/harness/patch_strategies.py
python3 -B benchmarks/harness/patch_rounding_replay.py
```

A fresh run uses quota. Use the existing [client setup](../benchmarks/harness/README.md#model-and-harness-setup) and set `root` to the printed private directory. After creating `blind.json`, grade the completed reviews into `grades.json` in that directory before scoring.

```bash
caffeinate -i python3 -B benchmarks/harness/patch_strategies.py --live
python3 -B benchmarks/harness/patch_strategies_score.py --blind "$root"
python3 -B benchmarks/harness/patch_strategies_score.py --score "$root"
```

1. Incomplete grades or traces halt scoring. A timeout requires an elapsed deadline and a verified outstanding request. Its findings field stays blank.
2. Tests reject omissions ranging from one record to the entire batch, duplicate assignments, invalid costs, nonfinite durations and impossible probe counts.
3. The sandbox preflight called a local dsdig function, imported numerical dependencies, blocked a source write and denied access to private and sibling files. The audit covered 502 requests across 48 sessions.
4. The manifest fingerprints the runner, probe source, fixtures, baseline, scoring dependencies and CSV. Live scoring checks source hashes. Archived replay reports source drift and verifies the scorer, scores, baseline and prices.
5. Every attempt used a fresh workspace. There was no retry or cached clean verdict. Missing probe evidence earns no execution credit.
6. Execution evidence comes from function names logged by the Python profiler, matched by module and name against source functions containing added lines. It is separate from the grader’s target matches.
7. The test suite checks a successful command with no relevant function call, a failed command with a marker, and the real failing historical tests. The independent replay also checks smaller and larger steps.
8. Warning volume alone cannot produce a hit. Generating the blinded file took 4.04 seconds. Auditing again and joining the grades took 4.04 seconds.
