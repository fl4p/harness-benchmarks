# How consistent is Pi’s advantage over FreeHand?

16 December 2026 · [Harness guide](harness-tuning.md) · [Reproduction](../benchmarks/harness/README.md#pi-system-prompt-in-freehand)

**Follow-up** — The [FreeHand-specific adaptation](harness-adapted.md) reduced cost per draft across the original 24 issues and eight new ones. The savings per verified fix remained uncertain.

**Pi usually cost less and ran faster on these Python repairs. The size of the advantage varied.** The [direct comparison](harness-fleet.md) found lower estimated spend for Pi on 56 of 72 matched drafts and shorter times on 61. Pi cost less in all three repetitions on 12 of 24 issues. FreeHand did so on one. On the other 11 issues the winner changed.

**Changing only FreeHand’s system prompt reproduced much of that behavior.** With minimal Pi’s prompt, FreeHand spent 16–19% less per draft and used about 21% less time in every round. The savings per verified fix were less certain because the variant passed four fewer drafts. Keep FreeHand’s stock default for now.

![Changes in estimated cost and worker seconds per verified fix, by repetition and comparison](harness-samples/repair-consistency.png)

## What happened when FreeHand used Pi’s system prompt?

Both sides ran FreeHand 0.1.3 with its usual Bash tool and required command descriptions. The only assigned change was the system message. We captured minimal Pi 1.10.0’s message at the API boundary and substituted each worker’s directory. It includes Pi’s identity, tool guidance and documentation references. It also removes FreeHand’s advice about managing its transcript. This experiment cannot isolate which part mattered. Installing that text verbatim would misidentify the harness.

| Round | Passes, stock / Pi prompt | Cost per draft | Time per draft | Cost per verified fix | Time per verified fix |
|---|---:|---:|---:|---:|---:|
| 1 | 16 / 16 | −17.6% | −21.4% | −17.6% | −21.4% |
| 2 | 17 / 16 | −16.1% | −21.5% | −10.8% | −16.5% |
| 3 | 17 / 14 | −19.4% | −21.2% | −2.1% | −4.3% |
| **Combined** | **50 / 46** | **−17.7%** | **−21.4%** | **−10.5%** | **−14.5%** |

Percentages measure the change from stock FreeHand. The Pi prompt cost less on 54/72 paired drafts and took less time on 55/72. Summing the three repetitions per issue, it won 18/24 issues on cost and 18/24 on time (two-sided sign test p = 0.023 for each). It cost less in all three repetitions on 10 issues. Stock won all three on none.

**The third round explains the difference between savings per attempt and per fix.** The variant spent about $0.785 in each round but verified only 14 fixes in the last one. Across all rounds both variants passed 41 pairs, stock alone passed nine, the Pi prompt alone passed five and both failed 17. On issue pass counts, stock led on six, the Pi prompt on three and 15 tied (p = 0.51). The pass-rate difference of −5.6 percentage points has a 95% interval from −18.1 to +5.6 points. A quality loss remains possible.

| Per verified fix | Stock | Pi prompt | 95% interval for change | Paired p |
|---|---:|---:|---:|---:|
| Estimated USD | $0.0572 | $0.0512 | −26% to +11% | 0.31 |
| Summed worker seconds | 237 | 203 | −30% to +6% | 0.18 |

Six retried requests across five pairs lacked usage, three requests on each side including one HTTP 502 on the Pi prompt. Time includes those retries. [Estimated costs](harness-costs.md) use reported tokens at Fireworks Standard rates. On the 67 fully metered pairs stock passed 47 and the Pi prompt passed 43. The savings per verified fix were similar at 9.9% in cost and 13.3% in time.

### Where the savings came from

| Measure | Stock | Pi prompt |
|---|---:|---:|
| Mean first request, input tokens | 1,921 | 2,087 |
| Completed model requests | 1,545 | 1,207 |
| Bash calls | 1,625 | 1,422 |
| Opening replies with multiple calls | 7/72 | 16/72 |
| Tool replies with multiple calls | 147/1,473 (10.0%) | 241/1,135 (21.2%) |
| Model turns before the first edit attempt | 897 | 675 |
| Later turns attempting edits | 145 | 99 |
| Mean output tokens, including reasoning | 35,629 | 28,747 |
| Mean reasoning tokens | 27,379 | 21,754 |
| Mean uncached input tokens | 101,043 | 88,739 |
| Mean seconds waiting for first content, summed per draft | 27.8 | 21.1 |
| Mean seconds per draft | 164.7 | 129.5 |

The Pi prompt added 166 tokens to the first request. The model grouped calls more often and took fewer turns. Of 338 fewer completed requests, 222 came before the first edit attempt, 46 were follow-up edits and 70 were other tool turns after editing. The [transcript classifier](harness-transcript-analysis.md) detects write attempts in commands. It cannot determine which were corrections. The estimated $0.506 saving across the queue came from $0.297 less output, $0.133 less uncached input and $0.076 less cached input.

The variant’s $0.0512 per fix is close to the $0.0513 for real Pi in the earlier trial. Those workers ran in separate experiments. Even the stock FreeHand controls ranged from $0.0557 to $0.0659 per fix and from 46 to 53 passes across the four studies. A direct comparison against Pi would be needed to claim parity.

## What changed across repetitions?

Each round covered the same 24 dsdig issues. A verified fix passed both public and hidden tests. Estimated cost per fix includes the spend on failed attempts. Times sum worker seconds across all attempts, including the review and any revision in the reviewed results.

| Round | Draft passes, Pi / FreeHand | Pi cost per fix | FreeHand cost per fix | Extra cost for FreeHand | After review, extra cost for FreeHand |
|---|---:|---:|---:|---:|---:|
| 1 | 17 / 13 | $0.0519 | $0.0859 | +65% | +55% |
| 2 | 14 / 16 | $0.0553 | $0.0557 | +1% | −8% |
| 3 | 16 / 17 | $0.0472 | $0.0601 | +27% | +18% |
| **Combined** | **47 / 46** | **$0.0513** | **$0.0659** | **+28%** | **+19%** |

Pi spent less in every round before dividing by passes. In round two FreeHand solved two extra drafts and finished with three extra passes after review. That was enough to reverse the reviewed cost per fix. Across all rounds the pass counts were too close to establish a quality winner. The issue-level sign tests gave p = 0.69 for drafts and p = 1.00 after review.

Across issues, Pi spent less on 21 of 24 three-draft totals (sign test p = 0.00028). For **cost per verified fix**, FreeHand’s estimated premium was 28% (95% interval +9% to +50%, paired test p = 0.0064). Dropping any one issue left a premium of 24–35%. The extra worker time was 34% (p = 0.0039). On the 64 pairs with complete usage and conclusive reviews, the draft cost premium was 32%. After review the full-sample premium of 19% had weaker evidence (p = 0.032).

## How to read the comparisons

The chart’s first two rows use the same paired workers at different stages. Each subsequent row is a separate experiment against its own stock FreeHand control. The [batching instruction](harness-batching.md) changed cost per fix by +5% (p = 0.59). [Omitting Bash descriptions](harness-bash-schema.md) changed it by −3% (p = 0.65). Neither gave a consistent improvement.

The analysis keeps all repetitions of each issue together. It recomputes each ratio from total spend or worker seconds divided by total passes. The two-sided paired test enumerates all 16,777,216 ways to swap the two labels within whole issues under an exchangeability assumption. A sign test separately counts which side won more issues, ignoring the size of the differences. The chart uses 10,000 paired issue bootstrap samples with seed 9129 for the 95% intervals. The individual experiment reports use separate seeds, so endpoints can differ slightly.

These are exploratory comparisons on one repository and model. The p-values have no adjustment for multiple tests. Repeating the same issues measures variability on this set and adds no new independent issues. Balanced order helps with shared load and cache effects, but the intervals omit provider drift and the cost of missing usage.

[Repetition totals](harness-samples/repair-repetitions.csv) · [Paired results and sensitivity checks](harness-samples/repair-consistency.csv) · [Statistical code](../benchmarks/harness/trial_consistency.py)

## Prompt trial verification

The [runner](../benchmarks/harness/prompt_run.py) used Fireworks DeepSeek 1214 Standard high with the same direct-read user instructions, frozen Claude guidance, sandbox, smoke tests and disabled status line on each side. Each repetition shuffled the 24 tasks and balanced which prompt went first. Up to 24 pairs ran concurrently. Each pair ran sequentially in fresh directories with no review or overall deadline. All 144 workers finished without relaunches. Installed defaults stayed unchanged.

The [audit](../benchmarks/harness/prompt_report.py) exercised both clients against a mock provider, checked the expanded system message and tool schema on every request, matched user prompts and sandbox launches, and replayed all 144 submissions against public and hidden tests in 58 seconds. An unrelated Pi profile was added to the shared runner during the trial. A private copy with the recorded launch hash allowed the audit to verify the original code. Regenerating the prompt summary from the sanitized records took 3 seconds.

The checks reject altered prompts, changed schemas, inconsistent prices and missing or surplus assignments. A retry without usage remains flagged. No verdict is cached. Tests include a corrupted system hash, duplicate rows and an extreme cost ratio. A zero denominator leaves the corresponding estimate undefined. The archived summaries can be recalculated without the private sessions. Full replay requires the original private run.

[Trial records](harness-samples/pi-system.csv) · [Summary](harness-samples/pi-system-summary.csv) · [Paired effects](harness-samples/pi-system-effects.csv) · [Manifest](harness-samples/pi-system-manifest.json)
