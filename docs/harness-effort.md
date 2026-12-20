# DeepSeek 1214 in FreeHand at low, high and max effort

16 December 2026 · [Harness guide](harness-tuning.md) · [Historical dsdig tasks](harness-history.md) · [Reproduction](../benchmarks/harness/README.md#interleaved-deepseek-1214-efforts-and-deadlines)

**Use high effort and keep the eight-minute limit for these repairs.** On both routes, high cut worker time per verified fix by about a third compared with max. It cut modeled costs by 34–36%. Only one of 360 attempts produced a verified fix after eight minutes, and that worker used Standard max.

- **Interactive work** — Ultrafast high delivered 45 verified fixes by two minutes and 47 by four minutes. It matched max's final count for 5.4 cents less per verified fix.
- **Background work** — Standard high delivered 51 verified fixes at 3.9 cents each. Standard low cost 3.0 cents and finished faster, with 47 verified fixes. I’d use low when throughput or token spend matters most and an independent grader can reject bad patches.
- **Confidence** — The speed and cost differences between high and max were consistent. With 20 issues, several more or fewer passes remain plausible. The highest observed pass count does not establish a quality winner.

![Six worker settings sorted by worker seconds per fix with counts by deadline and a cost versus time scatter plot](harness-samples/effort.png)

## What the extra seven minutes bought

| Route | Effort | By 2 min | By 4 min | By 8 min | By 15 min | USD per fix | Worker seconds per fix |
|---|---|---:|---:|---:|---:|---:|---:|
| Ultrafast | Low | 44 | 44 | 44 | 44 | $0.0777 | 58.3 |
| Ultrafast | High | 45 | 47 | 47 | 47 | $0.0938 | 70.6 |
| Ultrafast | Max | 39 | 47 | 47 | 47 | $0.1474 | 107.1 |
| Standard | Low | 35 | 47 | 47 | 47 | $0.0298 | 122.9 |
| Standard | High | 32 | 44 | 51 | 51 | $0.0389 | 168.1 |
| Standard | Max | 21 | 37 | 46 | 47 | $0.0590 | 253.8 |

Each count is out of 60 independent attempts. Seconds and dollars per verified fix divide **all attempts’ totals by passes**, including time and reported costs for failed work. The rates describe queue throughput. A single Standard high attempt took a median of 108 seconds and a single Ultrafast high attempt took 45 seconds.

Three attempts ran beyond eight minutes, all on Standard max. The split-grid repair passed at 665.5 seconds. The spec-rows and fused-grid repairs failed at 487.3 and 691.0 seconds. Together they consumed 404 additional worker seconds past eight minutes. All Ultrafast attempts finished within four minutes. Cutting Standard high from eight minutes to four would have missed seven verified submissions.

The [previous Standard batch](harness-history.md#deepseek-1214-standard-versus-ultrafast) had 41 passes and 12 timeouts at eight minutes. This time Standard max already had 46 passes at eight minutes and finished with 47. **Only one of the six additional passes is attributable to finishing after the original deadline.** These were fresh samples. The previous Standard-only batch recorded 124 request errors. This interleaved batch had one interrupted stream across all six settings. Service conditions and the mix of concurrent requests changed.

## What lower effort changed

| Route | Effort | Tool calls | Input tokens | Cached | Output tokens | Reasoning within output | Model seconds | Tool seconds |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Ultrafast | Low | 16.8 | 586,806 | 88.6% | 18,674 | 12,802 | 34.2 | 7.8 |
| Ultrafast | High | 19.0 | 839,122 | 90.7% | 25,609 | 18,685 | 45.2 | 9.3 |
| Ultrafast | Max | 28.7 | 1,573,514 | 93.0% | 42,127 | 32,405 | 70.7 | 12.4 |
| Standard | Low | 17.3 | 589,619 | 87.8% | 18,255 | 12,145 | 87.2 | 8.4 |
| Standard | High | 21.1 | 955,608 | 90.4% | 27,808 | 19,953 | 128.3 | 13.8 |
| Standard | Max | 26.7 | 1,608,287 | 92.7% | 40,285 | 30,917 | 187.2 | 10.8 |

Values are averages per attempt except cached share, which divides total cached tokens by total input. Input includes repeated context. Reasoning tokens count once in output. Model seconds include the wait for the first output and response streaming. Tool seconds sum timed tool calls.

High reduced reasoning tokens by 42% on Ultrafast and 35% on Standard relative to max. It also reduced tool calls and repeated context. Low cut reasoning by about 61% on both routes. A higher cache percentage on max still left more uncached input per attempt.

At high effort, Ultrafast averaged 0.65 seconds to first output per successful request and Standard averaged 1.33 seconds. Dividing output tokens by summed streaming time after first output gave 767 and 269 tokens per second respectively. These are rates per active response. Across 24 shared slots, the whole batch delivered 10.37 million reported output tokens in 1,761 seconds from first launch to last exit. That averages 5,885 output tokens per second across both routes, including tool time.

## How much confidence to put in the differences

The paired analysis keeps the three repetitions together for each of the 20 issues. Each interval below comes from 10,000 resamples of whole issues with replacement, using seed 9105. They describe task variation on this sample. Comparisons are exploratory with no multiple-comparison correction.

| High compared with max | Ultrafast | Standard |
|---|---:|---:|
| Difference in pass rate, 95% interval | 0 pp (−8.3 to +10.0) | +6.7 pp (−1.7 to +15.0) |
| Issues with more / fewer / equal passes | 2 / 3 / 15 | 6 / 2 / 12 |
| Issues with faster median time | 20/20 | 18/20 |
| Estimated cost savings per fix, 95% interval | 36% (26–47%) | 34% (26–41%) |
| Worker time saved per fix, 95% interval | 34% (24–44%) | 34% (24–42%) |

Standard high passed at least once on 19 issues and all three times on 14. Ultrafast high passed at least once on 18 and all three times on 13. No setting solved fused-grid. At high effort, Standard saved 59% per verified fix relative to Ultrafast and took 2.38 times as many worker seconds. The Standard minus Ultrafast pass-rate interval spans −3.3 to +16.7 percentage points.

## Reproduction and verification

The [runner](../benchmarks/harness/effort_run.py) used FreeHand 0.1.3, the same short direct-read instruction, status updates enabled and one Bash tool. It used the Fireworks model `accounts/fireworks/models/deepseek-v4p1-flash-1214` and router `accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast`. Six connectivity probes confirmed both routes accepted lower effort. [DeepSeek documents medium as mapping to high](https://api-docs.deepseek.com/guides/thinking_mode/), so the benchmark used low, high and max. Every recorded request carried the specified effort and thinking enabled. The traces establish the requested setting. Only Fireworks can confirm the internal mapping.

Each of three repetitions shuffled the 20 issues, then shuffled the six configurations within each issue using seed 9104. Workers used fresh copies of the pre-fix Python package. They could see three smoke tests. The external grader ran those and a selection from 79 historical regressions in clean sandboxes. Calibration reproduced all 20 bugs and all 79 methods passed on the historical fixes. All 360 workers finished before 900 seconds and passed the smoke tests. The independent regressions rejected 77 submissions, leaving 283 passes. The deadline columns use worker exit time for submissions that passed both suites. Earlier deadlines are retrospective. The grader never inspects unfinished patches or provides feedback to workers.

The audit checks source and runtime fingerprints, route and effort on every request, sandbox launches, usage, clock gaps and test coverage. Only completed, graded attempts enter the export. A missing row, wrong effort, unverified verdict, missing usage on a successful response or inconsistent price stops reporting. [Offline tests](../benchmarks/harness/test_effort.py) include duplicates, mismatched calibration, incorrect usage, invalid grades, deadline boundaries and extreme delays. These checks do not change worker time. Loading and validating the 360-row export took about 4 ms. A second pass recomputed usage and pricing directly from all 6,942 request records. Of those, 6,941 returned usage. One Standard max stream in trial 42 was interrupted and retried.

[Fireworks list prices](https://docs.fireworks.ai/serverless/pricing) in USD per million fresh input, cached input and output tokens were $0.15 / $0.003 / $0.60 for Standard and $0.375 / $0.0075 / $1.50 for Ultrafast. Reported usage totals **$20.90** for the 360 trials. The interrupted stream, probes, unrelated account activity and any discounts are outside this estimate.

[Manifest](harness-samples/effort-manifest.json) · [Attempt data](harness-samples/effort.csv) · [Summary](harness-samples/effort-summary.csv) · [Per issue](harness-samples/effort-tasks.csv) · [Paired comparisons](harness-samples/effort-contrasts.csv) · [Analysis script](../benchmarks/harness/effort_report.py)
