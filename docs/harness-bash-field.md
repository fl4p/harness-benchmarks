# Does requiring a Bash description make FreeHand less efficient?

18 December 2026 · [Earlier experiment](harness-bash-schema.md) · [Prompt crossover](harness-prompt-crossover.md)

**Keep the stock description for now.** Removing it saved 234 opening tokens on every issue and an estimated 6.2% per verified fix. The cost interval includes a small increase. The model still supplied a label on 99.1% of calls when the field was optional. Shortening the instruction preserved labels, but the follow-up used more model requests.

The stronger finding concerns the system prompt. In the previous crossover, Pi's prompt reduced the number of Bash calls and grouped more of them into each reply. Those two changes account for the entire 605-request difference. An [earlier explicit batching instruction](harness-batching.md#did-a-batching-instruction-improve-repairs) saved 101 requests but added 82 Bash calls on another workload. It produced no clear gain in cost per fix. Optimizing batching alone could miss the larger opportunity.

**Next experiment.** Compare the current compact-both prompt with the same prompt minus its two final decision rules, using FreeHand’s normal user wrapper and required descriptions on fresh historical issues. The [older 32-issue comparison](harness-compact.md) favored both rules on observed cost per fix, with substantial uncertainty. This would test whether the rules help under deployment conditions without copying Pi's identity, documentation or host paths. Use cost per verified fix as the primary outcome and track the two sources of request savings separately.

## 324 fresh repairs

All three arms used the FreeHand runtime with Pi's system text. Each faced the same 36 historical Python issues three times. A verified fix passed the held-out grader. Costs include failed attempts.

| Bash description | Fixes | USD per fix | Model requests | Labeled calls | Replies with multiple calls¹ |
|---|---:|---:|---:|---:|---:|
| Required | 82/108 | 0.02242 | 1,968 | 2,643/2,643 | 717/1,860 (38.5%) |
| Optional | 86/108 | 0.02038 | 1,978 | 2,582/2,606 | 667/1,870 (35.7%) |
| Absent | 82/108 | 0.02102 | 1,998 | 0/2,601 | 640/1,890 (33.9%) |

¹ Denominator includes only replies with a tool call. Batching describes how the model groups calls. It does not imply concurrent execution.

The primary comparison was absent versus required. The estimated change in cost per fix was **−6.2% (95% interval −14.8% to +3.4%)**. Both passed 78 pairs, each passed four that the other failed and both failed 22. The pass-rate difference spans −5.6 to +5.6 percentage points. Removing one issue at a time left estimated savings of 4.1% to 8.5%. Leaving out entire repositories made a larger difference. Estimated savings ranged from 1.2% without SymPy to 13.0% without Django. A separate 250,000-draw bootstrap holding the number of issues per repository fixed gave a cost interval of −14.2% to +2.3%. Summed worker time per fix changed by −0.3% (−10.1% to +11.3%).

A [paired sign-flip check](../benchmarks/harness/field_randomization.py) gave **two-sided p = 0.208**. It exchanges all three rounds together within each issue. The statistic is the absolute difference between each arm's total spend multiplied by the other arm's passes. Equal costs per fix give zero. Integer arithmetic and two sorted lists of half-sample sums count all 68,719,476,736 assignments including ties. This is an exact calculation under independent issue-wise exchangeability, a sensitivity assumption given the blocked schedule and shared repositories. It does not establish that the two arms are equivalent.

The model's first request for the absent arm preceded stock in 56 pairs and followed it in 52. The corresponding estimated savings were 8.1% and 4.2%. The recorded request windows overlapped in 32 pairs. These descriptive splits do not isolate a cache or scheduling effect.

The optional arm saved three opening tokens and had the lowest observed cost per fix, down 9.1% (−22.4% to +2.7%). It won seven pairs and lost three against stock. Three runs omitted all labels and the remaining 105 labeled every call. The optional treatment removes the required entry and replaces “Required” with “Optional” in the instructions. It leaves the examples in place. The model saw almost the same instructions and produced almost the same label coverage.

### Why 234 tokens can make so little difference

At $0.15 per million uncached input tokens, removing 234 tokens from each of 108 opening requests saves at most $0.00379 on those openings alone. The total measured spend difference was $0.11480. Across the entire trajectories, output cost fell by $0.06402, uncached input by $0.05140 and cached input rose by $0.00062. The model also generated 44,679 fewer reasoning tokens, which are included in output. Changes in the subsequent commands, responses and cache use make it impossible to assign all those savings to label text.

## A shorter required instruction

A separate exploratory comparison used one fresh trial per issue per arm. The shorter text asked for a brief active-voice description in the user's language without command text, flags, paths or internal reasoning. The field remained required.

| Instruction | Fixes | USD per fix | Requests | Labeled calls | Mean words per label |
|---|---:|---:|---:|---:|---:|
| Stock | 29/36 | 0.01913 | 655 | 850/850 | 5.98 |
| Short | 30/36 | 0.02043 | 712 | 902/902 | 5.82 |

