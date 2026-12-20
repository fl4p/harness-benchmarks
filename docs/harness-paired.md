# Choosing a coding worker

16 December 2026 · [Harness tuning](harness-tuning.md) · [Reproduction guide](../benchmarks/harness/README.md#randomized-suite) · [Rate card](harness-costs.md#rate-card-and-calculation)

These runs predate the [live Astra caching fix](harness-cache-audit.md#live-fix).

**For short, verifiable work, start with DeepSeek 1214 Ultrafast.** Minimal Pi had the lowest cost per verified result. On Astra, plain FreeHand returned results sooner in most pairs while minimal Pi saved money through earlier cache reuse. Use the [interleaved FreeHand experiments](freehand-search.md) to choose instructions. The search rows here ran later than their controls.

![Seven worker configurations ordered by cost per passing solution, with median and 95th-percentile time](harness-samples/paired.png)

| Model | Harness | Passes | Median s | Worker s per pass | Cost per pass | Mean tools | Mean input | Mean output |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| DeepSeek | Pi minimal | 88/90 | 4.35 | 5.15 | $0.00357 | 5.63 | 11,362 | 1,249 |
| DeepSeek | FreeHand + search | 88/90 | 3.31 | 4.73 | $0.00434 | 3.43 | 9,816 | 1,618 |
| DeepSeek | FreeHand | 85/90 | 4.77 | 6.61 | $0.00563 | 3.62 | 11,725 | 2,146 |
| Astra | Pi minimal | 87/90 | 20.07 | 21.98 | $0.03914 | 5.90 | 8,042 | 487 |
| Astra | FreeHand | 87/90 | 15.48 | 17.64 | $0.05416 | 2.60 | 4,315 | 446 |
| Astra | FreeHand + search | 87/90 | 14.67 | 16.27 | $0.05481 | 2.72 | 4,698 | 420 |
| Astra | Codex | 87/90 | 21.22 | 24.67 | $0.12553 | — | 72,101 | 541 |

[Per-attempt costs](harness-samples/paired-costs.csv) · [Results by task category](harness-samples/paired-summary.csv) · [Cache counters](harness-samples/paired-cache.csv)

Codex reports shell commands separately, averaging 2.84. Pi can batch several tool calls per request. A FreeHand Bash call can also contain several commands. The number of tools alone predicts neither cost nor latency.

## Which differences held up?

- **Astra.** Plain FreeHand was faster than minimal Pi on 29/30 tasks. Pi cost less on 29/30. Both comparisons had adjusted p below 0.00001. FreeHand beat Codex on speed and estimated cost on all 30. Pi's price advantage over Codex also covered all 30 tasks. Pi's speed advantage over Codex was less consistent at 20/30.
- **DeepSeek.** Minimal Pi was cheaper than plain FreeHand on 24/30 tasks (adjusted p = 0.020). It was faster on 19/30, with no clear time difference after adjustment. DeepSeek used more output tokens than Astra but still cost less in matched harnesses on all 30 tasks.
- **Search rule.** DeepSeek with search finished sooner on 29/30 tasks in the later batch. Its cost was lower on 19/30, with weak evidence of a consistent reduction. The later batch confounds the time comparison. Astra showed no clear advantage on either measure.
- **Correctness.** No comparison established a quality difference. All 630 attempts produced submissions. Of 21 failures, 19 concerned whether the new parser exception had to wrap the error from a non-string input. The prompt asked for invalid decimal integers. All 19 passed a separate string-only regrade. The other two missed four-digit year padding on DeepSeek FreeHand. Excluding that entire parser problem leaves 87/87 on every route except plain DeepSeek FreeHand at 85/87. These tasks have little room to distinguish quality.

## What we measured

The original experiment used **30 small Python problems** across six categories. Five each covered localized fixes, bug localization, feature extensions, multi-file refactors, visible test failures and diagnosis. Each of three independently shuffled blocks contained every task and route once. Astra 6.3 used medium effort on the Codex backend. DeepSeek V4.1 Flash 1214 used max effort through Fireworks Ultrafast. Pi ran with four tools. FreeHand used non-login Bash, a fresh home and common task instructions. None of the 180 original FreeHand prompts included the bounded-search rule.

The first 450 attempts ran with 12 workers in 572.55 seconds. **434 passed both checks**, equivalent to about 2,729 verified jobs per hour at that mixed workload during this batch. The [audited CSV](harness-samples/paired-results.csv) contains all attempts. Their modeled cost was **$19.83**, including $19.04 in OpenAI API equivalents and $0.79 on Fireworks. This is below the $31.31 pilot projection. The new tasks generally required smaller responses. Subscription billing and API-equivalent pricing can differ substantially.

The 180 supplementary attempts added [the bounded-search instruction](../benchmarks/harness/search.md) to FreeHand on the same fixtures, models, effort settings and grading process. The [supplemental CSV](harness-samples/search-results.csv) adds 175 passes for $5.15, bringing the two batches to **609/630 verified at $24.98**. Their order follows the original randomized FreeHand subset. The second batch had the same concurrency limit and a different mix of requests. This leaves elapsed time sensitive to provider load and caching.

### How to read the statistics

Each task supplies one paired comparison. For time and modeled cost, take the median across all three attempts per task and route, including failed submissions. Compare those medians and count wins. For quality, compare the number passing out of three. Ties are removed from the exact two-sided sign test. The [comparison table](harness-samples/paired-comparisons.csv) adjusts across 24 tests using Holm's method. Its first route wins when the measured quantity is smaller. A blank p-value means all tasks tied or no comparison was available.

The median ratio uses those same within-task pairs. The unadjusted interval for a median ratio is the 10th to 21st ordered ratio for 30 tasks, about 95.7% coverage for independent continuous observations. The suite is hand-picked and some tasks share concepts. Treat these tests as exploratory. The results describe short, well-specified tasks, with limited evidence for large migrations, sustained debugging or broad repository work.

Cost per pass and worker seconds per pass use the full sum across all attempts divided by verified successes. They can differ from a ratio of task medians. Wall time includes startup, tool use and worker testing. It excludes the independent grader. The clients used the same fixture bytes, Python executable, public tests and grading sandbox. Their native prompt formats, tool APIs and permissions differ. FreeHand's offline policy denied metadata access to the parent of the working directory. Some commands beginning with `ls -la &&` consequently stopped before reading the intended files. Both FreeHand coding conditions retained that behavior.

### Why Pi's larger prompt was cheaper on Astra

The [40-request pilot audit](harness-cache-audit.md) predicted earlier reuse in Pi. The larger suite gives a stronger check. All 90 minimal Pi sessions had a read on request two. On **every one of 352 follow-ups**, the read equaled the previous input minus three tokens. Plain FreeHand recorded **zero reads in 324 requests**, even though its first input averaged only 871 tokens against Pi's 1,272. FreeHand sent 4,315 input tokens per attempt. Pi sent 8,042, of which only 1,992 were fresh.

The [per-request table](harness-samples/paired-cache.csv) checks the prefix arithmetic. In plain FreeHand the previous input minus top-level instructions, trailing status and three framing tokens fell below the [1,024-token threshold](https://developers.openai.com/api/docs/guides/prompt-caching) on all 234 opportunities to reuse an earlier request. A session's last request cannot benefit its own next turn if the session has ended.

Moving stable instructions to the beginning of the message history could make 67 of 90 sessions eligible for some reuse. Holding every other token and tool call fixed would shift 125,989 tokens to reads and save about $0.96 across 90 attempts. That would lower modeled cost per pass from $0.0542 to roughly $0.0432. This calculation assumes a hit at every eligible boundary. It remains a hypothesis for a live test. The benchmark left both clients unchanged.
