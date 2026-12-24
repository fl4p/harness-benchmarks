# Data files

Four CSV files hold every number in the [summary](../README.md) and the [result tables](../RESULTS.md). [report.py](../report.py) reads them and nothing else. Study and arm labels are defined in the [glossary](../GLOSSARY.md#arm-names-by-study). Caveats on missing usage, replaced attempts and the grading correction are in [methods](../METHODS.md#local-data).

## local.csv

One row per attempt: one study, task, round and arm. 3,541 rows across 13 studies.

| Column | Meaning |
|---|---|
| `study` | Study label, for example `harnesses` or `crossover` |
| `task` | Task label. For public Python issues it is the SWE-bench instance ID, such as `django__django-11400`. `terminal8`, `terminal6` and `tools` use local labels `case-01` and up. `guides` uses the guide source and a task number, such as `claude-03`. |
| `round` | Repetition number, 1 to 3. Studies with one attempt per task and arm use 1. |
| `arm` | Configuration label within the study |
| `passed` | 1 if the attempt passed the grader, otherwise 0. The report uses this column. |
| `original_passed` | The grade before the checkout correction in `fh-effort`. It differs from `passed` on six rows. |
| `requests` | Model requests in the attempt |
| `tools` | Tool calls in the attempt |
| `usd` | Estimated model spend in US dollars |
| `unpriced_requests` | Requests without recorded usage. When it is above 0, `usd` is a lower bound. |
| `input` | Input tokens, including cached ones |
| `cached` | Input tokens billed at the cached rate |
| `output` | Output tokens, including reasoning |

`usd` equals `((input - cached) * 0.15 + cached * 0.003 + output * 0.60) / 1e6` where the three token columns are present. They are blank for the two evidence studies, which record cost directly, and for five attempts with incomplete usage.

A `review` row in the evidence studies covers both the first worker and the reviewer. Do not add it to the `both` row for the same task.

## swe6.csv

One row per attempt in the six-issue host pilot: six tasks, three rounds and three arms. Costs are omitted because eight attempts have none.

| Column | Meaning |
|---|---|
| `task` | SWE-bench instance ID |
| `round` | Repetition number, 1 to 3 |
| `arm` | `pi-minimal`, `pi-4tool` or `freehand-compact-both` |
| `passed` | 1 if the attempt passed the grader |
| `timeout` | 1 if the attempt hit the time limit. A timeout is also a failure. |
| `missing_cost` | 1 if no price was recorded for the attempt |

## ultra500.csv

One row per attempt in the [500-issue study](../METHODS.md#five-harnesses-on-500-issues): 500 issues, three rounds and five arms, 7,500 rows.

| Column | Meaning |
|---|---|
| `task` | SWE-bench instance ID |
| `cohort` | `archive` if the issue appeared in our earlier studies, `new` otherwise |
| `round` | Repetition number, 1 to 3 |
| `arm` | `pi-minimal`, `pi-stock`, `freehand-compact-both`, `dsh` or `openhands` |
| `status` | `completed`, `timeout` or `ungraded`. A timeout is a failure. An ungraded attempt has a patch and no grade yet. |
| `passed` | 1 if the attempt passed the grader, 0 if it failed, blank if ungraded |
| `tests_modified` | 1 if the patch edited tests. Such a patch cannot pass. Blank if ungraded. |
| `requests` | Model requests in the attempt |
| `metered` | Requests with recorded token usage |
| `tools` | Tool calls in the attempt. Blank on the two ungraded rows and on eight timeouts. |
| `input` | Input tokens, including cached ones. Blank when usage is incomplete. |
| `cached` | Input tokens billed at the cached rate. Blank when usage is incomplete. |
| `output` | Output tokens, including reasoning. Blank when usage is incomplete. |
| `usd` | Estimated model spend in US dollars at the Ultrafast rates. Blank when `metered` is below `requests`, which holds for five timeouts. |
| `worker_seconds` | Wall-clock time of the attempt, excluding grading |

`usd` equals `((input - cached) * 0.375 + cached * 0.0075 + output * 1.5) / 1e6` on every completed row.

## leaderboard.csv

One row per harness and suite from the public [Harness Leaderboard](https://huggingface.co/spaces/harness-hub/harness-leaderboard), DeepSeek V4.1 Flash runs only: 25 harnesses on two suites. Every count and cost column exists twice, with a `low_` and a `high_` prefix for the two effort levels.

| Column | Meaning |
|---|---|
| `group` | `original` for the 21 harnesses in the first release we analyzed, `added` for the four harnesses in the later release |
| `benchmark` | `deep-swe` or `terminal-bench-2.1` |
| `harness` | The board's harness name |
| `low_passes`, `high_passes` | Passing attempts |
| `low_attempts`, `high_attempts` | Scored attempts: 324 on DeepSWE (108 tasks × 3) and 261 on Terminal-Bench (87 tasks × 3) |
| `low_cost`, `high_cost` | Total recorded spend on the scored attempts in US dollars, at the board's prices. Divide by passes for cost per solve. |
| `low_exclusions`, `high_exclusions` | Attempts the board excluded as infrastructure failures. They are not part of the scored attempts. |
| `low_including_excluded_per_pass`, `high_including_excluded_per_pass` | Cost per pass in US dollars when the recorded spend of excluded attempts is added and no extra passes are credited |

The board's prices differ from the local rates in `local.csv`. Compare dollar figures within one file only.