The short version saved 188 opening tokens on every issue. Cost per fix rose by 6.8% (−13.6% to +32.1%). Labels are counted when nonempty. Their accuracy and readability were not graded. The two fresh arms ran together, so compare them within this table. The different stock estimates illustrate the noise in one round.

## Comparison with the earlier study

The [earlier 72 pairs](harness-bash-schema.md) used 24 dsdig issues, different prompts and a different grading setup. Removing the field reduced the share of tool replies containing multiple calls by 7.0 percentage points there and 4.7 points here. The present opening replies alone showed little change, with 77/108 multi-call openings without labels versus 80/108 for stock.

An exploratory equal-weight summary gives each study half the weight. It takes the geometric mean of the two cost ratios and the arithmetic mean of the rate differences. Resampling issues separately within each study gives a cost change of −4.6% (−11.6% to +3.2%), a pass-rate change of −2.1 points (−6.0 to +1.9) and a batching change of −5.8 points (−10.7 to −1.4). Excluding four earlier pairs with missing usage gives −5.1% (−12.2% to +2.9%) for cost. These intervals describe these two workloads. Multiple exploratory comparisons and differences in prompts and tasks limit generalization.

## Where the previous 605-request gap came from

The [prompt crossover](harness-prompt-crossover.md) used a command-only tool. Recounting its 432 transcripts gives the following totals across both runtimes.

| System prompt | Requests | Bash calls | Replies using Bash | Calls beyond the first in a reply | Replies without Bash |
|---|---:|---:|---:|---:|---:|
| FreeHand compact | 4,706 | 5,515 | 4,491 | 1,024 | 215 |
| Pi | 4,101 | 5,192 | 3,886 | 1,306 | 215 |

Every call beyond the first in a reply shares that request. Each prompt had the same number of requests without a tool start, including interrupted requests. Pi used 323 fewer calls and placed 282 more calls into replies that already had one. Together these account for 605 fewer requests. This is an accounting identity. It cannot say how many calls a forced change in batching would save.

Multi-call replies rose from 21.2% to 31.2% of tool replies, up 10.0 points (95% interval +7.0 to +13.1). On Pi the 300-request gap breaks down into 125 fewer calls and 175 more batched calls. On FreeHand the 305-request gap splits into 198 and 107. These are within-runtime comparisons under the same schema. The prompt swap changed many instructions at once.

Across issues, Pi increased the multi-call share on 29 of 36 and reduced requests on 30 of 36. Both occurred on 26 issues. Leaving out one repository at a time kept the batching increase between 8.4 and 11.4 percentage points and the request reduction between 10.3% and 16.2%.

## How many issues would settle the cost question?

The 108 trials per arm represent 36 distinct issues. Repeating an issue helps measure run-to-run variation but adds no new codebase coverage. At the observed variability, a fresh two-arm study with three rounds per issue would need roughly **60 issues for a 10% saving** or **253 for a 5% saving** at 80% power and a two-sided 5% threshold. These are planning estimates for the absent-versus-required comparison. A different prompt comparison could have different variability.

For each issue, sum costs and passes across rounds. Within each arm, divide each sum by the corresponding mean across issues and subtract normalized passes from normalized cost. The paired arm difference has sample standard deviation 0.291. The first-order log cost-ratio calculation gives issue count `ceil((2.802 × 0.291 / log(1 − saving))²)`. This assumes independent issues and similar variation in the next sample. Resampling the 36 issues 10,000 times gave a wide middle 95% range of 95 to 494 issues for the 5% target. Shared repositories could add further uncertainty.

## Additional issues for a follow-up

The [offline screen](harness-samples/bash-field-candidates.csv) identified **35 additional issues** with working controls, covering 24 Django, nine SymPy and two Sphinx issues. The original source failed all 44 target checks and passed all 1,384 preservation checks. The reference patches passed both sets. No model attempted these issues during this screen. The installed 36-issue catalog is unchanged.

I matched repository and version to the eight pinned runtimes and excluded the current 36 issues, the earlier nine and the runtime image tasks. Of 73 matches, 55 met the screening criteria, including disjoint nonempty test groups, at most 100 named tests, source and test patches and a supported test command. Seventeen failed at least one control. Three had infrastructure errors and remain unverified. Each control had 60 seconds. Runtime keys refer to the [historical catalog](../benchmarks/harness/historical_repairs.json). The additional sample is Django-heavy and too small to reliably resolve a 5% cost difference.

## Independent grading checks

Fresh offline grading reproduced all 1,256 completed submissions across the [original harness comparison](harness-four.md), the prompt crossover and both new comparisons. Each distinct issue and patch hash was graded once in the replay and its result compared with every matching submission. The 817 distinct combinations include 293 from the two new runs. The earlier four timeouts count as failures and were excluded from replay.

