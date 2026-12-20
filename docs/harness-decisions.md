# Which FreeHand instructions change how DeepSeek works?

16 December 2026 · [Harness guide](harness-tuning.md) · [Earlier compact prompt](harness-adapted.md)

**Keep the stock FreeHand prompt for now.** Across the original 256 repairs, none of the three changes reliably reduced the estimated cost per verified fix. The rule about when to edit is the best candidate for a fresh test. We observed fewer turns with follow-up edit attempts. A separate 128-repair trial isolated the advice about editing context.

## Removing only the editable context advice

We removed exactly the following text from stock FreeHand and kept the next sentence about viewing images.

> Your editable context is stored in {transcript_path}. The framework writes it after every turn. You can edit it to remove, shorten or reorganize anything; if the file changes, your version is what gets sent next. Good context management should reduce overhead and remove irrelevant information from the context so you can stay more focused and do better work.

**The deletion saved 103 opening tokens and about one model turn per draft. It did not reliably reduce Bash calls.** Workers batched calls more often, made more calls before editing and attempted more edits overall. The estimated cost per verified fix rose 9.2% (95% interval −6.1% to +31.4%, two-sided issue-swap p = 0.30). This result leaves room for both a modest saving and a material increase.

| Metric | Stock | Advice removed |
|---|---:|---:|
| Passed public and hidden tests | 44/64 | 39/64 |
| Mean first input tokens | 1,940 | 1,837 |
| Bash calls per draft | 22.61 | 22.94 |
| Completed model requests per draft | 21.17 | 20.19 |
| Tool-using replies with multiple calls | 138/1,291 (10.7%) | 186/1,228 (15.1%) |
| Mean reported output tokens, including reasoning | 39,803 | 38,823 |
| Mean uncached input tokens | 122,142 | 116,302 |
| Estimated USD per draft | $0.0455 | $0.0440 |
| Elapsed seconds per draft | 292 | 263 |
| Bash calls per verified fix | 32.89 | 37.64 |
| Estimated USD per verified fix | $0.06614 | $0.07225 |
| Elapsed seconds per verified fix | 425 | 431 |

**Where the calls went.** Before the first detected edit attempt, the shorter prompt used 716 model turns against 765 for stock while increasing Bash calls from 913 to 952. Later apparent edit calls rose from 132 to 150. Other calls after the first edit fell from 338 to 302. Both prompts used 64 calls on the first edit turn. The net change was 1,447 → 1,468 Bash calls or +0.33 per draft (95% interval −1.50 to +2.36). Both variants opened with multiple calls on 9 of 64 drafts. No worker edited its transcript.

**How consistent was it?** Stock alone passed seven pairs, the shorter prompt alone passed two, both passed 37 and neither passed 18. The entire five-pass difference came from round one (23 vs 18). Both passed 21 in round two. Cost per verified fix increased in both rounds. Each of the 32 issues ran twice, once in each order. The per-fix totals include all failed drafts. No individual prompt change has demonstrated a dependable economic advantage here.

**Timing and retries.** There were 2,647 completed requests and 11 interrupted attempts without token counts across ten pairs. Eight interruptions affected stock and three affected the shorter prompt. Nine retries occurred within 3.3 seconds of each other. Workers spent 2,285 vs 972 seconds on interrupted attempts, accounting for 71% of the difference in total elapsed time. This makes the apparent speed gain per draft hard to attribute to the prompt. Costs use reported usage only.

On the **54 fully metered pairs**, stock passed 37 and the deletion passed 32. Bash calls averaged 21.89 vs 21.30 per draft, reversing the small difference in the full sample. The estimated cost per fix still increased by 8.7% ($0.0623 → $0.0677) and seconds per fix increased by 9.7% (349 → 383). Excluding interrupted pairs is a sensitivity check. The interruption pattern may depend on the workload.

**Design and verification.** The same DeepSeek 1214 Standard high route, Bash schema, direct-read task, Claude memory, sandbox, hidden tests and case revisions were used as in the original trial. The [runner](../benchmarks/harness/advice_run.py) specified cost per pass as primary before launch. The other outcomes are exploratory. We used the same paired issue resampling and label swaps described below. The [retry audit](../benchmarks/harness/advice_retry.py) matches every relay start to a worker send and request hash, checks for a byte-identical retry and uses client elapsed time on interrupted attempts. A late server response can arrive after the next turn. No token counts were imputed. We tested missing and extra records, mismatched retries and altered usage. The retry checks took 2.75 seconds for 126 finished drafts during the run. Independent replay of all 128 drafts with these checks took 108.4 seconds. The offline tables reproduced byte for byte.

