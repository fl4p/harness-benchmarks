# Worker queues and a single review round

16 December 2026 · [Harness guide](harness-tuning.md) · [Reproduction](../benchmarks/harness/README.md#worker-queues-and-a-single-review-round) · [Pricing](harness-costs.md)

**For routine repairs on this workload, use minimal Pi with independent tests.** A separate high-effort review of every draft added roughly 100–110 seconds per attempt. It recovered two solutions out of 144, both on the same bug. I would reserve review for cases with a specific unresolved concern. Selective review still needs a direct test.

![FreeHand throughput by queue size and verified repairs before and after review](harness-samples/fleet.png)

## What did a second look buy?

| Worker | Stage | Verified / 72 | Median / p95 seconds | Seconds per verified fix | Estimated USD per verified fix |
|---|---|--:|--:|--:|--:|
| Pi | Draft | 47 | 101 / 297 | 201 | 0.0513 |
| FreeHand | Draft | 46 | 136 / 361 | 269 | 0.0659* |
| Pi | Reviewed | 47 | 201 / 489 | 354 | 0.0763* |
| FreeHand | Reviewed | 48 | 247 / 587 | 424 | 0.0909* |

Each row counts all attempts, including failures. Seconds per verified fix divides the summed time of the workflows by their passes. It includes public checks and any review, revision and retry time. Hidden grading runs separately. Asterisks flag unreported usage on interrupted calls. The estimates use the recorded Fireworks Standard rates of $0.15 per million fresh input tokens, $0.003 cached and $0.60 output including reasoning. They exclude probes and the superseded pair. These are modeled costs. The provider account was shared.

FreeHand improved twice on `gutter`. Both drafts failed the check for blanking only the title left of the numeric ticks. Both revisions passed it. No passing submission became a failing one. The other 23 issues contributed zero additional verified fixes. Pi and FreeHand each solved just 3/12 attempts on the four newly added bugs.

| Worker | Approved | Approved despite failing hidden tests | Revision requested | Passing drafts sent back | Inconclusive | Patches changed | Recovered |
|---|--:|--:|--:|--:|--:|--:|--:|
| Pi | 30 | 7 | 37 | 20 | 5 | 36 | 0 |
| FreeHand | 34 | 9 | 36 | 19 | 2 | 33 | 2 |

The public smoke checks passed every draft and final patch. **16 of 64 approvals failed hidden tests.** Passing the selected tests also leaves behaviors outside those tests unresolved. An objection to a passing draft can still be valid. Five HTTP errors and two 65,536-token reviewer cutoffs triggered generic self-checks. Those seven inconclusive reviews count separately from explicit requests for revision. In all, 80 workers resumed, of which 69 changed production Python code.

The review policy cost an additional $2.51 in reported usage and 15,155 summed seconds over the drafts. Roughly $1.80 went to the reviewer alone. Its 2.87 million reported output tokens included 2.86 million reasoning tokens. Keeping the verdict short did little to limit that spend. For FreeHand, the two additional passes cost about $0.67 each across its queue. For Pi there was no additional pass to price.

### How certain is the comparison?

After review, each harness won three issues on pass count and 18 tied. A two-sided sign test gives p = 1.0. Resampling all three repetitions of each issue together gives a 95% interval from five fewer to seven more final FreeHand passes per 72. This sample cannot establish a quality winner. The two gains on one issue also provide little evidence for a general review benefit.

Across the **64 pairs with conclusive reviews and complete usage on both sides**, FreeHand went from 40 to 42 passes and Pi stayed at 41. Reviewed FreeHand needed $0.0899 and 411 seconds per verified fix against Pi’s $0.0744 and 338 seconds. The FreeHand-to-Pi ratios were 1.21 for cost and 1.21 for time, with exploratory 95% intervals of 1.01–1.43 and 1.01–1.44. The lower bounds are close to parity. This subset can favor easier tasks. The primary table keeps interruptions, including two FreeHand streams that retried without reporting usage for the interrupted responses.

Intervals use 10,000 paired issue resamples with seed 9111. They describe variation over this single repository's selected issues. They omit uncertainty from unreported tokens, shared machine load, provider drift and testing multiple comparisons. Timing favored Pi whether the worker ran first or second.

### Where time and tokens went

| Mean per assignment | Pi | FreeHand |
|---|--:|--:|
| First request input including the task and tools | 1,759 | 1,925 |
| Draft model time to first useful streamed content, summed seconds | 23.0 | 30.2 |
| Remaining draft response time, seconds | 98.8 | 128.2 |
| Draft tool duration summed over calls, seconds | 7.9 | 11.1 |
| Draft through public check, seconds | 131.1 | 172.0 |
| Review request, seconds | 77.5 | 86.2 |
| Revision worker, seconds including zeros | 22.1 | 23.7 |
| Full workflow, seconds | 231.3 | 282.3 |
| Full workflow Bash calls | 21.9 | 24.9 |
| Reported input including cache hits | 1,140,674 | 1,582,940 |
| Input served from cache | 90.9% | 92.3% |
| Uncached input | 103,571 | 121,931 |
| Reported output including reasoning | 51,896 | 63,170 |
| Reasoning subset | 43,407 | 53,110 |

FreeHand had a higher cache hit rate and still used 18% more uncached input per assignment. Its drafts spent about 37 more seconds on provider calls alone. That accounts for most of the 41-second draft gap. The next FreeHand experiment should target repeated tool output and the amount of generated reasoning. The observed gap does not isolate a cause.

Time to first content includes network and queuing. Tool times use Pi's event durations and FreeHand's Bash instrumentation. Pi can overlap calls, so subtracting summed tool time from wall time cannot reliably isolate local overhead. The first input count includes the user prompt. The provider does not expose a separate system-prefix count here.

### Design and audit

Each of 24 historical dsdig Python bugs ran three times per harness. Within each repetition the issues were shuffled and each harness went first 12 times. Pair members ran sequentially in independent clean directories, with up to 24 pairs active. No overall worker timeout was set. The earlier [effort comparison](harness-effort.md) used different prompts, memory, deadlines and tasks. Its results are separate.

- Both workers used Fireworks `accounts/fireworks/models/deepseek-v4p1-flash-1214`, Standard high. Each received the same issue, short direct-read instruction, project guidance, selected Claude project memory and global guard checklist. The manifest fingerprints the frozen text. Task-specific solutions stayed out. Pi 1.10.0 used Bash only with extensions and automatic project context disabled. FreeHand 0.1.3 used Bash only with status notes disabled. Each retained its own system prompt, tool schema and message formatting.
- One fresh reviewer using the same model and effort saw the issue, public result and diff with 12 lines of context. It had no tools, harness label, worker transcript or hidden tests. Approval ended the workflow. A finding, inconclusive response or unsuccessful public check gave the original session one more turn. No second review followed. This tests that specific policy. There was no separate no-feedback retry arm.
- The [extra four issues](../benchmarks/harness/loop_cases.py) cover plateau detection, typical capacitance cells, the integration origin and slope uncertainty. For two fixtures, unused export imports unavailable in the starter were removed from the test module. The selected assertions stayed intact. The 24 starters failed 73 of 101 selected hidden cases in total. Every starter failed at least one. All 101 passed on the historical fixes.
- Offline probes exercised each CLI, Bash isolation and session continuation. Live controls rejected a wrong-sign patch and approved a correct patch. The relay checked model, effort, user text and tool list before sending each request. The audit reconstructed review inputs, checked session identity, matched 3,372 Bash launches, and replayed the saved drafts and revisions in clean sandboxes. Missing records, mismatched coverage, unsupported passes and invalid timing stop the report. Tests cover missing usage, excessive cache counts, malformed verdicts and near and extreme time errors. No verdict is reused from a previous audit.
- **Pair 34 was rerun in full.** A 65,536-token cutoff caused FreeHand to add an automatic continuation notice that the original relay rejected. The corrected relay accepts the exact notice only following a cutoff. The [replay script](../benchmarks/harness/loop_retry.py) checked the original trace and reused the same order and starter. The displaced Pi submission passed both stages ($0.1075 and 526 seconds). FreeHand stopped before a source change ($0.0450 and 250 seconds). Both replacements passed both stages. Counting the interrupted submission as a failure instead would tie the final score at 47 each.
- The full offline replay took 105 seconds for the paired workflows and 20 seconds for the short queues. The archived table checks and summaries took under one second each on this Mac.

[Workflow records](harness-samples/loop.csv) · [Summary](harness-samples/loop-summary.csv) · [Paired effects](harness-samples/loop-effects.csv) · [Manifest](harness-samples/loop-manifest.json)

### Short prompt for another project

> Run three randomized Pi and FreeHand pairs on the same task using Fireworks DeepSeek 1214 Standard high with no worker timeout. Find CLAUDE.md, .claude/rules/ and ~/.claude/projects/&lt;project&gt;/memory/. Give both workers identical relevant memory, prompts, tools and clean checkouts. Have a fresh session of the same model review each diff blind. Allow one revision if flagged. Grade drafts and finals with hidden tests. Report passes, time, cost, tokens and tool calls locally.

## How many short jobs can run together?

**For these 45-job queues, 32 FreeHand workers cleared the queue fastest in both runs.** They finished in 33 and 39 seconds. At 16 workers the queues took 46 and 52 seconds. With 32 slots the median individual job took 10.1 seconds, up from 8.0 seconds with one slot. Choose 32 for a burst like this if the machine and provider have capacity. A shared account may warrant a smaller limit.

| Slots | Verified / 90 | Fixes/min | Mean active workers | Median / p95 seconds | USD per fix | Cached input | Output tokens/s for queue |
|--:|--:|--:|--:|--:|--:|--:|--:|
| 1 | 87 | 5.0 | 0.99 | 8.0 / 25.3 | 0.00264 | 12.2% | 179 |
| 4 | 89 | 20.5 | 3.76 | 8.4 / 25.1 | 0.00258 | 12.0% | 689 |
| 8 | 88 | 35.4 | 7.04 | 9.3 / 29.5 | 0.00253 | 16.9% | 1,209 |
| 16 | 87 | 53.3 | 10.57 | 9.7 / 26.1 | 0.00260 | 12.7% | 1,866 |
| 32 | 86 | 71.2 | 15.00 | 10.1 / 25.6 | 0.00268 | 17.7% | 2,466 |

FreeHand 0.1.3 ran Fireworks DeepSeek 1214 Standard high with the short direct-read instruction, status updates enabled and a 180-second worker limit. The first pass used 8, 16, 1, 4 and 32 slots. The second reversed them. Each pass held task order fixed across widths. The time to drain each queue includes grading. Worker latency excludes time waiting for a slot. Mean active workers is summed worker time divided by queue time. It falls well below 32 as the last few jobs drain. During active response generation the measured rate stayed between 321 and 330 output tokens/s per stream, including reasoning. Parallel requests explain the much higher aggregate rate.

All 450 workers finished within 41 seconds of starting. The logs show zero HTTP 429s, server errors, stream errors or missing usage. This is a finite queue test on shared infrastructure. It gives no sustained rate limit or guarantee for long repairs. Modeled spend was $1.139 across 437 verified solutions. All 450 passed the public checks. Nine of the 13 hidden misses came from `domain-errors`, where the task leaves non-string inputs ambiguous. All ten submissions on that problem passed a separate strings-only replay. The table keeps the original scores.

[Queue attempts](harness-samples/fleet.csv) · [Per run](harness-samples/fleet-windows.csv) · [Aggregates](harness-samples/fleet-summary.csv) · [Manifest](harness-samples/fleet-manifest.json)
