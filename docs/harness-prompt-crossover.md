# Pi and FreeHand prompt crossover

18 December 2026 · [Earlier four-worker comparison](harness-four.md) · [Historical repairs](harness-historical-repairs.md)

[432 trials](harness-samples/prompt-cross.csv) · [Manifest and paired intervals](harness-samples/prompt-cross.json) · [Run](../benchmarks/harness/cross_run.py) · [Request normalization](../benchmarks/harness/cross_wire.py)

**The reduction in model requests followed the Pi prompt across both runtimes.** With the same tool schema and task, Pi's prompt used 4,101 requests versus 4,706 with compact-both, down 12.9% (95% issue bootstrap interval 8.5–17.2% fewer). Tool calls fell 5.9%, from 5,515 to 5,192. The model made 1.27 tool calls per request with Pi's prompt versus 1.17 with compact-both. Those counts are consistent with more batching and fewer actions. They do not isolate a particular instruction.

| Runtime | System prompt | Verified | Observed USD | USD per verified repair | Median worker time | Model requests |
|---|---|---:|---:|---:|---:|---:|
| Pi | Pi | 85/108 | 1.6604 | 0.01953 | 89.0 s | 2,058 |
| Pi | compact-both | 82/108 | ≥1.7077 | ≥0.02083 | 108.4 s | 2,358 |
| FreeHand | Pi | 86/108 | 1.7042 | 0.01982 | 90.2 s | 2,043 |
| FreeHand | compact-both | 84/108 | 1.8270 | 0.02175 | 93.8 s | 2,348 |

Median worker time includes checkout, cleanup and patch collection, excluding grading. The cost estimates use the local Fireworks token rates. One request in Pi with compact-both has unknown usage, so that row uses the observed lower bound.

### Does the prompt explain the earlier gap?

Changing compact-both to Pi's prompt reduced observed cost per verified repair by **8.9% on FreeHand** (95% interval 1.2–16.0% cheaper) and **6.2% on Pi** (16.0% cheaper to 3.4% dearer). With Pi's prompt fixed, switching FreeHand to Pi reduced cost per repair by 1.4% (10.4% cheaper to 8.2% dearer). With compact-both fixed, the observed saving was 4.2% (15.0% cheaper to 9.1% dearer). The interaction estimate was +2.9% (−8.8% to +13.9%). No clear evidence here that the prompt works differently by runtime.

The earlier 18.9% native gap cannot be assigned entirely to the prompt. The earlier comparison also varied Bash schemas, native environment messages and request options. This run standardized them together. The cleanest next test would vary only the command description requirement on FreeHand.

### Sensitivity and correctness

Pooling both runtimes is an exploratory summary. Pi's prompt passed 171/216 versus 166/216 for compact-both. The net difference came from only four issues, Django 11400, 12325 and 13837 and pytest 7205. All four favored Pi's prompt, giving a two-sided exact sign-test p of 0.125 across non-tied issues. This is weak evidence for improved correctness.

The pooled observed saving per repair was 7.6% (95% interval 0.7–14.4% cheaper). Dropping all 12 attempts for Sphinx 9229, the issue with incomplete usage, gave a 6.3% saving (13.3% cheaper to 0.5% dearer). The request reduction held at 12.6% (8.0–17.3% fewer). Cost estimates are more sensitive to individual issues than request counts. All intervals are descriptive, unadjusted percentile intervals over 20,000 paired issue resamples. Lower and upper cost scenarios address missing usage separately from sampling uncertainty.

### Execution record

Pi 1.10.0 and FreeHand 0.1.3 ran four workers concurrently. Each of the 72 distinct first-request hashes appeared six times, once per runtime and repetition for a given issue and prompt. The 36 task hashes and two system messages matched the assignment. The initial local capture caught line-ending differences in 19 issues. All paired trials use normalized LF. The initial batch and one-command smoke checks were excluded.

Three 900-second timeouts count as failures. Of 8,807 provider requests, 8,806 were metered. The Pi transcript recovered the first 31 calls of the Sphinx 9229 timeout, for $0.021834 in observed spend. The CSV leaves its full price blank and stores the recovered usage separately. The observed total is $6.8993 plus the missing call. Charging that call an extreme $0.38769 (a whole 1,048,576-token uncached input plus 384,000 output tokens) raises the Pi-runtime prompt saving to 23.6% and leaves the FreeHand result unchanged. That scenario is a stress test, not a billing estimate.

Podman cleanup exceeded 30 seconds on three attempts, and an interruption left four more incomplete. These seven were archived and rerun. Cleanup time was extended to 180 seconds without changing the model budget. Recorded costs outside the 432 cells include $0.06113 from cleanup interruptions, $0.01145 from one interrupted worker with a saved bill, $0.03609 from initial setup trials and $0.00120 from smoke checks. Three interrupted workers did not finish writing usage records. The total experiment bill remains unknown.

The shared runtime changed on disk during the run. The controller had already imported the version from Git revision `fb8804a5`. Resumption and audit used a separate matching snapshot. The manifest records hashes. The local raw run is under `/private/tmp/prompt-cross-1218/paired`. To reproduce the pooled comparisons from the CSV run `/bin/bash -c 'python3 -B benchmarks/harness/cross_effects.py docs/harness-samples/prompt-cross.csv'`. The [cell statistics](../benchmarks/harness/cross_stats.py) and [audit and export](../benchmarks/harness/cross_report.py) use the saved trial folders. Eight focused tests passed. Header transformation took 2.66 µs per request in the best of five batches of 10,000, excluding network and serialization.

## Design recorded before running

Cross the minimal Pi and FreeHand runtimes with the captured Pi system text and FreeHand compact-both system text. The primary metric is total estimated spend divided by verified repairs, including the cost of unsuccessful attempts. Compare prompts within each runtime, then compare runtimes under each prompt. Report the ratio of prompt cost ratios to see whether the prompt effect depends on runtime. Also compare pass rates, time, model requests, tools and tokens. Resample whole issues with replacement, keeping the three repetitions and all four cells together.

Run 36 issues three times per cell, interleaved by issue blocks, on Fireworks DeepSeek 1214 Standard high with a 900-second limit. Both runtimes use the same Bash tool schema with a single command argument. The relay uses the same user message without the host's environment prefix, sets both prompts' working directory to /testbed and standardizes API options. Keep the native runtime's later history and observation formatting. This measures a prompt swap under common conditions. The controls differ from the earlier native runs.

## Guard review

1. Reject missing or ambiguous identity, usage, prompt, schema or task evidence. Report unpriced timeouts separately.
2. Reject a second system message, drift after the first request and unexpected tools even on a passing patch.
3. Exercise both real clients with a capture endpoint and all four combinations with live Bash before launch. The historical grader runs separately.
4. Bind dataset, historical code, clients, templates, schema and schedule to a manifest. Record hashes at the outbound request boundary.
5. Keep per-attempt patches, raw metrics, status, grading and request evidence. Do not silently replay a partial folder.
6. Keep smoke checks separate and label infrastructure failures and exclusions.
7. Test a changed prompt, extra tool, wrong effort and missing observation data. Measure request transformation overhead.
8. Correct mismatches at the request boundary. Do not relax the historical grading rules.