[Reproduction](../benchmarks/harness/README.md#removing-only-the-editable-context-advice) · [Manifest](harness-samples/advice-manifest.json) · [Drafts](harness-samples/advice.csv) · [Totals and rounds](harness-samples/advice-summary.csv) · [Effects](harness-samples/advice-effects.csv) · [Per-fix estimates](harness-samples/advice-ratios.csv)

## What changed on complete repairs?

We ran DeepSeek 1214 Standard at high effort on 32 dsdig Python issues. Each row below compares 128 drafts with one change against 128 without it, balanced over all four combinations of the other two settings. The rows use the same 256 drafts. We counted all costs and worker seconds, including failures.

| Change | Passes off → on | Estimated USD per fix off → on | Change (95% interval) | Worker seconds per fix off → on | Adjusted p for cost |
|---|---:|---:|---:|---:|---:|
| Omit transcript and image guidance | 79 → 75 | $0.0681 → $0.0738 | +8.4% (−5.7 to +28.7%) | 357 → 391 | 0.918 |
| Say when to start editing | 76 → 78 | $0.0733 → $0.0685 | −6.6% (−17.4 to +4.9%) | 388 → 359 | 0.918 |
| Ask for grouped edits | 78 → 76 | $0.0713 → $0.0705 | −1.0% (−13.4 to +16.0%) | 376 → 371 | 0.918 |

**When to edit.** Average turns before the first detected edit attempt barely moved (11.72 → 11.60). Later turns containing an attempted edit fell from 2.29 to 1.77, a change of −0.52 (95% interval −1.03 to −0.08). The [classifier](../benchmarks/harness/transcript_analysis.py) recognizes source-write patterns in Bash commands, including failed attempts. This was one of many exploratory measurements. The pooled result differs from adding the rule to stock alone. That variant passed 22/32 against 20/32, but its higher spend per draft left the two nearly tied at $0.0658 and $0.0654 per fix respectively.

**Order matters for interpretation.** For 16 issues the edit rule always ran first in its pair. For the other 16 it always ran second. Estimated savings per fix were 12.2% and 1.1% respectively. Later edit attempts fell in both groups. The groups contain different issues, so this split cannot identify an order effect. The other two factors were balanced within each issue. For the next test, run stock and the edit rule alone in both orders on every fresh issue.

**Grouped edits.** This rule reduced total spend on 24 of 32 issues (unadjusted sign test p = 0.007). The mean draft used 1,908 fewer output tokens and 1.17 fewer model requests. The two fewer passes left little saving per fix. A sign test measures how often the change helps, irrespective of how much it saves or costs.

**Editable context.** Omitting the paragraph cut the mean opening input by 167 tokens and increased multi-call openings from 11/128 to 18/128. Mean requests per draft rose slightly from 20.48 to 20.63. Counting opening batches alone would have given a misleading recommendation.

### All eight combinations

Each entry has one draft per issue. Treat these as descriptive results. The three bits indicate omission of the context paragraph, the edit rule and the grouping rule, in that order.

| Prompt | Passes / 32 | USD / draft | Seconds / draft | USD / fix | Seconds / fix |
|---|---:|---:|---:|---:|---:|
| 000 Stock | 20 | $0.0409 | 211 | $0.0654 | 338 |
| 001 Group | 18 | $0.0430 | 233 | $0.0764 | 414 |
| 010 Edit | 22 | $0.0452 | 233 | $0.0658 | 340 |
| 011 Edit + group | 19 | $0.0390 | 203 | $0.0657 | 343 |
| 100 Omit | 17 | $0.0449 | 243 | $0.0845 | 458 |
| 101 Omit + group | 21 | $0.0454 | 235 | $0.0692 | 358 |
| 110 Omit + edit | 19 | $0.0427 | 229 | $0.0719 | 386 |
| 111 Omit + edit + group | 18 | $0.0401 | 210 | $0.0712 | 373 |

The [opt-in launcher](../freehand/README.md#trying-the-deepseek-decision-rules) can apply these changes to one session. We left the installed prompt unchanged.

## Which instructions changed the opening?

The [first experiment](harness-samples/clause_first.md) collected 576 first replies. It varied eight parts of FreeHand’s system message on a common template and included both exact prompts as controls. The following changes are averages over the other settings. They measure percentage points of first replies proposing at least two Bash calls.

| Change | Change in multi-call openings | Holm-adjusted p |
|---|---:|---:|
| Remove the transcript and image paragraph | +10.5 pp | 0.064 |
| Ask for concise replies | +6.6 pp | 0.137 |
| Say to finish with a reply without tools | +5.9 pp | 0.896 |
| Replace the introduction with the shorter coding role | +2.0 pp | 1.00 |
| Include the working directory in the system message | +2.0 pp | 1.00 |
| Ask for clear file paths | −1.2 pp | 1.00 |
| Expand the Bash description in the system message | −4.3 pp | 1.00 |
| Tell the worker to use Bash for file operations and edits | −4.3 pp | 1.00 |

The largest difference was 34/256 versus 61/256 openings with multiple calls when the paragraph was removed. Its unadjusted p-value was 0.008. None of the eight individual effects cleared the adjusted 0.05 threshold. The Bash tool schema on the API stayed identical in this test. [Earlier probes](harness-batching.md) changed the schema itself.

### A separate test of the two parts of the paragraph

The [replication](harness-samples/clause_split.md) started from the exact stock prompt. Each issue received all four variants in randomized order three times. The primary comparison was removing both parts versus leaving both in place.

| Instructions retained | Multi-call openings |
|---|---:|
| Both, as in stock FreeHand | 5/96 |
| Transcript only | 11/96 |
| Image only | 6/96 |
| Neither | 11/96 |

Removing the paragraph increased the rate by 6.25 percentage points (95% interval −2.1 to +14.6, p = 0.244). Averaging over the other setting, removing the image sentence gained 5.7 points and removing the transcript guidance gained 0.5 points. Neither secondary contrast was conclusive. The image sentence mentions the transcript path again. Removing it also saves 59 input tokens, so this experiment cannot distinguish its wording from its length or the extra path. Removing the whole paragraph saved 160 input tokens in the captured opening.

## Editable context, compaction and caching

In FreeHand 0.1.3, the stock prompt tells the model about a session file named `transcript.json`. The runtime’s `Agent.load_transcript_if_edited` adopts a changed history before the next request and retains any new items from the current turn. A worker with access can use Bash to replace a bulky result with a short note or insert an image. FreeHand also has an independent rolling-summary mechanism in `runtime/compaction.py`. It defaults to disabled. When enabled, it can replace older history with a summary and retain recent turns.

Both kinds of rewriting can cost cache hits. [Fireworks prompt caching](https://docs.fireworks.ai/guides/prompt-caching) can reuse an exact token prefix. An edit near the beginning can require processing a long suffix again, even if the remaining text is identical. Appending a new turn preserves the previous prefix. A shortened history can still pay off if the saved tokens over future turns outweigh that first extra cost. Prefer limiting overly broad tool output before it enters the history, especially on short workers.

The repair sandbox restricts Bash to the isolated work tree. Read and write probes under each of the 256 sandbox policies denied access to the actual session transcript while allowing the working directory controls. All 256 session records reported zero transcript edits and had compaction disabled. This trial measures the effect of advertising that capability. The impact of actual history edits or automatic compaction would need a separate test.

### When would workers need a checkpoint?

For each worker we took the largest input token count reported by Fireworks for a single request, including cached tokens. Summing prompts over the session would count the same prefix many times. The median peak was **75,594** and the largest was **242,709**. [Per-worker peaks](harness-samples/decision-context.csv) · [Calculation](../benchmarks/harness/decision_context.py)

| Peak input at least | Workers | Share |
|---:|---:|---:|
| 64,000 | 148/256 | 57.8% |
| 128,000 | 27/256 | 10.5% |
| 160,000 | 8/256 | 3.1% |
| 200,000 | 3/256 | 1.2% |
| 256,000 | 0/256 | 0% |

The 27 drafts reaching 128,000 tokens came from ten distinct issues. All three reaching 200,000 came from the same issue, `split-grid`. These frequencies depend on the task mix.

**Let the harness choose when to compact and ask the model to summarize older turns.** Keep the prompt and conversation append-only until the next request risks exhausting the window. Reserve room for the next answer, tool results and token estimation error. Keep recent messages intact and include the goal, constraints, files changed, checks run, unresolved failures and next step in the checkpoint. Avoid asking every short-lived text worker to curate its own history. Image workflows may still need the transcript instructions.

FreeHand 0.1.3 already implements this policy as an option. With `compaction.enabled` set to true, it checks the estimated context before each model call. It uses `context_window` minus `reserve_tokens` (default 16,384), capped by `compaction.threshold_tokens` if supplied. It aims to retain the latest 20,000 tokens and can attempt compaction once on overflow. These benchmark sessions had no configured window. Supply the route’s actual window or an explicit threshold to trigger compaction proactively. The counts above describe exposure at illustrative sizes. Actual triggers would depend on FreeHand’s estimates. No timing or cost benefit from compaction was measured.

Compaction itself takes one or two additional model calls. FreeHand clips older tool results to the first 2,000 characters for the summarizer and uses a shorter summary request when it splits a user task. Details near the end of long logs can be lost. This is another reason to limit tool output at the source.

## What we tested

The opening experiment varied eight parts of the system message while leaving the model, Bash tool, user request, memory and API options fixed. Its primary outcome was the fraction of first replies proposing two or more Bash calls. A single Bash call can contain several commands. The opening experiment executed none of them.

The repair experiment tests whether the strongest portable opening result also matters when workers edit and verify code. We selected removal of the transcript and image paragraph and crossed it with two independent decision rules. The first targets exploration before editing. The second targets repeated edits and checks.

> Once you know where the behavior comes from and how to check the fix, make the smallest complete change. Read more only to resolve a specific question that could change the implementation.

> Apply related edits together before running a focused check. Use its result to decide whether another edit is needed.

All eight combinations ran once per issue, including the original stock system message. Each issue contributes four matched comparisons per rule, with the other two rules held fixed. The schedule randomized prompt order and balanced first and second positions across four rounds of 32 sequential pairs, with up to 24 pairs active. Matched comparisons can span different rounds. Workers shared a fixed direct-read instruction, frozen project guidance and Claude memory, the stock Bash schema and a disabled status line. Each ran in a clean sandbox with no review or overall deadline. The [cost model](harness-costs.md) applies Standard rates to reported usage. The primary economic outcome is total estimated spend divided by the number of drafts passing both public and hidden tests.

Worker seconds use `wall_s`, which includes capturing the draft and running an external public check. This averaged 0.54 seconds more per draft than CLI-only `worker_s`. Hidden-test replay time is excluded.

We group all observations from each issue together for inference. For the three cost-per-fix comparisons we use two-sided paired label swaps and adjust p-values with Holm’s method. These tests assume the two labels are interchangeable within each issue under the null. They do not replay the constrained scheduling algorithm. Other outcomes and the results for individual combinations are exploratory. We use 10,000 paired issue resamples for 95% intervals. The same 32 dsdig Python issues appear in both experiments. The full repairs use independent model calls on familiar issues, so they cannot establish that the findings generalize to other repositories or models.

### Verification and data

Independent replay took 217.7 seconds for 256 drafts. It confirmed 154 passes and 102 failures. All 5,262 worker requests had usage records, covering 5,658 tool calls and $10.92 of estimated spend. The audit checks the frozen code, fixtures, prompt and tool hashes, assignment order, submission contents, worker logs and timings. Missing usage stays visible. The peak calculation rejects incomplete usage and cross-checks per-request counts against session totals. A [separate manifest](harness-samples/decision-context-manifest.json) binds the context export to the calculation and audited repair manifest.

The offline checks exercise missing, duplicate and grossly oversized schedules, altered prompts, modified peaks and inconsistent usage. No pass verdict is cached. Generating the peaks and their hashes took 1.32 seconds. Checking the launcher with all eight sessions and altered templates took 1.71 seconds. A new offline preflight matched a fresh mock run against both historical reference manifests in 0.87 seconds. It runs before dispatch when following the reproduction commands.

[Reproduce the experiments](../benchmarks/harness/README.md#decision-instructions-in-freehand) · [Design](harness-samples/decision-manifest.json) · [Per-draft metrics](harness-samples/decision.csv) · [Summary](harness-samples/decision-summary.csv) · [Effects](harness-samples/decision-effects.csv) · [Per-fix estimates](harness-samples/decision-ratios.csv)
