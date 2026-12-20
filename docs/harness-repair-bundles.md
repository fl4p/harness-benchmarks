# Can FreeHand finish repairs with fewer model requests?

18 December 2026 · [High attempts](harness-samples/bundle-high.csv) · [High manifest](harness-samples/bundle-high.json) · [Low attempts](harness-samples/bundle-low.csv) · [Low manifest](harness-samples/bundle-low.json) · [Reproduction](#reproduce-the-results)

**Keep the stock FreeHand prompt at both efforts.** Asking for multiple Bash calls in a reply consistently increased grouping. Asking for independent reads in one Bash command gave the largest initial saving, but the cost advantage disappeared on a fresh repeat. Use a specific grouped read when the commands are already known to be independent. The evidence does not justify adding a blanket reminder to every worker.

We tried two additions to [the stock repair brief](harness-repair-focus.md). **Multi** asks the worker to make separate Bash calls in a single model response. **Shell** asks it to put several reads into one Bash call. Both can save a round trip, but they changed what the worker did in different ways.

- **Multi at high effort was the primary test.** It reduced requests by 8.6% and estimated cost per verified repair by 7.6%. Both intervals include no improvement. It increased Bash calls by 14.7%.
- **Shell at low effort was the strongest secondary result.** It verified 41 of 52 repairs against 40 for stock. Estimated cost per pass fell 19.8% and time per pass fell 21.3%. At high effort the corresponding savings were smaller and uncertain.
- **The [16-issue repeat](#did-the-low-effort-saving-repeat) changed the decision.** Shell verified 14 repairs to stock’s 15 and cost 1.9% more per pass. A single Django issue accounted for 34 of the 35 requests saved.

![Stock versus Multi and Shell. The number of model requests fell in all four comparisons. Only the low-effort Shell cost interval excludes zero.](harness-samples/bundle.png)

## Results from 312 new attempts

Each row covers the same 52 issues once. The $4.895 estimate covers all six groups including failures. A recovery is a repair the modified brief passed and stock failed. A loss is the reverse.

| Effort | Brief | Verified | Recovered / lost vs stock | Est. spend | Cost per pass | Seconds per pass | Median seconds |
|---|---|---:|---:|---:|---:|---:|---:|
| High | Stock | 42/52 | — | $0.901 | 2.146¢ | 134.8 | 83.0 |
| High | Multi | 45/52 | 4 / 1 | $0.893 | 1.984¢ | 121.7 | 76.5 |
| High | Shell | 42/52 | 3 / 3 | $0.842 | 2.004¢ | 123.1 | 78.0 |
| Low | Stock | 40/52 | — | $0.822 | 2.054¢ | 128.3 | 81.3 |
| Low | Multi | 39/52 | 1 / 2 | $0.762 | 1.953¢ | 114.0 | 55.5 |
| Low | Shell | 41/52 | 1 / 0 | $0.676 | 1.649¢ | 100.9 | 70.4 |

Changes below compare each addition with stock at the same effort. Parentheses give paired 95% bootstrap intervals. The intervals are unadjusted for the several secondary comparisons. They measure variation across the selected issues and do not establish equal quality or predict performance on new repositories.

| Effort | Brief vs stock | Requests | Cost per pass | Seconds per pass |
|---|---|---:|---:|---:|
| High | Multi | −8.6% (−18.5% to +0.8%) | −7.6% (−25.3% to +11.3%) | −9.7% (−28.2% to +9.9%) |
| High | Shell | −2.0% (−12.3% to +8.8%) | −6.6% (−19.5% to +7.0%) | −8.7% (−22.6% to +6.7%) |
| Low | Multi | −14.6% (−23.9% to −3.4%) | −4.9% (−25.4% to +17.8%) | −11.1% (−29.1% to +8.4%) |
| Low | Shell | −12.0% (−21.7% to −1.9%) | −19.8% (−32.7% to −6.2%) | −21.3% (−34.3% to −8.0%) |

## Why twice as much grouping saved only 94 requests

At high effort, Multi increased the share of tool-using replies with several calls from **26.2% to 50.2%**. The increase was 24.0 percentage points (paired 95% interval +15.9 to +32.1). On 50 of 52 issues it grouped calls on the very first turn, compared with 31 for stock.

That changed how often the model waited for results. It also changed how much it asked Bash to do. Each attempt had one final response without tools. Every other response made at least one call. That gives the identity

```text
Model requests = final replies + Bash calls − calls beyond the first in each reply

Stock   52 + 1,320 − 277 = 1,095
Multi   52 + 1,514 − 565 = 1,001
Shell   52 + 1,209 − 188 = 1,073
```

Multi grouped 288 more calls behind a first call, but issued 194 more calls overall (+14.7%, interval +3.5% to +26.6%). The net saving was 94 requests. Multi used fewer requests on 30 of 52 issues. Average output per request rose from 718 to 779 tokens. Total output fell only 0.8% and uncached input fell 0.5%. The estimated bill for all 52 fell 1.0%.

The **7.6% reduction in cost per pass** depends mostly on the extra verified repairs. Multi recovered Django 11400 and 12325 and SymPy 14976 and 18211, and lost SymPy 17318. The pass rate difference was +5.8 percentage points (−1.9 to +13.5, exact paired p = 0.375). Cost per pass fell 4.5% on the original 36 and 13.7% on the additional 16. Omitting one repository at a time gave reductions of 3.5% to 9.4%. These are checks on sensitivity within a small sample.

Shell used 111 fewer Bash calls, but it also grouped 89 fewer calls behind a first call. Its 22-request reduction came with 10.2% less output and 12.9% less reasoning. It gained three repairs and lost three. Its cost per pass was 1.0% above Multi (−13.7% to +20.2%). The two approaches reached similar point estimates through different changes in model behavior.

## Why the low-effort result is worth following up

With low effort, Shell saved 150 Bash calls, 122 model requests, 343,562 uncached input tokens and 114,807 output tokens. It was cheaper on 34 of 52 issues and faster on 34. It recovered SymPy 18211 without losing a stock success. The gain of one verified repair is inconclusive (exact paired p = 1). The **17.7% drop in total spend** accounts for most of the cost-per-pass improvement.

The result held up under several descriptive checks.

- **Different issues.** Estimated cost per pass was 18.8% lower on the original 36 and 21.4% lower on the additional 16. Leaving out each repository in turn gave savings between 15.7% and 21.5%.
- **Expensive attempts.** Removing each issue in turn gave savings of 14.3% to 21.5%. Removing the three pairs with the largest combined spend together still gave a 12.8% saving. Those were Sphinx 9229 and 8638 and Django 15957. I computed these checks after inspecting the long runs.
- **Different denominator.** Requests per verified repair fell from 25.4 to 21.8 (−14.1%, paired interval −24.7% to −3.3%). That ratio includes the effect of the additional success. The primary request measure counts requests across all assigned issues.

Multi increased the share of multi-call turns by almost exactly the same amount at low effort as at high (+24.2 percentage points, interval +15.7 to +33.1). It used the fewest requests, 869, yet verified only 39 repairs. Its 4.9% estimated cost-per-pass saving became a 1.6% increase after omitting its three most expensive pairs.

### How far does the recommendation travel?

The low Shell estimate was 15.6% cheaper per pass than low Multi (−30.6% to +1.5%). The Shell saving versus stock was 13.1 percentage points larger at low than at high. An exploratory bootstrap pairing all four attempts on each issue gives an interval from 28.5 points larger to 3.0 points smaller. These comparisons leave room for chance. High and low ran at different times under shared load.

This result applies to a particular read-only instruction, model and repair sample. In a separate [Terminal-Bench experiment](harness-tbench-bench.md), broader guidance also covered edit-and-test sequences with rolling compaction enabled. On its harder six tasks the batched workers had the same success count and spent 20.8% more. These experiments used different workloads and instructions. They do not support a universal batching rule.

## Did the low-effort saving repeat?

**The saving per verified repair did not repeat.** After seeing the main results, I ran 32 more workers on the 16 additional issues with new paired Stock and Shell attempts. The [repeat runner](../benchmarks/harness/bundle_repeat.py) used a new seeded issue shuffle. Each brief ran first on eight issues, with the opposite brief in the second sweep. This panel has eight SymPy issues, six Sphinx issues, one Django issue and one pytest issue. These are familiar issues, so they contribute no new independent tasks. The first row below is already included in the main panel.

| Same 16 low-effort issues, stock → Shell | Requests | Estimated spend | Verified | Cost per pass | Seconds per pass |
|---|---:|---:|---:|---:|---:|
| Original attempts | 309 → 283 | $0.250 → $0.212 | 13 → 14 | 1.925¢ → 1.513¢ | 121.0 → 96.5 |
| New attempts | 310 → 275 | $0.217 → $0.207 | 15 → 14 | 1.449¢ → 1.477¢ | 83.7 → 79.7 |

Shell failed the same two issues both times, SymPy 14976 and Sphinx 9602. Stock solved two more issues the second time. That moved Shell’s relative cost per pass from −21.4% to +1.9%. The repeat interval spans −22.3% to +41.8%. Time per pass changed by −4.8% (−25.1% to +31.6%). Regrading both submissions for SymPy 14976 reproduced their verdicts and test counts.

![Cost difference on each of the 16 issues across both rounds. Each dot is the cost of the Shell attempt minus the stock attempt.](harness-samples/bundle-repeat.png)

Shell cost less on ten issues in the first round and nine in the repeat, with only five in common. The repeat used 11.3% fewer requests overall (−28.5% to +10.4%). **Django 15957 accounted for 34 of the 35 requests saved** and 133 of the 140 client seconds saved. That issue alone saved 2.53¢, more than the total saving of 1.06¢.

On the other 15 pairs, stock and Shell used 247 and 246 requests respectively. Excluding Django 15957 changes the repeat’s **total spend** from 4.9% lower to 9.0% higher. The primary result retains every issue.

The follow-up cost an estimated $0.424, bringing total spend for the 344 benchmark workers to **$5.319**. [Repeat attempts](harness-samples/bundle-repeat.csv) · [Manifest](harness-samples/bundle-repeat.json) · [Paired replay](../benchmarks/harness/bundle_followup.py)

### Why fewer input tokens still cost more per repair

In the repeat, Shell used **22.1% fewer input tokens per verified repair**, yet **9.9% more uncached input**. Uncached input costs 50 times as much as cached input at the rates used here. That difference outweighed the savings on cached input and output.

| Repeat, per verified repair | Stock | Shell |
|---|---:|---:|
| Total input tokens | 445,838 | 347,336 |
| Uncached input tokens | 46,407 | 51,017 |
| Output tokens | 10,555 | 10,382 |
| Cost of uncached input | 0.6961¢ | 0.7653¢ |
| Cost of cached input | 0.1198¢ | 0.0889¢ |
| Cost of output | 0.6333¢ | 0.6229¢ |

For each brief, sum `input`, `input − cached` and `output` over all 16 [repeat attempts](harness-samples/bundle-repeat.csv), including failures, then divide by the number verified. The provider reported zero cached tokens after the first turn on six stock requests and 15 Shell requests. Each request retained all previous messages. FreeHand's trace field `key` identifies the message list. The [cache follow-up](harness-repair-cache.md) explains how the relay handled session routing.

**The price difference was small enough for one request to matter.** Moving 26,514 Shell input tokens from uncached to cached pricing across the entire repeat would erase it. On SymPy 18211, Shell’s 19th request alone had 30,669 input tokens and zero reported cached tokens. The private trace shows that the preceding request had 30,332 input tokens, of which 30,040 were cached. This calculation illustrates sensitivity. The logs cannot tell us why the cache read was zero or guarantee how many tokens could have been reused.

### How much did stock vary on its own?

I matched the 52 stock attempts at each effort to the same issues in the [earlier high](harness-samples/focus-high.csv) and [earlier low](harness-samples/focus-low.csv) panels. The model, effort and system prompt matched. The task text matched after normalizing the temporary working directory. The schedule and run window changed.

| Stock, earlier → current | Verified | Estimated spend | Change in spend | Change in cost per pass |
|---|---:|---:|---:|---:|
| High | 44 → 42 | $0.904 → $0.901 | −0.3% | +4.4% |
| Low | 41 → 40 | $0.658 → $0.822 | +24.9% | +28.0% |

At low effort, Sphinx accounted for 12.42¢ of the 16.39¢ increase. Across all four repositories, extra uncached input cost 10.40¢, extra cached input 1.22¢ and extra output 4.77¢. These two observations of stock cannot separate changes in provider conditions from variation in worker decisions. All comparisons of instructions above use stock from the same panel.

## Where the calls went

The increase in multiple calls per reply persisted beyond the opening. Excluding the first tool-using reply, high-effort workers grouped calls on 24.4% of stock turns and 47.5% of Multi turns. Most of the extra grouping happened after the opening.

The command indicator below is approximate. At low effort the fraction of Bash calls flagged as containing multiple reads rose from 30.8% to 33.7% with Shell, but the absolute count fell from 356 to 338. The data show fewer calls and less output. They cannot establish how much work was combined versus omitted.

| Effort | Brief | Model requests | Requests per pass | Bash calls | Multi-call turns | Multi-call openings | Calls with several read commands¹ | Unclassified calls |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| High | Stock | 1,095 | 26.1 | 1,320 | 273/1043 | 31/52 | 407 (30.8%) | 277 |
| High | Multi | 1,001 | 22.2 | 1,514 | 476/949 | 50/52 | 417 (27.5%) | 319 |
| High | Shell | 1,073 | 25.5 | 1,209 | 187/1021 | 20/52 | 428 (35.4%) | 278 |
| Low | Stock | 1,017 | 25.4 | 1,154 | 182/965 | 23/52 | 356 (30.8%) | 256 |
| Low | Multi | 869 | 22.3 | 1,197 | 352/817 | 43/52 | 327 (27.3%) | 237 |
| Low | Shell | 895 | 21.8 | 1,004 | 151/843 | 21/52 | 338 (33.7%) | 244 |

¹ The indicator uses a fixed list of command names and includes unclassified calls in the denominator. The next table reports token counts and the measured components of worker time.

| Effort | Brief | Uncached input | Output | Reasoning | Model seconds | Gap seconds |
|---|---|---:|---:|---:|---:|---:|
| High | Stock | 2,272,643 | 785,763 | 574,534 | 3,730 | 1,882 |
| High | Multi | 2,260,469 | 779,394 | 549,475 | 3,622 | 1,812 |
| High | Shell | 2,237,822 | 705,592 | 500,444 | 3,582 | 1,540 |
| Low | Stock | 2,445,301 | 636,363 | 444,623 | 3,764 | 1,332 |
| Low | Multi | 2,414,611 | 574,268 | 395,297 | 3,266 | 1,138 |
| Low | Shell | 2,101,739 | 521,556 | 347,262 | 3,027 | 1,074 |

## What changed

I used the [same 52 calibrated historical issues](harness-repair-focus.md) in Django, pytest, Sphinx and SymPy. All attempts began from fresh source checkouts and received the ordinary issue text. Stock got the unmodified brief. I appended exactly one of the following instructions to the task in the other two groups.

**Multi** asks for separate tool calls in a single model response.

> When you already need several independent read-only checks, issue them as separate Bash calls in the same response. Wait for results before any dependent step. Do not add speculative checks.

**Shell** asks for a single tool call with several commands.

> When you already need several independent read-only checks, combine them in one Bash call with clearly separated output. Wait for results before any dependent step. Do not add speculative checks.

The system prompt was [FreeHand compact-both](../skills/delegate/assets/compact-both.md) throughout. The provider reported `accounts/fireworks/models/deepseek-v4p1-flash-1214` on the Fireworks Standard route. Each worker had Bash in a network-disabled guest, no memory and a 900-second client limit. Neither instruction changed the execution engine. Grouping calls lets the worker request several observations before its next response. The experiment did not enable concurrent execution of the commands.

The [runner](../benchmarks/harness/bundle_run.py) begins each effort with a seeded issue shuffle. Within blocks of three issues a randomized Latin square assigns each brief once in each sweep. One final issue rotates through the three briefs in a random order. With up to four workers running concurrently, completion order can vary. Each panel has one attempt per issue and brief. All patches were frozen within each panel before running the held-out upstream checks. No worker received previous solutions, grading feedback, generated checks or reference patches.

I chose Multi versus stock at high effort as the primary comparison before grading, measuring total requests on the assigned issues and estimated model cost per verified repair. Shell and the low-effort panel are secondary. The main panels have one attempt per condition on each issue. The [paired analysis](../benchmarks/harness/focus_stats.py) resamples whole issues with replacement 5,000 times for percentile intervals, using 52 issues in the main comparisons and 16 in the follow-up. It uses a two-sided exact sign test on pairs with different grades. I also compared the original 36 and additional 16 issues and omitted each repository in turn. These descriptive checks share issues.

## How to read the measurements

**Requests and calls.** The [turn counter](../benchmarks/harness/bundle_turns.py) checks every model and tool event. The final model reply has no Bash calls. A multi-call turn means two or more Bash calls in the same model response. It can include edits and tests. The share uses only tool-using turns as its denominator. The counts alone say nothing about whether calls were independent.

**Shell syntax.** The [command counter](../benchmarks/harness/bundle_grade.py) looks for at least two common inspection commands such as `rg`, `cat` or `sed` at command boundaries within one Bash call. Pipeline filters do not count as additional reads. The heuristic skips ambiguous syntax such as here-documents, some comment markers and detected in-place edits. It can miss wrappers, count unsuccessful reads or misclassify shell syntax. Its denominator includes unclassified calls. Direct request, tool and billing measurements are independent of this indicator.

**Costs.** I priced one million uncached input tokens at $0.15, cached input at $0.003 and output at $0.60, using the [same local estimate](../benchmarks/harness/repair_effort_report.py) as the prior study. Output includes reasoning. Model charges are estimates. Cost per pass includes the spend on failed attempts, divided by the verified count. Calibration, grading, the separate review, analysis and container compute are excluded.

**Time.** Worker time is summed client time, which estimates sequential work. Request latency includes transport and inference. Gaps between requests include tool execution and client processing. The remainder includes client startup and shutdown. Timing excludes provisioning the guest and hidden grading. Shared provider and host load make the absolute times and comparisons between different time windows less reliable.

The high panel ran first. Its grading overlapped the low-effort workers. I reran the hidden checks on every distinct submission involved in a disagreement with stock, including the stock side. All 18 high and eight low rechecks reproduced the original verdicts and test counts. The tables use the initial grades.

## Verification safeguards

1. A missing submission, inconsistent transcript, unseen grade or infrastructure error stops export. A pass requires an applicable nonempty patch, no edits to tests and passing results on the previously failing and previously passing upstream checks.
2. Missing events or inflated counts cannot produce a verified row. Tests cover a missing tool end, mismatched metering, implausible peak call counts and a large outlier. A zero-pass denominator yields an undefined cost per pass.
3. Before launch I checked the earlier control pairs and matched code and dataset digests. The [grader](../benchmarks/harness/bundle_grade.py) compares the input messages with the saved brief and system prompt. It checks the provider model, effort, request counts, usage, tool events, patch paths and grade.
4. The manifests bind the generation settings, calibrated issues and frozen submissions to the grader, trace reader, turn counter and exported table. Offline replay verifies identities, treatment definitions, schedule balance, costs and count consistency. The compact exports cannot independently authenticate the private logs.
5. Grades are saved only after validation. On a disposable copy I changed the freeze record and confirmed the saved grade was rejected. Ten unchanged re-exports were byte-identical.
6. Each new attempt ran in a separate guest. Re-exporting the tables reused the original grades. The command indicator has an explicit unclassified category. There is no assumed first-token or tool-only latency.
7. I checked the new transcript counter on the [prior 312 attempts](harness-repair-focus.md). It matched all 6,601 model requests and 7,836 Bash calls, taking about 12–16 ms per run including the request audit. A single-record replay including patch path verification took a median 48 ms across ten runs.
8. An independent review caught an impossible combination of opening and maximum call counts that passed the initial offline checks. I fixed the underlying count validation and added a regression test. Pipeline continuations and detected in-place edits also have dedicated tests.

## Reproduce the results

The [offline calculations](../benchmarks/harness/bundle_report.py) need only the standard library. The [chart](../benchmarks/harness/bundle_plot.py) also needs Matplotlib. The tests import the harness dependencies. From the repository root run

```bash
/bin/bash -e -o pipefail <<'BASH'
python3 -SB benchmarks/harness/bundle_report.py
python3 -SB benchmarks/harness/bundle_followup.py
python3 -B benchmarks/harness/bundle_plot.py
python3 -B benchmarks/harness/bundle_stability_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_bundle*.py'
BASH
```

A new live run incurs charges for 312 workers. Set `BUNDLE_REPEAT=1` in the environment to include the 32 additional attempts. For a model-free re-export, set `BUNDLE_EXISTING` to an existing private run directory, keeping the pinned files there intact. It requires the [private calibrated environment](harness-repair-focus.md#reproduce-the-analysis), the same earlier `PREVIOUS` and `REPAIRS` directories, Python 3.11 or newer, Podman, the historical images and a configured Fireworks account. Keep the private transcript archive for re-export. This command pins the dependencies in a temporary directory, including the exact earlier shared runner. It runs grading sequentially between panels for convenience.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
previous=$(cd "${PREVIOUS:?Set PREVIOUS}" && pwd)
source_dir=$(cd "${REPAIRS:?Set REPAIRS}" && pwd)
if [[ -n "${BUNDLE_EXISTING:-}" ]]; then
  run=$(cd "$BUNDLE_EXISTING" && pwd)
  launch=()
  grade=()
else
  run=$(mktemp -d)
  launch=(--live)
  grade=(--grade)
  mkdir "$run/pin"
  git archive 953033cb benchmarks/harness docs/harness-samples | tar -xf - -C "$run"
  git archive 5eb3f7cf benchmarks/harness/{historical_suite.py,historical_repairs.json,swebench_bench.py} | tar -xf - -C "$run/pin"
  git archive 208da386 skills/delegate benchmarks/harness/swebench_container_runtime.py | tar -xf - -C "$run/pin"
fi
echo "$run"
export PYTHONPATH="$run/pin/benchmarks/harness:$run/benchmarks/harness:$PWD/benchmarks/harness"
cd benchmarks/harness
for effort in high low; do
  python3 -B -P -m bundle_run "$previous" "$source_dir" "$run/$effort" "$effort" "${launch[@]}" --jobs 4
  python3 -B -P -m bundle_grade "$previous" "$source_dir" "$run/$effort" "$effort" \
    "${grade[@]}" --jobs 2 --csv "$run/bundle-$effort.csv"
done
python3 -SB -P -m bundle_report "$run/bundle-high.csv" "$run/bundle-low.csv"
python3 -B -P -m bundle_plot "$run/bundle-high.csv" "$run/bundle-low.csv" --out "$run/bundle.png"
if [[ "${BUNDLE_REPEAT:-0}" == 1 ]]; then
  python3 -B -P -m bundle_repeat "$previous" "$source_dir" "$run/repeat" "${launch[@]}" --jobs 4
  python3 -B -P -m bundle_followup --private "$previous" "$source_dir" "$run/repeat" \
    "${grade[@]}" --jobs 4 --csv "$run/bundle-repeat.csv" --low "$run/bundle-low.csv"
  python3 -B -P -m bundle_stability_plot --low "$run/bundle-low.csv" \
    --repeat "$run/bundle-repeat.csv" --out "$run/bundle-repeat.png"
fi
BASH
```

The public CSV and JSON files support the numerical analysis without access to the private prompts, patches, raw responses or container logs.