All 36 fresh controls matched the [historical calibration](harness-samples/historical-calibration.csv) apart from execution time. Before applying the reference patches, 75 target tests failed as expected and all 1,582 preservation tests passed. After applying them all tests passed. These checks confirm repeatable grading on this machine. They do not measure performance on new issues.

The [replay records](harness-samples/bash-field-replay.csv) give pass counts and patch hashes for each trial. The [reconciliation script](../benchmarks/harness/field_replay.py) reads the saved clean-grader outputs in `/private/tmp/bash-field-1218/regraded`. It does not launch containers. The original model calls were never repeated during this audit.

## Method and evidence

FreeHand 0.1.3 ran Fireworks DeepSeek V4.1 Flash 1214 Standard high with a 900-second deadline, normalized task text and the same API options as the earlier crossover. The relay replaced the outbound schema only. The native Bash description, command and timeout stayed constant. Removing the field also removes its required entry. Each trial used a fresh offline ARM64 Podman checkout and a separate grader. The main schedule shuffled issues each round and rotated the three arms within blocks of three. Four workers served the main run. Two served the shorter follow-up with 18 issues assigned to each submission order. Their schedules overlapped. Worker time includes checkout, extraction and cleanup and can reflect shared machine load.

All 5,944 main requests and 1,367 follow-up requests were metered. No new trial timed out. Estimated trial spend was $5.31433 and $1.16763 respectively at the [local rates](harness-costs.md). Five single-command smoke tests added $0.00138 outside the comparisons. Each interval uses 10,000 paired percentile bootstrap draws over whole issues, keeping all arms and rounds together. Comparisons involving optional or short instructions are exploratory.

- [Main trials](harness-samples/bash-field.csv) and [paired estimates](harness-samples/bash-field.json)
- [Short trials](harness-samples/bash-field-short.csv) and [paired estimates](harness-samples/bash-field-short.json)
- [Two-study estimates](harness-samples/bash-field-studies.json) and [analysis](../benchmarks/harness/field_studies.py)
- [Crossover call counts](harness-samples/prompt-batching.csv), [intervals](harness-samples/prompt-batching.json) and [trace analysis](../benchmarks/harness/cross_batching.py)

The local raw roots are `/private/tmp/bash-field-1218/paired` and `/private/tmp/bash-field-1218/short`. The adjacent snapshot uses the earlier crossover's runtime from revision `fb8804a5`. Each manifest identifies its inputs. To recompute estimates from the exported trials at the repository root, use the commands below.

```bash
/bin/bash -c 'python3 -B benchmarks/harness/field_effects.py docs/harness-samples/bash-field.csv'
/bin/bash -c 'python3 -B benchmarks/harness/field_studies.py'
/bin/bash -c 'cd benchmarks/harness && python3 -B -m unittest test_field test_cross_stats test_cross_wire test_four test_historical_suite test_historical_results test_batch test_schema'
```

[Main runner](../benchmarks/harness/field_run.py) and [short runner](../benchmarks/harness/field_short.py) use separate Python processes. Each accepts an output root and defaults to a dry run. The live option submits paid requests. [Main export](../benchmarks/harness/field_report.py) and [short export](../benchmarks/harness/field_compare.py) take a raw root and an unused CSV path, using the matching snapshot and local transcripts.

## Guard review

1. Missing scheduled trials, bad wire hashes, turn count mismatches or inconsistent metered totals interrupt the export. An undefined cost per pass is reported as null.
2. A wrong arm, a single altered later request and 1,000 altered requests all failed the wire audit. Duplicate, incomplete and oversized matrices failed the focused tests.
3. Smoke tests exercised each schema with actual Bash. Replays ran the held-out grader on the submitted patches.
4. The manifest binds the runner, native schema, runtime, client and dataset. The audit reconstructs the first request and checks schema, system and task hashes throughout each trial.
5. The runner preserves partial folders. Reports read fresh grades and traces and create new CSVs without overwriting existing ones.
6. Trial prices exclude smoke calls. No missing meter value was filled in for these runs.
7. Removing the model turn markers from a 13-request trace initially collapsed 12 tool replies into one. The corrected export rejects missing, misplaced opening and surplus markers. Both CSVs stayed byte-identical. The wire audit took 0.157 ms per 13-request trial in the best of five batches of 1,000. Main export took 5.1 seconds and the crossover trace analysis with bootstrap took 10.8 seconds. Replay reconciliation took 1.24 seconds and rejected missing evidence and a flipped grade. The sign-flip calculation took 0.35 seconds, matched brute force on small samples and gave a similar result to 500,000 independent simulated exchanges (p = 0.2085). The focused suites passed 50 tests, including the earlier batching and schema tests.
8. The comparison changes the actual schema sent to the model. Installed defaults, tool execution, grading and pricing remain unchanged.
