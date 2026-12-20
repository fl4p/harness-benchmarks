# FreeHand workers on 20 historical dsdig fixes

16 December 2026 · [Harness guide](harness-tuning.md) · [Earlier worker study](harness-worker-models.md) · [Reproduction](../benchmarks/harness/README.md#historical-dsdig-repairs)

**The [360-trial effort follow-up](harness-effort.md) favors high effort and an eight-minute limit.** Use Ultrafast when someone is waiting and Standard for background work. That later study interleaved both routes. High reduced cost and time per verified fix by about a third compared with max.

The original comparison below used max effort for both DeepSeek routes. Standard saved an estimated 7.7 cents per verified fix and took 4.5 extra worker minutes. Ultrafast passed 49/60 attempts and Standard passed 41/60. Twelve Standard attempts hit the eight-minute limit. [See the matched comparison](#deepseek-1214-standard-versus-ultrafast).

![Passes by issue and route with a scatter plot of estimated API cost and worker seconds per verified fix](harness-samples/history-combined.png)

| Baseline | Passed | Issues solved at least once | All three passed | Median seconds per attempt | Seconds per verified fix | Estimated USD per verified fix |
|---|---:|---:|---:|---:|---:|---:|
| GPT-6 Luna medium | 16/60 | 9/20 | 2/20 | 41.4 | 175.8 | $0.0168 |
| GLM-5.3-Flash high | 36/60 | 16/20 | 8/20 | 148.0 | 316.7 | $0.0543 |
| DeepSeek 1214 Standard max | 41/60 | 17/20 | 9/20 | 177.9 | 346.9 | $0.0624 |
| DeepSeek 1214 Ultrafast max | 49/60 | 18/20 | 14/20 | 47.5 | 76.1 | $0.1391 |
| Astra 6.3 medium | 47/60 | 16/20 | 15/20 | 59.9 | 96.0 | $0.3082 |

Seconds and dollars per verified fix divide **all attempts' totals by the number of passes**. These ratios describe a queue of independent attempts. They do not predict how long it would take to solve every issue by retrying. No worker solved the fused-grid or spec-row cases. The benchmark tested standalone workers only.

**Smoke tests alone would have accepted 95 unsuccessful submissions.** All 284 workers that finished before the deadline passed the public smoke tests. Hidden tests rejected 94 patches and one patch broke test collection by introducing an invalid regular expression. Twelve Standard and four GLM attempts reached 480 seconds. GLM timed out twice each on minor-grid and fused-grid. The audit charges the full time and the cost of completed requests. The [original four routes](harness-samples/history.png) accounted for about $23.52 at the listed rates. The follow-up adds $2.56 in reported usage. Missing usage on failed or unfinished requests may understate these costs.

## DeepSeek 1214 Standard versus Ultrafast

I ran a separate Standard batch on the same 20 issues. [Fireworks lists](https://docs.fireworks.ai/serverless/pricing) 1214 Standard at $0.15 per million uncached input tokens, $0.003 per million cached input tokens and $0.60 per million output tokens. Each is 60% below Ultrafast. Fireworks lists no Spot price for checkpoint 1214.

**Standard cost 55.1% less per verified fix and used 4.56 times as many worker seconds.** Repricing Ultrafast's exact usage predicted $0.0556 per fix. The live Standard run came to $0.0624 per fix using reported tokens. The estimate excludes unreported usage on 50 HTTP 502s, 74 interrupted streams and 12 in-flight calls at timeout. Thirty-two trials had incomplete accounting. These are estimates at list rates. A shared account bill cannot establish each trial's charge.

| What the worker delivered | Standard | Ultrafast |
|---|---:|---:|
| Verified by 120 seconds | 15/60 | 44/60 |
| Verified by 240 seconds | 33/60 | 49/60 |
| Verified by 480 seconds | 41/60 | 49/60 |
| Timeouts | 12 | 0 |
| Total reported cost | $2.56 | $6.82 |
| Mean wait for first output per successful request | 1.49 s | 0.64 s |
| Output tokens per streaming second | 211 | 1,059 |

**Most of the difference in passes came from the deadline.** Among the 48 task and repetition pairs where Standard finished, it passed 41 and Ultrafast passed 42. On the other 12, Ultrafast passed seven. Standard timed out three times each on minor-grid and spec-rows, twice each on split-grid and fused-grid and once each on recovery and dashes. Those attempts accounted for $0.92 of the $2.56. The subset of finishers favors quicker work and cannot predict results with a longer deadline.

Standard took longer on the median attempt for all 20 issues. Time in failed requests and the gaps before retries totaled 774 worker seconds, about 5% of Standard's 14,221 seconds. The third repetition had just one stream error and no 502s. Standard still took 355 seconds per verified fix versus 79 on Ultrafast. Streaming speed divides total reported output, including reasoning, by the summed duration from first output to completion of successful requests. It excludes failures and time to first output.

Resampling whole issues 10,000 times gave 95% intervals of 48–60% for savings and 4.02–5.36× for worker time. These intervals describe variation across issues and omit billing uncertainty and changes in service conditions. Standard passed more repetitions on one issue, fewer on six and tied on 13. The paired pass-rate difference was −13.3 points (bootstrap interval −26.7 to −1.7 points, two-sided exact sign test p = 0.125). The sign test counts only the direction on seven non-tied issues. This sample gives limited evidence about underlying model quality.

The runner selected the original Ultrafast assignments in order and used the same FreeHand build, direct-read prompt, max effort, 24 slots and eight-minute limit. The earlier batch shared slots across four models. The new batch ran only Standard, at a different time. Provider load, concurrent traffic, cache reuse and sampling can affect this comparison.

The audit checked the exact route, effort and prompt in each request. It matched the two manifests' task order, test and source fingerprints, runtime and shared code. The runner changed to select the Standard assignments. Missing or unmatched trials prevent a comparison. The tests cover altered inputs, a wrong route, missing repetitions, inconsistent usage flags and duplicate or missing first-token events. The offline comparison validated the Standard manifest and 60 rows in about 1.3 ms. Splitting request timings took about 0.03 ms per trial on the first 52 finished traces. It runs after worker exit and keeps incomplete usage flagged. No timing estimate can turn an unverified submission into a pass.

[Standard attempts](harness-samples/history-standard.csv) · [Manifest](harness-samples/history-standard-manifest.json) · [Five-route summary](harness-samples/history-combined-summary.csv) · [By issue](harness-samples/history-combined-tasks.csv) · [Pass-rate comparisons](harness-samples/history-combined-contrasts.csv) · [Cost and time ratios](harness-samples/history-route-ratios.csv)

## How much confidence to put in the original ranking

The unit of comparison is the issue. DeepSeek passed more repetitions than Astra on three, fewer on three and the same number on 14. The average pass-rate difference was +3.3 percentage points for DeepSeek. A paired bootstrap over 20 issues gave a 95% interval from −8.3 to +16.7 points. DeepSeek's median time was lower on 17 issues. Astra used the fewest tools, averaging 8.2 calls per attempt.

DeepSeek beat Luna on pass count on 16 issues and lost on one. Its advantage was 55 percentage points with a paired interval of +36.7 to +71.7 points. The [comparisons](harness-samples/history-contrasts.csv) use 10,000 resamples of whole issues and two-sided exact sign tests excluding ties. Results are exploratory, without multiple-comparison adjustment. The sample was selected for reproducibility and several related tasks share code.

All sleep-interrupted assignments were in the first repetition. Looking only at repetitions two and three preserves the ranking. DeepSeek passed 34/40 at 74.9 seconds per fix, Astra 31/40 at 96.4 seconds, GLM 26/40 at 293.3 seconds and Luna 10/40 at 183.0 seconds.

## Where the time and tokens went

| Model | Calls to tools | Model seconds | Tool seconds | Input tokens | Cached share | Output tokens | Of which reasoning |
|---|---:|---:|---:|---:|---:|---:|---:|
| Luna | 12.3 | 43.9 | 2.7 | 191,072 | 90.0% | 1,673 | 162 |
| GLM | 26.4 | 182.3 | 5.7 | 598,029 | 93.5% | 20,032 | 13,530 |
| DeepSeek Standard | 26.3 | 226.6 | 6.0 | 1,411,560 | 92.6% | 38,318 | 29,633 |
| DeepSeek Ultrafast | 27.5 | 55.5 | 6.3 | 1,739,077 | 94.2% | 42,356 | 32,224 |
| Astra | 8.2 | 71.9 | 3.0 | 91,745 | 84.8% | 2,471 | 347 |

Values are per attempt except the cached share, which divides total cached input by total input. Input includes repeated context on successive model calls. Model time includes the wait for the first output and response streaming. It excludes the unfinished request on each timeout. All tool attempts count, including a rejected Luna timeout argument and malformed DeepSeek JSON. DeepSeek Ultrafast had the highest reuse percentage and still sent roughly 101,000 uncached input tokens per attempt. Its tool calls took about a tenth of elapsed time. The larger opportunity for a prompt experiment is to reduce repeated context and output while holding the pass rate steady.

## When a command fails but the worker reports success

The worker instructions named the dsdig virtual environment's Python executable. The shell also had `python3`, but bare `python` was unavailable. I held that setup constant throughout the run.

Luna encountered `python: command not found` in 20/60 runs. Five still passed. Nine Luna submissions contained no production edits. In five of those, the worker acknowledged it had not finished. In the other four it claimed an update after a failed `python` edit. Three of the four Bash calls ended with exit code zero because a later command succeeded. The fourth ended with exit code three. The private logs identify trials 25, 89, 125 and 155. Their [attempt rows](harness-samples/history.csv) record the missing command, unchanged source and failing regressions.

Making the project interpreter available as `python` inside the worker environment and checking for a real diff before accepting a repair are worth testing. Even granting all four false success reports a pass would bring Luna to only 20/60. This sample cannot quantify the effect of changing the interpreter setup.

## What the tasks measure

Each worker received a short bug report and the **entire production Python package from the parent commit**, with 53–104 Python files. Workers had to locate the relevant code, edit it and check their work. Nine historical fixes touched multiple source files. Some prompts cover several related defects. No score depends on matching the author's patch.

I chose 20 different dsdig commits with local, reproducible regressions. [Issue descriptions and selectors](../benchmarks/harness/history_cases.py) cover table parsing, OCR, chart ownership, grid fitting, curve tracking and export. These are retrospective prompts written with knowledge of the historical fixes. Some give exact requirements, thresholds or API names. This is a sample from one codebase, and several tasks involve related code. The earlier [four numeric exercises](harness-worker-models.md#dsdig-python-sample) remain a separate sample.

Workers saw the pre-fix axis calibration test file. The supplied `./check` ran three existing smoke tests that passed before and after each fix. Workers could run additional checks. A separate grader ran the public checks and then the selected hidden regression methods from the fixing commit in separate clean copies. Passing required both sets. Cases with several bugs get one point only if all selected tests pass.

The study uses **79 hidden test methods** across 20 issues. On the unfixed snapshots 53 failed, with at least one failure on every issue. All 79 passed on the historical fixes. The hidden tests were written for the original project and selected independently of the worker patches. They cover particular behaviors, sometimes including exact diagnostic strings or a helper name. Passing this subset cannot establish full package compatibility.

## Execution

FreeHand 0.1.3 ran the baseline settings from the earlier study. Astra 6.3 and GPT-6 Luna used medium effort on the Codex subscription route. Both DeepSeek 1214 routes used max and GLM-5.3-Flash used high on Fireworks. The OpenAI workers used the coding prompt. The Fireworks workers used the short direct-read prompt. The model, provider, effort and prompt vary together, so results apply to these worker configurations.

In the original batch the runner shuffled all 80 task and model combinations within each of three repetitions using seed 9101. It queued them in that order with 24 shared slots. Repetitions could overlap in time. Each job had a fresh session and source copy and an eight-minute deadline. Worker Bash and grading ran offline under macOS sandbox profiles. The model client alone needed provider access. The dsdig virtual environment supplies dependencies. The grader inserts the snapshot first on the import path and checks the actual package location because that environment also contains an editable install.

The host slept during the initial run. The audit compares elapsed clock time with the monotonic timer that excludes sleep on this Mac. A gap over one second marks the attempt as interrupted regardless of grade. All 53 affected attempts had gaps of at least 5.5 seconds. The recovery batch used eight additional slots and the same assignments. The [interrupted records](harness-samples/history-interrupted.csv) preserve 31 completed workers and 22 timeouts separately. Their reported responses add an estimated $4.16 outside the scored sample. One interrupted worker had no reported usage. Concurrent provider traffic, retries, prefix caching and differing load during recovery can affect time and cost.

## Audit and limits

- **Inputs and calibration.** The runner reads committed Git objects, so local dsdig edits are excluded. It fingerprints the starter, fixed tree, test sources, runner, installed FreeHand code and Python environment. The full run manifest contains the parent and fix IDs. Reproduction requires the same Git objects and runtime.
- **Failures.** A skipped, missing or unevaluable regression cannot count as success. The audit rejects incomplete matrices, inconsistent grades and inconsistent prices. Each public and hidden test must match the calibrated method inventory. Altered test files or symlinked submissions are invalid. Candidate changes are taken only from production Python files.
- **Known failures.** The old code must reproduce the defect and the fixed code must clear it. Offline tests also exercise altered public files, symlinks, missing rows, duplicate rows, missing clock evidence, inconsistent grades, near-threshold interruptions and hour-scale clock gaps. The audit reads the private results afresh. A partial progress file cannot certify a completed batch.
- **Timing.** Worker time starts at client launch and stops at exit. It includes the worker's own tool calls and verification. Snapshot preparation, queue waits and external grading are outside that measurement. The initial calibration took 12.7 seconds for 20 pairs. The sleep check only changes which trials enter the comparison and leaves the original times and charges intact.
- **Costs.** These are [modeled API equivalents](harness-costs.md) from recorded responses. Output includes reported reasoning once. Account-level bills include unrelated activity. The study cannot attribute an actual invoice to a worker.

[Original run manifest](harness-samples/history-manifest.json) · [Attempt data](harness-samples/history.csv) · [Task results](harness-samples/history-tasks.csv) · [Summary](harness-samples/history-summary.csv) · [Paired comparisons](harness-samples/history-contrasts.csv)
