# Should worker routing depend on the assignment?

17 December 2026 · [Runner](../benchmarks/harness/worker_selection.py) · [60 live trials](harness-samples/worker-selection.csv) · [Production baseline](#production-baseline) · [Review escalation](harness-review-escalation.md)

**Keep FreeHand `compact-both` as the default.** Routing standalone tasks to minimal Pi and everything else to FreeHand cost 4.9% more and took 2.7% more summed time than FreeHand throughout. Every submission passed, so this sample cannot tell us which route handles harder work more reliably. Neither the speed nor cost difference gives a convincing reason to change routing.

The [30-assignment production replay](harness-worker-replay.md) covers harder tasks, three requested FreeHand effort levels and retry costs. It reports code and documentation separately.

## Test of the proposed split

The [earlier dsdig comparison](harness-dsdig-review-bench.md) favored Pi for six standalone modules and FreeHand for five multi-file repairs. I used that observation to choose the split before running this comparison. The new evaluation uses 15 different [Python tasks](../benchmarks/harness/tune_tasks.py) from a previous tuning suite. These tasks were held apart from the dsdig comparison, though the underlying problems have appeared in earlier benchmarks.

| Worker policy | Passed | Estimated USD | USD per pass | Total s | Median s | Tools | Requests | Input | Cached | Output | Reasoning |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FreeHand throughout | 30/30 | 0.120700 | 0.004023 | 950.6 | 29.7 | 140 | 169 | 659,189 | 433,300 | 142,528 | 74,060 |
| Minimal Pi throughout | 30/30 | 0.123753 | 0.004125 | 993.6 | 31.6 | 141 | 168 | 705,994 | 481,568 | 147,740 | 81,788 |
| Pi for standalone only | 30/30 | 0.126565 | 0.004219 | 976.1 | 31.5 | 142 | 172 | 676,281 | 438,282 | 149,250 | 78,836 |

The split selects existing trials, so the two live arms together cost an estimated $0.24445. Total time sums individual end-to-end launches. The jobs overlapped. Reasoning is included in output. The [tariff](harness-costs.md) prices uncached input, cached input and output at $0.15, $0.003 and $0.60 per million tokens respectively. All 337 requests were metered. These are estimates, excluding parent work.

| Category | Pairs | FreeHand USD | Pi USD | FreeHand s | Pi s | Families cheaper on Pi | Families faster on Pi |
|---|---:|---:|---:|---:|---:|---:|---:|
| Standalone | 10 | 0.031975 | 0.037839 | 292.2 | 317.7 | 2/5 | 1/5 |
| Localized | 8 | 0.039036 | 0.035379 | 304.6 | 294.2 | 3/4 | 1/4 |
| Multi-file | 12 | 0.049690 | 0.050534 | 353.8 | 381.6 | 4/6 | 2/6 |

**The standalone advantage did not replicate.** Pi used 44,022 output tokens versus 37,300 for FreeHand there. Across categories Pi was cheaper on nine of fifteen families, yet larger losses on a few tasks reversed the aggregate. FreeHand cost less in round one, Pi in round two. FreeHand was faster in both rounds. Removing the rollup-zones family alone reverses the overall cost ranking. Within localized tasks a single slow FreeHand nested-rollback run drives the apparent Pi speed advantage. Choosing another split from these results would require a new validation set.

Two-sided exact sign flips of the paired differences, summing both repeats before flipping each family, give p = 0.747 for total cost and p = 0.515 for time across the two universal policies. The split differs from FreeHand only on standalone families, with p = 0.250 and 0.438 respectively. These exploratory tests assume exchangeability within family. Shared load and provider caching can correlate runs. Five standalone families and a perfect pass rate limit sensitivity to regressions.

### Design

- Five standalone tasks started with an empty module and an explicit API contract. Four repairs had one existing implementation file. Six tasks had multiple implementation files to inspect, including the glob router. The category describes the starting material. Some multi-file tasks can be solved by editing just one file.
- DeepSeek 1214 Standard high on Fireworks, Bash only, offline with no project memory. Both routes used the same user brief per task, a fresh Git repository, the production launcher and their respective default prompts. No overall session deadline. No retries.
- Each task ran twice per harness. Seed 121417 shuffled tasks per round and chose the first arm in each pair. The second round reversed the within-pair submission order. A two-job pilot preceded the remaining jobs with up to six clients. Submission order does not guarantee request order. Other Fireworks traffic was possible.
- Each candidate faced the original public script and separate held-out assertions, copied into clean sandbox directories. The eight-second limit applies only to each local test process. All fifteen starters failed hidden tests, and all reference solutions passed both suites. This measures small standard-library tasks. Real repositories, difficult repairs and documentation access are outside the comparison.

## Production baseline

The [aggregate snapshot](harness-samples/worker-production.json) covers all non-benchmark launches in this Mac's private delegate log through 17 December 2026 at 14:22 CET. It includes the worker that implemented the initial escalation replay. It excludes later reviews of this work. All Fireworks rows used DeepSeek 1214 Standard high and all routes used offline tools.

| Initial route | Tasks | Attempts | Passed | Partial | Unverified | Median task s | Tools | Estimated USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| FreeHand worker | 11 | 11 | 10 | 1 | 0 | 151.2 | 210 | 0.3327 |
| FreeHand investigator | 4 | 4 | 2 | 2 | 0 | 88.4 | 95 | 0.0928 |
| Pi reviewer, native | 28 | 31 | 16 | 11 | 1 | 133.0 | 438 | 0.6087 |
| Pi reviewer, native-investigate | 1 | 1 | 1 | 0 | 0 | 218.2 | 42 | 0.0399 |
| PGX Pi reviewer, native | 4 | 4 | 0 | 0 | 4 | 489.0 | 69 | Unknown |

**Reviews accounted for 60.4% of estimated spend.** This contradicts the assumption that workers dominate the economics on this host. The log contains 48 tasks, 51 attempts and 43 recorded assessments. The three linked retries were native Pi reviews. They cost an additional $0.0214 and all ended partial. Only 47 attempts had prices, totaling $1.0742. No cost is imputed to local PGX. The FreeHand worker group spent $0.0333 per recorded pass, including the partial attempt. The absence of Pi workers prevents a field comparison.

A pass means the parent verified the work. This is a proxy for acceptance. A partial can include usable work. Unverified means the parent did not record a decision. A completed process alone earns no credit. The log cannot establish whether a patch shipped, whether an unlinked follow-up was necessary, or how much time the parent spent checking it. The sample is short and reflects the delegation choices of ongoing projects, including work on this launcher.

### Ongoing measurement

Run `~/.local/bin/delegate report --production` in Bash. The report excludes benchmark traffic and groups tasks by initial route and optional worker kind. For a new worker, label the assignment before seeing the result with `--worker-kind standalone`, `localized`, `multi` or `other`. Historical or unlabeled workers remain `unclassified`. Labels have no effect on the prompt or routing. The label is an enum. No task text or filenames enter telemetry.

Link retries with `--retry-of` and omit the label. Record the parent's assessment with `delegate outcome`. The report charges every attempt to the original task and counts its final verdict once. It shows how many retries led to a pass and how much they cost. Median task seconds sum launch times per chain, excluding time between attempts. Missing prices leave total cost unknown. Cost per pass also requires all tasks to be resolved. Check coverage alongside the fraction passed among resolved tasks. The [delegation guide](harness-delegation.md) describes the existing memory and route breakdowns.

## Reproduction and checks

Use the installed Mac launcher and the Python environment described in the [benchmark guide](../benchmarks/harness/README.md). For the committed results the first two commands below read only local files. The two commands with `--live` incur provider charges. The second resumes the pilot directory. Regrading needs the original private launch log. Only the aggregate field snapshot and anonymous benchmark metrics are committed.

```bash
/bin/bash <<'BASH'
set -euo pipefail
umask 077
runner=benchmarks/harness/worker_selection.py
python3 -B "$runner" docs/harness-samples/worker-selection.csv --report
"$HOME/.local/bin/delegate" report --production

d=$(mktemp -d /private/tmp/worker-routing.XXXXXXXX)
python3 -B "$runner" "$d/trials" --live --limit 2
python3 -B "$runner" "$d/trials" --live --jobs 6
python3 -B "$runner" "$d/trials" --grade
python3 -B "$runner" "$d/trials/results.csv" --report
BASH
```

The [manifest](harness-samples/worker-selection.json) fingerprints the fixture set, outputs and analysis code. Regrade the original archive on this Mac with `python3 -B benchmarks/harness/worker_selection.py ~/.local/state/delegate/worker-selection-20261217/trials --grade` in Bash. The private archive records its original location for the route comparison. The first launch used the pre-change delegate at `241359d3`. The current runner adds the telemetry cross-check and a separate pilot filename. Regrading all 60 submissions reproduced the original CSV byte for byte.

### Guard review

1. A missing launch, incomplete meter or unexpected route prevents export. Missing field measurements remain visible. Missing assessments never become passes.
2. A one-token discrepancy and a fabricated ten-billion-token reading both failed the telemetry comparison. Missing elapsed time and unpriced retries suppress the corresponding full metrics.
3. Every reference passed and every starter failed hidden tests before launch. The production relay checked model, effort and allowed tools. The independent regrade matched the 60 distinct run IDs to completed benchmark workers with no memory.
4. The launch plan binds briefs, starter files, hidden checks and references by digest. The original reviewer manifest binds the scored CSVs. The replay's optional archive check verified every low answer hash and reconstructed the six uncertainty markers.
5. The runner grades in fresh directories. An incomplete trial directory blocks automatic relaunch, and archived evidence is for grading only. No verdict cache is involved.
6. Parent assessments, process completion and test passes are distinct. The cost estimates exclude parent-side work. Root labels are optional, restricted to a fixed vocabulary and unavailable for older worker traffic.
7. Mutations of benchmark flags, completion status, usage, schedule and review data failed. Tests cover a forged finish label, a path-like direct API label, and an unpriced linked retry. A single worker regrade including two sandbox starts averaged 148 ms over five runs. Reading and checking the fresh review CSV took 0.47 ms on average over 100 runs. Aggregating the 51 production records in memory averaged 0.15 ms over 1,000 runs.
8. The direct aggregation API now rejects invalid worker labels before grouping. The CLI already rejected those labels. The fix preserves legitimate unclassified records and leaves route selection unchanged.

### Independent checks

A Pi reviewer reproduced the unsanitized worker label when calling the aggregator directly. I confirmed the behavior, fixed it and added a regression test. A second Pi reviewer independently recomputed the worker and escalation tables and reported no material discrepancy. Its sandbox lacked PyYAML and it used a stub to import the worker code. I ran the real modules and archive checks locally. All 78 launcher tests and eight focused benchmark tests passed. I stopped four worktree-wide grep commands during that second review. Its 551 seconds include those searches and fall outside the field snapshot.
