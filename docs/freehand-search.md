# Should FreeHand always use bounded search?

16 December 2026 · [Harness tuning](harness-tuning.md) · [Worker comparison](harness-paired.md) · [Instructions tested](../benchmarks/harness/search.md) · [Other ideas](harness-instruction-ideas.md)

**Leave the full bounded-search instruction out of the general worker prompt.** Reserve it for investigations where a broad search could traverse dependencies, generated trees or very large logs. The rule helps avoid a particular kind of expensive search. For ordinary lookups, an extra discovery step can cost more than it saves.

For **DeepSeek workers on small code changes**, my preferred starting instruction is the shorter version below. For **Astra**, I would keep the plain prompt. The direct-read prompt had little effect on Astra's cost and did not improve its median latency. These two defaults are now [installed by model](../freehand/README.md). Other routes retain their prior search guidance. The coding measurements below predate the [Astra cache fix](harness-cache-audit.md#live-fix).

> When source and test paths are known, read the relevant parts together. Skip the directory listing. If paths are unknown, start with one scoped file listing.

![Changes in worker seconds, cost and tool calls per verified result relative to plain FreeHand](harness-samples/prompts.png)

## Interleaved coding comparison

After correcting the parent-directory metadata issue, I ran three repeats on ten tasks with named files and five bug-localization tasks. Each block interleaved both models and all three prompts in random order. All 270 submissions passed the original public and independent hidden checks. The table covers 45 trials per row. Times and costs include all worker attempts.

| Model | Prompt | Median time | Mean time | Cost per pass | Mean calls | Mean output |
|---|---|---:|---:|---:|---:|---:|
| DeepSeek | Plain | 3.36 s | 4.35 s | $0.00547 | 2.91 | 2,409 |
| DeepSeek | Bounded | 3.31 s | 3.92 s | $0.00541 | 3.16 | 2,239 |
| DeepSeek | Direct read | 3.20 s | 3.49 s | $0.00445 | 2.73 | 1,893 |
| Astra | Plain | 15.27 s | 17.07 s | $0.05120 | 2.33 | 485 |
| Astra | Bounded | 15.34 s | 15.97 s | $0.05226 | 2.36 | 475 |
| Astra | Direct read | 15.66 s | 16.51 s | $0.05120 | 2.36 | 485 |

**DeepSeek's direct read reduced the cost of the batch by 18.6% and total worker time by 19.7%.** The effect came mainly from fewer expensive attempts. The longest plain attempt took 21.15 seconds versus 6.12 seconds with direct read. Dropping any one of the 15 tasks still gives savings of 13.9–20.6% in aggregate cost and 10.2–21.9% in aggregate time. These ranges describe sensitivity to the task mix.

**The typical task is less clear.** With three runs per task, direct read had a lower median cost on 9/15 tasks and lower median time on 7/15. Bounded search won 10/15 on each measure against plain DeepSeek. No coding prompt comparison reached p < 0.05 on cost or time across the 15 tasks, even before adjusting for multiple comparisons. Treat the promising batch savings as provisional.

On named-file DeepSeek tasks the full bounded instruction raised costs 4.9% and tool calls 21%. On the five localization tasks, both instructions reduced cost by about 19%. Plain Astra already averaged exactly two calls on the named-file problems. It had little redundant work for the prompt to remove.

