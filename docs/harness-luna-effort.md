# GPT-6 Luna at xhigh on 20 historical dsdig fixes

16 December 2026 · [Baseline study](harness-history.md) · [Attempt data](harness-samples/luna-effort.csv) · [Manifest](harness-samples/luna-effort-manifest.json) · [Runner](../benchmarks/harness/luna_run.py)

**Effort explains most of Luna's low score.** At xhigh, Luna passed 69/120 attempts, against 38/120 at medium. Putting a `python` command on PATH removed the command errors, with no detectable change in the overall pass rate. Luna at xhigh is still below DeepSeek 1214 Ultrafast (49/60) and Astra 6.3 (47/60) on this suite, and it is much slower. Luna costs the least per verified fix of the three models, and medium costs about half as much per fix as xhigh.

## Results

All four arms ran in FreeHand 0.1.3 on GPT-6 Luna through the Codex Responses route. The 20 issues, rules, coding prompt, sandbox, hidden tests and 480-second limit match the [baseline study](harness-history.md). Each issue ran three times per arm, shuffled within each issue and repetition, four at a time. All 240 attempts passed the trace audit. None was interrupted by sleep.

| Effort | `python` on PATH | Passed | Issues solved at least once | All three passed | Timeouts | Runs with `python: command not found` | Median seconds | Seconds per verified fix | Estimated USD per verified fix | Output tokens per attempt |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| medium | no | 18/60 | 10/20 | 2 | 0 | 21 | 51.7 | 178.3 | $0.0148 | 1,697 |
| medium | yes | 20/60 | 10/20 | 4 | 0 | 0 | 48.7 | 160.7 | $0.0140 | 1,714 |
| xhigh | no | 36/60 | 15/20 | 9 | 13 | 18 | 310.6 | 502.9 | $0.0265 | 14,368 |
| xhigh | yes | 33/60 | 14/20 | 9 | 12 | 0 | 310.7 | 547.4 | $0.0298 | 14,547 |

The medium arms are consistent with the baseline's 16/60. Seconds per verified fix divide all worker time, including failures and timeouts, by the passes. Costs are estimates at public API rates. The runs used the Codex subscription, so the estimates do not predict a bill. **26 attempts have incomplete usage**: the 25 timeouts and one medium attempt with a stream failure (attempt 141). Their unfinished requests are not counted, so the xhigh cost and output figures are lower bounds.

## Paired comparisons

Each issue's pass rate is compared across arms, with 10,000 resamples of whole issues. The intervals are percentile intervals from `random.Random(1)` with the issues in sorted order. Another seed moves an endpoint by up to about two points, which changes no conclusion. The intervals are exploratory and not adjusted for multiple comparisons. The exact paired sign test for xhigh against medium gives *p* = 0.0042.

| Comparison | Difference in pass rate | 95% interval | Issues better / worse / tied |
|---|---:|---:|---|
| xhigh vs medium, both `python` arms | +25.8 points | +13.3 to +40.0 | 14 / 2 / 4 |
| `python` vs none, both efforts | −0.8 points | −10.0 to +8.3 | 6 / 6 / 8 |
| `python` vs none, medium | +3.3 points | −5.0 to +11.7 | 5 / 3 / 12 |
| `python` vs none, xhigh | −5.0 points | −16.7 to +8.3 | 2 / 4 / 14 |

## What changed with effort

- **Unfinished work stopped.** Medium left the source unchanged in 12 attempts. No xhigh attempt that finished did so. The 25 timeouts have no graded submission.
- **Xhigh costs time.** It produced about 8.5 times as much output and took six times as long per attempt. A fifth of xhigh attempts, 25/120, hit the eight-minute limit. Every timeout is counted as a failure, so a longer limit could raise the xhigh score further. This study did not test that.
- **Providing `python` removed the errors without a detectable gain.** The baseline report suggested it. The randomized comparison found −0.8 points, with an interval from −10 to +8, so a moderate effect either way is not excluded. The missing command did cost some attempts directly. In attempts 140 and 234, both at medium, a `python` edit failed with `command not found`, a later `./check` passed, and the source stayed unchanged. In the arms without the shim, attempts that hit the error passed 6/21 at medium and 7/18 at xhigh, against 12/39 and 29/42 for the others. These attempts select themselves after assignment, so this split does not show cause.
- **The best effort depends on the deadline.** Every medium pass finished within 120 seconds. At xhigh, 7/120 passes finished within 120 seconds, 36/120 within 240 and 69/120 within 480. These counts read off observed completion times and do not simulate a shorter limit.

## How to read this

For unattended repairs where time is not critical, Luna at xhigh is a cheap third option behind DeepSeek Ultrafast and Astra. For interactive work, use DeepSeek Ultrafast, which passed 49/60 at 76 worker seconds per fix in the [baseline study](harness-history.md). Those baselines ran from 03:52 to 04:08 UTC on 16 December with 24 concurrent workers. This run started at 11:21 UTC with four. The comparison with them is descriptive, because provider load and concurrency differ.

## Reproduce

Run from `benchmarks/harness`. The runner also needs `history_run.py`, `history_fixtures.py`, `history_cases.py` and `history_audit.py`, and the audit needs the timeout and shim checks in `tune_audit.py` and `history_audit.py`. On 16 December those files were still uncommitted work in this tree. The first command only calibrates the fixtures. The second consumes Codex quota and takes about three hours at four concurrent workers. The audit regrades every attempt in a clean sandbox, checks the wire model and effort on every request, checks that the meter's timings are in order, within the run's wall time and consistent with the worker's own log, and checks that each shim was intact and executable at the end of its run. The end-of-run check cannot show the shim was available throughout.

```bash
python3 -B luna_run.py
caffeinate -is python3 -B luna_run.py --live --jobs 4
python3 -B history_audit.py RUN_DIR
```

The `shim` arms put a two-line wrapper for the project interpreter in the worker's `.tmp/bin`, first on PATH. A symlink did not work, because Python locates its virtualenv beside the path it was started from.
