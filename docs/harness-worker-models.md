# GPT-6 Luna and GLM-5.3-Flash in FreeHand

16 December 2026 · [Harness guide](harness-tuning.md) · [Earlier Astra and DeepSeek study](harness-worker-tuning.md) · [Reproduction](../benchmarks/harness/README.md#gpt-6-luna-and-glm-53-flash)

**GPT-6 Luna had the lowest modeled cost per verified fix.** For work with a strong independent grader, I’d start Luna at medium effort with the coding prompt. Its baseline passed 44/45 at $0.000830 per solve. For a latency-sensitive queue, the earlier DeepSeek 1214 Ultrafast baseline finished in 7.11 worker seconds per solve with 45/45 passes. Luna took 23.66 seconds. GLM did not beat Luna on any of pass count, worker time or modeled cost at baseline on the 15 evaluation problems.

The two added models contributed **1,440 scored attempts**. Across both samples Luna passed 650/720 and GLM passed 633/720. Those totals mix settings and task difficulties. The comparisons below keep them separate. No installed defaults changed.

![Four models ordered by baseline cost, with passes and worker time per solve](harness-samples/worker-models.png)

[Full four-model summary](harness-samples/worker-models.csv) · [Chart and table code](../benchmarks/harness/model_comparison.py) · [Rate card](harness-costs.md#rate-card-and-calculation)

## Results on the 15 evaluation problems

Every row represents three attempts per problem. The fourth column counts problems solved on all three attempts. The combined setting was chosen on the development sample before these runs. Treat the other setting comparisons as exploratory.

| Model | Setting | Passed / 45 | All three / 15 | Est. USD/solve | Worker s/solve | Median s | Calls | Output tokens |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Luna | Baseline | 44 | 14 | 0.000830 | 23.66 | 20.92 | 3.42 | 989 |
| Luna | Batch tools | 40 | 12 | 0.000714 | 19.18 | 14.72 | 2.62 | 736 |
| Luna | Status off | 43 | 13 | 0.000834 | 24.20 | 23.26 | 3.29 | 1,017 |
| Luna | Low effort | 41 | 11 | 0.000722 | 19.66 | 17.32 | 2.98 | 755 |
| Luna | Brief answer | 42 | 12 | 0.000746 | 20.48 | 17.65 | 2.82 | 821 |
| Luna | **Batch tools + status off** | **43** | **14** | **0.000719** | **20.58** | 17.30 | 2.84 | 852 |
| GLM | Baseline | 41 | 12 | 0.003323 | 28.49 | 22.60 | 6.87 | 3,278 |
| GLM | Batch tools | 37 | 10 | 0.003319 | 28.56 | 20.02 | 5.27 | 3,173 |
| GLM | Status off | 33 | 8 | 0.004611 | 39.90 | 26.37 | 8.29 | 3,608 |
| GLM | Low effort | 36 | 8 | 0.003506 | 30.60 | 15.02 | 7.00 | 2,741 |
| GLM | Brief answer | 42 | 12 | 0.003068 | 25.50 | 20.07 | 7.04 | 2,991 |
| GLM | **Batch tools + status off** | **39** | **9** | **0.003687** | **31.10** | 21.63 | 6.56 | 3,662 |

**Luna’s trade-off.** Batching with status off cut modeled cost per solve by 13.4% and worker seconds per solve by 13.0%, with one fewer pass. Both baseline and combination solved the same 14 problems on all three attempts. All three misses across those two arms came from `session-blocks`. The combination cost less on 13/15 problems and finished sooner on 10/15 by three-run totals. The [paired bootstrap](harness-worker-tuning.md#design-and-verification) gives descriptive 95% savings intervals of 4.5–21.3% for cost and 2.6–22.4% for time. Fifteen problems cannot establish general accuracy parity.

**Keep independent verification.** Across both new models’ 540 evaluation attempts, 56 submissions passed public tests and failed hidden checks. Three more were invalid. Every valid submission passed the public tests. The earlier Astra and DeepSeek evaluation arms all passed, so the two new models expose a quality difference those earlier trials could not measure.

[Luna data](harness-samples/tune-luna-new.csv) · [Luna manifest](harness-samples/tune-luna-new-manifest.json) · [GLM data](harness-samples/tune-glm-new.csv) · [GLM manifest](harness-samples/tune-glm-new-manifest.json)

## dsdig Python sample

**All four FreeHand baselines passed all 48 attempts between them.** DeepSeek took the least time on each of the four tasks when averaged over three runs. Luna had the lowest estimated API cost per solve. The sample was too easy to distinguish correctness. GLM averaged 16.07 seconds here, faster than Luna's 20.17 seconds, reversing their order on the 15 evaluation problems.

![FreeHand baseline cost and time on four dsdig Python tasks](harness-samples/worker-dsdig.png)

| Model and effort | Passed | USD per solve | Seconds per solve | Tools per attempt | Output tokens per attempt | Of which reasoning |
|---|---:|---:|---:|---:|---:|---:|
| GPT-6 Luna medium | 12/12 | 0.000843 | 20.17 | 3.08 | 863 | 67 |
| GLM-5.3-Flash high | 12/12 | 0.002099 | 16.07 | 4.08 | 2,111 | 763 |
| DeepSeek 1214 Ultrafast max | 12/12 | 0.009043 | 6.21 | 3.25 | 4,002 | 2,426 |
| Astra 6.3 medium | 12/12 | 0.056410 | 23.74 | 2.00 | 749 | 18 |

These are **Python code repairs on numeric traces** from eight synthetic charts in dsdig's December matched-48 study. Workers handled logarithmic capacitance interpolation, gate-charge domain coverage, maximum error between transfer curves and body-diode normalization. The inputs come from archived Astra and Fable runs with Python available. The exercises measure agreement between those traces and correct handling of edge cases. They provide no evidence about the workers' ability to read images or recover physical measurements.

Each task exposed one chart and held back another along with boundary tests. The original dsdig scorer supplied the expected numeric results. Each model ran four workers concurrently with the other model batches, using a randomized task order in each of three repetitions. All 48 attempts passed independent replay. None had missing usage or rejected tool calls. The four tasks remain separate from the 45-task study. Costs use the same [pricing assumptions](#pricing).

[Audited summary](harness-samples/worker-dsdig.csv) · [Fixtures and reproduction](../benchmarks/harness/README.md#dsdig-python-sample)

## What ran

The Codex model catalog refreshed at 01:58 UTC listed `gpt-6-luna` and `gpt-5.6-luna`. I pinned the newer `gpt-6-luna` through the Codex Responses backend. Fireworks listed `accounts/fireworks/models/glm-5p3-flash` on its live inference endpoint. I used that standard serverless route. The configured local GB10 GLM endpoint refused the connection, so there is no local GLM result here.

The first 30 problems selected settings. Both models saw a baseline, status messages off, batch tools, brief answer and low effort. Each setting ran three times per task in randomized order within repetition. For each model, the [selection rule](harness-worker-tuning.md#design-and-verification) ranked changes by whether they maintained the baseline pass count, then by the product of cost and time ratios per solve. I froze the two highest-ranked changes for that model before launching its evaluation. All five settings and their selected combination then ran three times per problem on the other 15 problems. Smoke tests are excluded. The latter problems were held out for these two models and had already been used with Astra and DeepSeek.

| Model | Baseline prompt | Baseline effort | Concurrent slots |
|---|---|---|---:|
| GPT-6 Luna | Same [coding instructions](../benchmarks/harness/astra-coding.md) as Astra | Medium | 10 |
| GLM-5.3-Flash | Same [direct-read guidance](../freehand/worker-prompts.json) as DeepSeek | High | 16 |

Both models used the same FreeHand 0.1.3 tool, project sandbox, public tests and independent hidden grader. Luna uses its ordinary Responses instructions. The installed leading developer message patch is specific to Astra. FreeHand rejected medium effort for GLM and its normal serializer omitted effort for the Fireworks slug. The benchmark supplies high or low explicitly through `request_extra`, leaving thinking enabled. The [auditor](../benchmarks/harness/tune_audit.py) checks the transmitted request fields. That confirms the request, without assuming the server implements each level identically across models. The launcher changes affect the benchmark only.

The comparison uses wall time from worker launch to exit, including tools and retries. The numerator for cost and worker time per solve includes all attempts. Median time, calls and output tokens are per attempt. Reported reasoning is included once in output. The [original study](harness-worker-tuning.md) used 10 slots for Astra and six for DeepSeek. The four models ran in separate batches with some overlap and different provider load. Timing comparisons across models are descriptive.

## Pricing

The [OpenAI standard rates](https://developers.openai.com/api/docs/pricing) for GPT-6 Luna were $0.10 per million ordinary input tokens, $0.01 for reads, $0.125 for 30-minute writes and $0.50 for output. These model the API equivalent of subscription traffic. [Fireworks standard serverless rates](https://docs.fireworks.ai/serverless/pricing) for GLM-5.3-Flash were $0.15 for ordinary input, $0.03 for reads and $0.50 for output per million. Prices are estimates from the individual benchmark responses. Shared-account subtotals cannot establish an individual worker's bill.

The scored runs totaled an estimated $0.41297 for Luna and $1.37858 for GLM. The Fireworks account is shared. Repeated [rated cost queries](https://docs.fireworks.ai/api-reference/query-usage-costs) for the GLM development window from 02:02:56 to 02:10:24 UTC returned changing subtotals and incomplete attribution. No such subtotal is treated as the benchmark charge.

## Development results

Every development submission passed its public test. Independent hidden checks caught 53 Luna failures and 45 GLM failures across 450 attempts per model. The public tests are intentionally narrow. Some are regression checks that already pass in the starter, so a green public run alone is a poor acceptance rule for an automated worker.

| Model | Setting | Passed / 90 | Estimated USD per solve | Seconds per solve | Tool calls | Output tokens |
|---|---|---:|---:|---:|---:|---:|
| Luna | Baseline | 79 | 0.000573 | 15.38 | 3.13 | 499 |
| Luna | Batch tools | 82 | 0.000531 | 13.64 | 2.97 | 467 |
| Luna | Status off | 83 | 0.000520 | 14.79 | 3.07 | 508 |
| Luna | Brief answer | 79 | 0.000570 | 15.11 | 3.23 | 482 |
| Luna | Low effort | 74 | 0.000583 | 15.49 | 3.09 | 463 |
| GLM | Baseline | 80 | 0.001727 | 18.48 | 4.56 | 1,452 |
| GLM | Batch tools | 83 | 0.001377 | 15.38 | 3.68 | 1,329 |
| GLM | Status off | 86 | 0.001424 | 16.93 | 4.78 | 1,337 |
| GLM | Brief answer | 77 | 0.001372 | 15.53 | 4.48 | 1,131 |
| GLM | Low effort | 79 | 0.001113 | 14.57 | 4.06 | 792 |

The selection rule chose batching plus status off for both models. GLM at low effort had the lowest cost per verified task in development, but one fewer pass than baseline. Luna at low effort lost five passes. The two samples remain separate so that the evaluation can show whether the development choices transfer.

[Luna data](harness-samples/tune-luna-original.csv) · [Luna manifest](harness-samples/tune-luna-original-manifest.json) · [GLM data](harness-samples/tune-glm-original.csv) · [GLM manifest](harness-samples/tune-glm-original-manifest.json)

## GLM failure and latency checks

The selected combination passed 39/45 held-out attempts. The baseline passed 41/45. With batching and status off, GLM used fewer calls on average, but cost 10.9% more and took 9.2% more worker time per solve. Both paired task intervals include improvement and regression. Brief answers scored 42/45 with lower cost and worker time, an exploratory result after seeing the evaluation scores.

Among all 270 GLM evaluation attempts, 39 passed the public test and failed the hidden checks. Three more changed the protected test file. The grader rejected those before testing. Two used batching and one used batching plus status off. Each retains its time and tokens and earns no pass. The grader intentionally requires the original test file even if a worker only adds cases.

Low effort produced a 15.02-second median but took 30.60 worker seconds per solve. One successful UTF-16 editing attempt needed 29 model requests, 28 tool calls and 121.8 seconds. Removing the entire UTF-16 problem from every arm changes low effort to 25.54 seconds and $0.002513 per solve, against 25.72 seconds and $0.002956 for baseline. Even then low effort passed only 33/42 attempts against 38/42 for baseline. The primary table keeps all problems.

## Measurement checks

The audit compares each stored request with the planned model, effort, prompt, status-note behavior and actual tool events. It replays public and hidden grading from the submitted files. If a Bash timeout argument was outside the allowed range, FreeHand rejected it before execution. Such requests count as tool calls when the invalid argument, matching call ID, exact refusal and event sequence agree. A missing sandbox event on an ordinary command still fails the audit. The [offline tests](../benchmarks/harness/test_worker_routes.py) exercise the boundary, large positive and negative values and a mismatched rejection message. The tests take about 4 ms and run outside worker timing.

The first version of the metric reader assumes every transmission returns usage. The replay handles interrupted or rejected transmissions separately and retains the full wall time for a recovered run. Missing token use on failed transmissions remains unknown. The archived tables flag this as `incomplete_usage`. The development batch for Luna had seven rate limits and one HTTP 504. The audit verified the terminal responses and regraded those workers. It also checked a rejected 100,000-second timeout argument against the original trace.


During Luna evaluation, three sessions contained six more timeout arguments rejected before execution. Those sessions finished with passing submissions. Neither model had missing response usage on the evaluation set. The [combined summary](harness-samples/worker-models.csv) retains the counts of sessions with missing usage in development.

To check the comparison, the offline script verifies matching fixture hashes, exact planned rows, pricing and three repetitions of each task. It recomputes summaries from the archived CSVs. A missing row or inconsistent price raises an error and should be investigated before using the output. The summary rebuilt 42 rows from 2,745 attempts in 26 ms. Temporary copies with a missing result, empty results, a duplicated trial or a mismatched task were rejected. The original two models used an earlier runner revision. Their archived manifests preserve those hashes.
