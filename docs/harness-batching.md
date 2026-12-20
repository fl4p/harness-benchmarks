# Why Pi grouped more Bash calls

16 December 2026 · [Harness guide](harness-tuning.md) · [Earlier review trial](harness-fleet.md) · [Reproduction](../benchmarks/harness/README.md#bash-batching)

**Keep the current FreeHand defaults.** One extra sentence made DeepSeek group more checks. Over 72 matched repairs that saved 101 completed model requests, but added 82 Bash calls and 10% more reported reasoning tokens. We saw no reliable speed or cost gain.

## What “waiting for first token” measured

On the earlier 72 matched drafts per harness, the relay timed each request until the first nonempty reasoning, text or tool-call event. This includes network and queue time. It does not isolate prompt processing. It also differs from the time until a user sees text.

| Draft metric | Pi | FreeHand |
|---|---:|---:|
| Requests including interrupted streams | 1,212 | 1,591 |
| Mean wait per request | 1.364 s | 1.365 s |
| Median / p95 | 1.250 / 2.379 s | 1.249 / 2.383 s |
| First request of the task | 0.980 s | 0.958 s |
| Mean cumulative wait per task | 22.97 s | 30.17 s |
| Multi-call opening replies | 30/72 | 2/72 |
| Multi-call replies among replies using tools | 257/1,140 | 113/1,518 |

Pricing the 379 extra requests at Pi's average wait accounts for 7.18 of the 7.21 extra seconds per FreeHand draft. The difference in mean latency contributes 0.026 seconds. A batch here means multiple Bash tool calls in one model response. One Bash call can itself contain several shell commands.

[Raw timing counts](harness-samples/batch-history.csv) · [Summary](harness-samples/batch-timing.csv)

## What changed the first response?

The opening gap appears before any tool results or reasoning history. I captured both real CLIs’ opening request templates offline, then crossed four settings in all 16 combinations. Each combination ran once on each of 24 issues in randomized order within issue. The same Fireworks DeepSeek 1214 Standard high model received the same task and frozen memory. The probe counted distinct tool-call indices and executed none of the proposed commands.

| Setting swapped | FreeHand version | Pi version | Change in multi-call replies | 95% issue bootstrap interval |
|---|---:|---:|---:|---:|
| Bash definition | 25/192 | 59/192 | +17.7 pp | +8.9 to +26.0 |
| System prompt | 26/192 | 58/192 | +16.7 pp | +7.3 to +26.0 |
| User message wrapper | 37/192 | 47/192 | +5.2 pp | −2.1 to +12.0 |
| API options | 46/192 | 38/192 | −4.2 pp | −10.4 to +2.6 |

Each row averages over the other three settings using the same 384 responses. The complete Pi combination batched on 8/24 tasks and the complete FreeHand combination on 1/24. Interactions are possible. The effects should not be added together.

Pi's Bash definition requires only a command. FreeHand also requires a human-readable description for each call and gives detailed formatting guidance. Pi asks for concise replies. FreeHand describes how to manage editable context. Neither stock prompt explicitly asks for batching. Pi sends the task in a text block. FreeHand adds a small environment header. Both send high effort, with Pi specifying a maximum output length and FreeHand enabling thinking explicitly.

Two further variants held the rest of FreeHand fixed. Removing just the description field produced 4/24 batches and adding the sentence below produced 6/24. These 48 additional responses bring the total to 432. They give a weaker basis for attributing the result to any single phrase. The strongest evidence is for the Bash definition and system prompt as a whole. A two-sided issue sign test gives p = 0.00049 for the tool definition and p = 0.052 for the system prompt. The sign test counts directions and the intervals use magnitudes. Intervals use 10,000 paired issue resamples without adjustment for multiple comparisons.

[Opening responses](harness-samples/batch-frames.csv) · [Factor effects](harness-samples/batch-factors.csv) · [Probe manifest](harness-samples/batch-frames-manifest.json)

## Did a batching instruction improve repairs?

The treatment added one sentence to the FreeHand system prompt.

> When several read-only checks are independent, issue them as separate Bash tool calls in the same response, waiting for results before any dependent step.

The design reused the 24 historical bugs, three repetitions, 24 concurrent pair slots, randomized order, frozen Claude guidance, direct-read task text and independent hidden tests from the earlier study. This trial stopped at the first draft to isolate the worker. Commands still ran sequentially. Both arms had identical tools, no overall deadline and status messages disabled.

**All 72 pairs finished.** Fireworks suspended the shared account after 19 complete pairs. After access returned, I reran both sides of the other 53 pairs from fresh starters in the same order. The original 19 pairs matched their earlier audit exactly. The separate first-response probes overlapped part of the original run on the shared account.

| Metric | Baseline | Batching instruction |
|---|---:|---:|
| Verified | 52/72 | 51/72 |
| Multi-call opening replies | 6/72 | 17/72 |
| Multi-call tool replies | 133/1,451 (9.2%) | 270/1,350 (20.0%) |
| Completed model requests | 1,523 | 1,422 |
| Bash calls | 1,620 | 1,702 |
| Mean cumulative first-event wait | 28.53 s | 27.55 s |
| Mean reported reasoning tokens | 26,523 | 29,192 |
| Mean reported output including reasoning | 34,927 | 37,415 |
| Mean seconds per assignment | 166.6 | 172.6 |
| Summed seconds per verified fix | 230.6 | 243.7 |
| Modeled USD per verified fix, reported tokens only | 0.0557 | 0.0585 |

Each verified fix took 5.7% longer and cost 5.0% more at the recorded rates. Saving one second of cumulative wait per task was insufficient to offset extra generation. The mean change in time per assignment was +6.1 seconds, with a 95% interval from −9.0 to +19.4 seconds. The cost difference per assignment was +$0.0012, with an interval from −$0.0036 to +$0.0050. The sample does not establish a slowdown or a quality difference.

Each arm retried eight requests without reported usage. The time totals include those interruptions. Restricting the comparison to **60 pairs with complete usage**, baseline passed 46 and batching passed 44. Baseline needed 187 seconds and $0.0470 per verified fix, compared with 209 seconds and $0.0515 for batching. The 53 recovered pairs alone passed 37 each.

At the [recorded rates](harness-costs.md), reported usage cost $5.880 for the matched repairs, $1.449 for the superseded attempts and $0.061 for the opening probes. The superseded attempts include 12 completed workers without a matched counterpart, 24 interrupted after at least one response and 70 rejected on their first request. These estimates omit unreported work and do not establish the reason for the account suspension.

[Matched repairs](harness-samples/batch.csv) · [Summary](harness-samples/batch-summary.csv) · [Issue effects](harness-samples/batch-effects.csv) · [Excluded attempts](harness-samples/batch-excluded.csv) · [Manifest](harness-samples/batch-manifest.json)

## Could concurrent reads or reasoning history close the gap?

Even perfect overlap of every co-issued tool, including calls that may depend on one another, would save at most **0.084 seconds per baseline assignment and 0.200 seconds with the instruction** at the observed durations. The calculation subtracts the longest call in each response from the sum of its tool durations. It assumes zero scheduling overhead and unchanged tool durations.

The [offline concurrent read prototype](../benchmarks/harness/batch_reads.py) ran the installed FreeHand Bash handler serially and concurrently with separate worker state, preserving output order. It replays only complete batches of simple reads of known starter files. Nineteen batches with 47 calls qualified. Elapsed time across them fell from 967 to 446 milliseconds. The full output bytes matched, as did the displayed results after normalizing duration labels and turn-specific output paths. This small [replay](harness-samples/batch-reads.csv) measures local execution only. The gain is too small to justify changing the installed executor.

An [offline two-turn test](../benchmarks/harness/test_batch.py) fed both CLIs the same synthetic reasoning marker followed by a tool call. Both included it in the next request's reasoning field. That rules out a blanket claim that Pi drops all such history. It leaves long-context behavior open.

## Checks and limitations

The audit matched worker and source hashes, checked both prompt templates and session identity, verified tool launches, and replayed all 144 saved drafts in fresh sandboxes. A missing result cannot become a pass. The initial partial audit required an explicit HTTP 412 for each failed worker and reported excluded usage separately. The full audit took 44 seconds. Regenerating the summaries took about one second.

The read prototype constructs fresh quoted commands for a small allowlist and runs them in the benchmark sandbox. Missing files, writes, pipes, unsupported options and extreme malformed examples are excluded. Execution errors or mismatched outputs stop the replay. Cases that cannot run do not count as successful reads. No pass verdict is cached.
