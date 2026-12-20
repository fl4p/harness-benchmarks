# Can compact FreeHand match minimal Pi?

16 December 2026 · [Harness guide](harness-tuning.md) · [Earlier compact prompt](harness-adapted.md) · [Decision rules](harness-decisions.md) · [Reproduction](../benchmarks/harness/README.md#pi-and-compact-freehand-on-the-same-issues)

**Compact FreeHand used 8.0% fewer Bash calls than minimal Pi.** They averaged almost identical elapsed time per draft, 201.1 vs 201.0 seconds. Compact FreeHand made about one extra model request per draft. Adding both decision rules gave the lowest observed cost and time per verified fix. None of the four planned cost comparisons cleared the adjusted 0.05 threshold.

For these text-only repair workers, I would start with the compact prompt when tool calls matter. Try both rules together when independent tests can catch regressions. The edit rule alone gave little reason to use it. The ranking needs a check on fresh issues before changing the general default. These trials left the installed prompts unchanged.

| Worker | Verified / 96 | Bash calls / draft | Model requests / draft | Seconds / draft | Estimated USD / fix | Seconds / fix |
|---|---:|---:|---:|---:|---:|---:|
| Minimal Pi | 57 | 21.45 | 17.16 | 201.0 | $0.06164 | 339 |
| Stock FreeHand | 54 | 21.59 | 19.98 | 229.3 | $0.07130 | 408 |
| Compact FreeHand | 59 | 19.74 | 18.20 | 201.1 | $0.05883 | 327 |
| Compact + edit | 55 | 20.22 | 18.46 | 203.2 | $0.06364 | 355 |
| Compact + edit + group | 60 | 20.19 | 18.41 | 196.6 | $0.05525 | 314 |

### Why fewer calls still took as long

Pi batched two or more Bash calls in 405 of 1,551 tool-using replies (26.1%). Compact FreeHand did so in 193 of 1,651 (11.7%). Before the first apparent edit attempt, Pi made 1,347 Bash calls in 861 model turns. Compact FreeHand made 1,246 calls in 1,006 turns. A Bash call can itself run several commands. The [transcript classifier](../benchmarks/harness/transcript_analysis.py) identifies likely source-write attempts by command pattern, including failed attempts.

Across each issue’s three repetitions, compact FreeHand used fewer Bash calls on 24 issues, more on seven and the same number on one. Its mean difference was −1.71 calls per draft (95% interval −2.91 to −0.40, exploratory sign test p = 0.0033). Model requests differed by +1.04 (−0.18 to +2.41). Average output differed by only 58 tokens. The elapsed time difference was +0.09 seconds (−18.4 to +16.6).

| Mean tokens per draft | First input | Uncached input across requests | Output including reasoning | Reasoning subset |
|---|---:|---:|---:|---:|
| Minimal Pi | 1,773 | 98,073 | 32,395 | 24,436 |
| Stock FreeHand | 1,933 | 102,579 | 36,803 | 28,449 |
| Compact FreeHand | 1,744 | 95,369 | 32,453 | 24,929 |
| Compact + edit | 1,777 | 96,283 | 32,876 | 25,492 |
| Compact + edit + group | 1,800 | 92,135 | 30,926 | 23,566 |

The first input includes the issue, tool definitions and memory. Using both rules lowered mean output by 1,528 tokens compared with compact alone, while adding 0.45 Bash calls. That helps explain why the lowest observed spending and fewest calls occurred under different prompts.

### Cost per verified fix

| Change | Estimated change | 95% issue interval | Holm p | Fully metered pairs only |
|---|---:|---:|---:|---:|
| Minimal Pi → compact | −4.6% | −19.3% to +10.0% | 0.880 | −5.1% (91 pairs) |
| Stock FreeHand → compact | −17.5% | −31.0% to −2.6% | 0.152 | −19.5% (90 pairs) |
| Compact → compact + edit | +8.2% | −10.1% to +30.8% | 0.880 | +9.8% (93 pairs) |
| Compact → compact + both | −6.1% | −16.3% to +5.3% | 0.880 | −6.3% (89 pairs) |

The intervals are unadjusted. The comparison with stock FreeHand had p = 0.038 before correction. Comparing both rules directly with Pi was exploratory. The point estimate was 10.4% cheaper and 7.1% faster per verified fix. Against compact alone, both rules won six matched drafts and lost five. The whole difference in pass count was one draft.

### How consistent was the result?

Each cell gives passes out of 32 and estimated USD per verified fix.

| Worker | Round 1 | Round 2 | Round 3 |
|---|---:|---:|---:|
| Minimal Pi | 19 · $0.05965 | 19 · $0.06361 | 19 · $0.06166 |
| Stock FreeHand | 19 · $0.06881 | 20 · $0.06116 | 15 · $0.08799 |
| Compact FreeHand | 19 · $0.06413 | 22 · $0.05047 | 18 · $0.06346 |
| Compact + edit | 18 · $0.06274 | 17 · $0.06803 | 20 · $0.06071 |
| Compact + edit + group | 21 · $0.05244 | 20 · $0.05212 | 19 · $0.06167 |

Compact used fewer Bash calls than Pi in every round (639 vs 665, 672 vs 715, 584 vs 679). It beat Pi on cost per fix only in round two. With both rules it cost less in the first two rounds and effectively tied Pi in the third. Pi solved 24 distinct issues at least once. Compact and compact with both rules each solved 23.

## What the five workers received

All workers ran DeepSeek 1214 Standard at high effort on Fireworks. They received the same issue text, direct-read guidance and selected Claude project memory. Each had only Bash, an isolated work directory and the same public checks. Each harness kept its own tool description and message format. Minimal Pi 1.10.0 ran without extensions or automatic project context. FreeHand 0.1.3 ran without status notes. We measured the first repair attempt without review or an overall worker deadline.

| CSV arm | Instructions |
|---|---|
| `pi` | Minimal Pi with its native system prompt |
| `base` | FreeHand with its stock system prompt |
| `mini` | FreeHand with the compact message below |
| `edit` | Compact message plus the rule on when to edit |
| `both` | Compact message plus both decision rules |

The [compact prompt](../benchmarks/harness/adapted_run.py) substitutes each worker’s directory for the placeholder.

```text
You are a coding assistant running inside FreeHand. Help users inspect files, run commands, and modify code.

<tools>
- bash: Execute Bash commands (ls, grep, find, etc.)
</tools>

<rules>
- Use Bash for file operations like ls, rg, find and for edits.
- Be concise in your responses.
- Show file paths clearly when working with files.
- When the task is complete, reply without calling a tool.
</rules>

<cwd>
{benchmark_workdir}
</cwd>
```

The first addition was the [edit rule](../benchmarks/harness/decision_run.py).

> Once you know where the behavior comes from and how to check the fix, make the smallest complete change. Read more only to resolve a specific question that could change the implementation.

The second addition was the grouping rule.

> Apply related edits together before running a focused check. Use its result to decide whether another edit is needed.

## Design and limits

Each of 32 historical dsdig Python issues received each prompt once in each of three rounds. The [runner](../benchmarks/harness/compact_run.py) shuffled issues, queued five variants together per issue and rotated their order. Each variant occupied each dispatch position 19 or 20 times and had a different position in each round for a given issue. Up to 32 drafts ran concurrently. Queue positions control dispatch order only. Start times, provider load and host contention still vary.

The starter revisions failed 114 of 143 selected hidden tests. Every starter failed at least one, and all 143 passed on their historical fixes. The [auditor](../benchmarks/harness/compact_audit.py) replays each saved submission in a fresh sandbox. A verified draft must pass both public and hidden tests. These issues also informed earlier prompt selection. The results describe repeat runs on familiar Python tasks. They cannot establish general performance on new repositories or [read-only review work](harness-agent-roles.md).

The primary outcome is estimated total spend divided by verified drafts, including the cost of unsuccessful attempts. The [pricing model](harness-costs.md) applies $0.15 per million fresh input tokens, $0.003 per million cache reads and $0.60 per million output tokens including reasoning. These are estimates from reported usage. The setup probe and offline grading are excluded. Time includes the worker, submission capture and an external public check. Summed seconds per fix describe worker effort, independent of concurrent queue throughput.

We specified four cost comparisons before dispatch. Compact FreeHand is compared with Pi and with stock FreeHand. Each decision variant is compared with compact FreeHand alone. Two-sided label swaps treat the three repetitions of each issue as one unit and assume exchangeability under the null. The [analysis](../benchmarks/harness/compact_report.py) applies Holm correction across the four comparisons and uses 10,000 paired issue resamples for 95% intervals. Other measures are exploratory. We specified no equivalence margin. A small observed difference does not establish parity.

### Replay and missing usage

All 480 drafts passed public checks and 285 passed the hidden tests too. We counted 8,851 completed requests and 15 interrupted requests with no usage. The latter affected Pi three times, stock four times, compact three times and the combination of both rules five times. All retries repeated the original request hash. Elapsed time includes these waits. Reported usage cost an estimated $17.65. The provider cost of interrupted attempts is unknown. The last column in the cost table omits both members of any affected pair, separately for each contrast.

The audit matched tool launches, request and schema hashes, worker sessions and submission contents. It checked the retry events against the worker and relay logs. Pi records a tool-free error turn before retrying. We exclude that turn from completed replies and retain the interrupted attempt in the timing and missing-usage counts. Two Bash commands timed out, one in Pi and one with both rules. Both drafts failed hidden tests and remain in the analysis. Pi supplied a text-only timeout, which the first replay rejected. The auditor now recognizes the specific error only with a matching tool, error status and duration. It keeps the failed command and its time. No raw session data was edited.

Tests cover missing requests, altered retries, invalid timeouts, mismatched schemas and excess assignments. Independent replay took 146.7 seconds and offline analysis took 3.5 seconds. The summary tables reproduced byte for byte.

[Design](harness-samples/compact-manifest.json) · [Per-draft results](harness-samples/compact.csv) · [Round summaries](harness-samples/compact-summary.csv) · [Differences](harness-samples/compact-effects.csv) · [Cost and timing ratios](harness-samples/compact-ratios.csv)
