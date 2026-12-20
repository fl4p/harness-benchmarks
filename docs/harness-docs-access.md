# Does documentation access help FreeHand workers?

16 December 2026 · [Delegation policy](harness-delegation.md) · [Task contracts and checks](../benchmarks/harness/docs_cases.py)

**Keep documentation available to ordinary workers. Use offline mode for private tasks and repeated jobs with complete local references.** Both modes solved every test here. One docs-enabled run consulted the web. That makes this a useful check of tool selection and a weak test of the benefit of retrieval. The installed packages already contained nearly everything needed.

## Results

The same 12 tasks ran twice per mode on compact FreeHand with both decision rules, Fireworks DeepSeek 1214 Standard, high effort. Each total includes 24 runs. Time sums the child runtimes, including model calls and tools. Each pass ran up to three independent pairs concurrently.

| Measure | Offline | Docs |
|---|---:|---:|
| Passed all examples | 24/24 | 24/24 |
| Mean seconds per run | 12.17 | 13.69 |
| Total worker seconds | 292.05 | 328.52 |
| Estimated model USD | 0.05421 | 0.05789 |
| Model requests | 111 | 109 |
| Bash calls | 87 | 82 |
| Web calls | 0 | 3 |
| Input tokens including cache reads | 279,742 | 285,312 |
| Cached input | 27,256 | 18,010 |
| Output tokens including reasoning | 27,089 | 29,563 |
| Reasoning tokens | 10,404 | 14,680 |

The docs group used **12.5% more time and 6.8% more estimated model spend** overall. The first pass measured 136.05 vs 172.21 seconds and $0.02317 vs $0.02903. Reversing the order gave 155.99 vs 156.32 seconds and $0.03104 vs $0.02886. The cost difference changed sign. The [historical tariff](harness-costs.md) is $0.15 per million fresh input tokens, $0.003 cached and $0.60 output. These estimates exclude Serper, local compute and external grading. Every model request had usage.

Only the second Pydantic conditional-serialization worker used the web, with one search and two fetches taking 2.17 seconds inside a 28.09-second run. Its offline counterpart took 12.38 seconds and also passed. Dropping that entire task from both repetitions leaves docs 5.5% slower and 0.8% cheaper. The web calls alone cannot account for the overall time difference. Zero of the four documentation-enabled runs with a complete local reference searched. We cannot classify the Pydantic lookup as unnecessary from a passing offline pair.

The comparison has 12 distinct task clusters. Summing both within-task differences before enumerating all 4,096 sign flips gives exploratory two-sided p values of 0.218 for time and 0.576 for cost. These assume independent, symmetric task differences. Tasks share libraries and concurrent provider load. The study has little power and all submissions reached the test ceiling. Neither a reliable cost penalty nor a quality gain is established.

## Procedure and scope

Each pair ran serially in separate fresh Git repositories. A seeded shuffle assigned the order of tasks, with six docs-first and six offline-first pairs. The second pass reversed the task list and every pair. Each brief and each local dependency set was identical within a task. The launcher exposed web tools and a short safety instruction only in docs mode. Both modes could inspect installed documentation. The competency being tested was implementing small Python adapters, not finding undocumented remote behavior.

- Packaging tasks covered compressed wheel tags and preserving release zeros. Pydantic tasks covered alias priority and conditional serialization. Polars tasks covered grouped as-of joins and unpivoting.
- Msgspec tasks covered a tagged union and JSON round trips. Attrs tasks covered assignment validation and immutable updates. Two more-itertools controls included the complete relevant local API signature.
- Each task had a public smoke example. A separate clean, offline process ran the public example and held-out examples with the original dependencies. There were 44 held-out inputs across 12 tasks per pass and mode. Success required the named library to load and every JSON output to match. The checks evaluate behavior on these examples. They do not prove general correctness or enforce every implementation detail.
- The second pass added reversed ordering, strengthened a negative control and included telemetry fixes. Each manifest records code hashes. Neither pass changed code while it ran. I rechecked all 48 source and brief hashes and reran all grades. The second pass was a follow-up after observing the first.
- Two separately marked web smoke runs asked for an explicit source check. They are excluded from the paired CSVs. The first exposed an excerpt offset being used as a clock value. The fixed run made one search and one fetch in 1.93 seconds within 12.66 seconds total. The report excludes the original invalid duration.

The scoped Pi reviewer raised possible cross-trial leakage. A direct probe of both launchers’ Bash environments confirmed they could read their own solution, could not read a sibling solution and received different temporary homes. The review also found that a malformed submission could stop a future batch. The runner now counts missing and unsafe submissions as failures and continues. No submitted file encountered that path.

## Reproduce

From the repository root on the configured Mac, the following command checks the recorded [first pass](harness-samples/docs-access/run/results.csv) and [reverse pass](harness-samples/docs-access/reverse/results.csv) without inference.

```bash
python3 -B benchmarks/harness/docs_report.py docs/harness-samples/docs-access/{run,reverse}
```

For new paid runs, use the installed delegate launcher, Python 3.14 at `/usr/local/bin/python3.14`, uv and an APFS temporary directory. The [runner](../benchmarks/harness/docs_run.py) installs [pinned packages](../benchmarks/harness/docs_packages.txt) in private task storage. The first and reverse passes have [separate manifests](harness-samples/docs-access/run/manifest.json) and [hashes](harness-samples/docs-access/reverse/manifest.json). Model sampling, network content and timing can change.

```bash
base=$(mktemp -d /private/tmp/docs-access.XXXXXXXX)
python3 -B benchmarks/harness/docs_run.py "$base/run"
python3 -B benchmarks/harness/docs_run.py --reverse "$base/reverse"
python3 -B benchmarks/harness/docs_report.py "$base/run" "$base/reverse"
```