[Interleaved trials](harness-samples/focused-results.csv) · [Task order and source hashes](harness-samples/focused-manifest.json) · [Summaries](harness-samples/prompt-summary.csv) · [Paired comparisons](harness-samples/prompt-comparisons.csv) · [Reproduction guide](../benchmarks/harness/README.md#freehand-prompt-comparisons)

The comparison CSV reports raw two-sided sign tests of within-task medians. Ratios divide the instruction variant by plain FreeHand. The plots instead divide total resources by verified passes, then compute the change from plain. A few costly attempts can move the totals while leaving most task medians unchanged. The source lookup below has one attempt per condition and no direct-read arm.

## Searching 1,143 real source files

Twelve questions asked for three definitions each in a pinned Pi snapshot. An exact answer required the relative path, constant name and evaluated numeric value for each definition, in order. All 48 attempts passed. Each model saw every question once per condition in shuffled order. The workers could read the source, write an answer and use offline tools. The snapshot excluded dependencies and build trees. This tests source navigation with a precise target. It does not test a huge monorepo with noisy logs.

| Model | Prompt | Passed | Median time | Mean calls | Mean input | Mean output | Cost per pass |
|---|---|---:|---:|---:|---:|---:|---:|
| Astra 6.3 | Plain | 12/12 | 11.78 s | 2.33 | 4,014 | 283 | $0.0413 |
| Astra 6.3 | Bounded | 12/12 | 14.48 s | 3.17 | 6,287 | 380 | $0.0531 |
| DeepSeek 1214 Ultrafast | Plain | 12/12 | 5.02 s | 6.08 | 36,532 | 1,214 | $0.00630 |
| DeepSeek 1214 Ultrafast | Bounded | 12/12 | 4.19 s | 6.58 | 38,275 | 1,270 | $0.00700 |

**Astra** spent more and finished later on 11 of 12 questions for each measure. Its total input and output rose in every pair. Eight plain attempts used exactly two calls. For example, on the session manager question the worker searched for the relevant declarations and wrote the answer. With the rule it listed candidate files, ran a second search for matching lines with context, then wrote the answer. None of the 12 bounded attempts finished in two calls. Across the set, calls increased from 28 to 38.

**DeepSeek** finished sooner in 9/12 pairs. The instruction reduced cost on six and increased it on six. The aggregate cost rose 11%. A few larger reads can offset many small savings. On this evidence I would choose the rule for large, uncertain searches, and leave it off for a specific symbol lookup.

[Source lookup results](harness-samples/repo-results.csv) · [Revision and shuffle order](harness-samples/repo-manifest.json) · [Questions and independent checks](../benchmarks/harness/repo_search.py)

## Why the first speedup was hard to interpret

The [earlier proxy investigation](harness-costs.md#searching-the-repository) saw DeepSeek Ultrafast finish about 60% sooner in two bounded-search pairs. It also cost 37% and 28% less. This was the same open-ended question twice. It exposed a genuine cost of traversing a sprawling working tree. It cannot answer how often the rule helps in everyday work.

The [30-task suite](harness-paired.md) produced another apparent DeepSeek benefit. Median time fell from 4.77 to 3.31 seconds and modeled cost per pass from $0.00563 to $0.00434. The later search batch ran separately. The [shell audit](harness-instruction-ideas.md) also found an unexpected interaction. In 21 of 30 baseline DeepSeek attempts on named files, a permission error from listing the parent directory prevented the chained source read. With the instruction it happened in 11 of 30. On Astra, the search rule increased total calls from 234 to 245.

The original sandbox denied access to the parent directory of the worker. Asking for `ls -la` includes the parent entry. That can fail even if listing the source files succeeds. With `&&`, the next command never runs. The follow-up below permits metadata access to the immediate parent only. I verified the failure on the old policy and successful listing on the new one. Parent and sibling file reads and parent writes remained denied. The follow-up retained the same independent grader.


## Where to optimize next

1. **Keep the non-login shell fix.** It removes a measured startup cost from every Bash call and leaves the worker free to choose its tools.
2. **Target prompt caching on Astra.** In the [larger audit](harness-paired.md#why-pis-larger-prompt-was-cheaper-on-astra), plain FreeHand got no reads on these short coding tasks. Test moving stable instructions to the start of the message history. The expected benefit depends on crossing the cache threshold before the last request.
3. **Keep verification.** All variants ran the same independent checks. Reducing calls by skipping the test would change the job. The [instruction review](harness-instruction-ideas.md) proposes two further experiments for Python probes and final-answer length.
