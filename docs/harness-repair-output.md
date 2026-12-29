# Does a smaller Bash result make a FreeHand repair cheaper?

18–19 December 2026 · [Attempts](harness-samples/limit.csv) · [Manifest](harness-samples/limit.json) · [Historical counts](harness-samples/limit-history.json) · [Reproduction](#reproduction)

**Keep FreeHand's 40,000-character Bash limit.** On 12 repairs selected for large initial reads, a 6,000-character limit cut the bytes returned by tools by 24%. The worker made 25 more tool calls and verified one fewer repair. Estimated cost per verified repair fell just 1.8% and time per verified repair rose 5.7%. One Django issue accounted for more than the entire spending reduction.

![Paired changes in tool bytes, estimated spend, model output and verification on 12 repairs](harness-samples/limit.png)

## Live results

Each column includes all 12 attempts, including failures. Per-repair figures divide those totals by the number of verified repairs. Changes compare the shorter limit with stock. The ranges are paired 95% bootstrap intervals.

| Metric | Stock | Short | Change | 95% interval |
|---|---:|---:|---:|---:|
| Verified repairs | 11/12 | 10/12 | −1 repair | |
| Estimated cost per verified repair | 1.903¢ | 1.868¢ | −1.8% | −15.8% to +23.0% |
| Seconds per verified repair | 95.6 | 101.1 | +5.7% | −6.6% to +29.9% |
| Estimated total spend | $0.2093 | $0.1868 | −10.7% | −33.6% to +22.3% |
| Total client seconds | 1,051.5 | 1,010.6 | −3.9% | −23.3% to +28.9% |
| Tool calls | 255 | 280 | +9.8% | −10.4% to +38.2% |
| Model requests | 222 | 236 | +6.3% | −8.9% to +23.6% |
| Tool result bytes | 938,655 | 712,103 | −24.1% | −38.4% to −10.3% |
| Bytes in the first three results | 201,164 | 136,001 | −32.4% | −47.0% to −11.0% |
| Uncached input tokens | 713,624 | 593,066 | −16.9% | −49.8% to +42.3% |
| Output tokens | 146,333 | 142,618 | −2.5% | −16.5% to +22.4% |
| Of which reasoning tokens | 101,311 | 95,393 | −5.8% | −20.7% to +23.0% |

The shorter limit returned fewer bytes on 10 issues, cost less on seven and finished sooner on five. It was both cheaper and faster on four, including one timing difference of just 0.045 seconds. Median time rose from 70.0 to 80.5 seconds.

**Django 15957 changed the economic conclusion.** The short attempt saved 3.405¢ on that issue alone, compared with 2.248¢ saved across all 12. Both patches applied. Stock passed all 93 checks. Django reported one failure for Short, in `test_reverse_ordering`. The grader also left one previously passing check unclassified, so its count of 88/89 confirmed passes does not imply a second failure.

Both workers also missed pytest 5840. Repeating the hidden checks on these four submissions reproduced the verdicts and grader counts. One disagreement gives an exact paired p-value of 1.0. This sample cannot establish a quality difference or tell us whether clipping caused the Django failure.

Leaving Django 15957 out, both workers verified 10/11 repairs. Short still returned 21.9% fewer bytes but cost **8.2% more** and took **11.1% longer** per verified repair. Leaving out each repository in turn moved the cost per verified repair difference between −12.9% and +12.5%.

### What workers did after a large read

Short clipped 57 results across all 12 attempts. Stock clipped just one, a huge `git show --stat` on the reconstructed root commit for Django 12965. That one command lost 368,702 characters, more than the 213,243 lost across all short attempts. The workers chose different commands, so subtracting the omitted character counts would give a misleading measure of savings.

I counted Bash calls with more than 6,000 characters before clipping and a literal `sed -n` line range for a Python file. On the very next model turn, workers requested an overlapping range on the same path after **8/43 stock calls (19%) and 20/47 short calls (43%)**. For example, on Django 14053 the short worker asked for lines 40–380 of `django/contrib/staticfiles/storage.py`, then lines 195–330. Each original call counts once even if it contained multiple commands. Requested ranges can overlap even when the worker never saw the intervening lines.

## Can we trim just test progress and repeated warnings?

**Leave test output intact on this workload.** The [selective filter](../benchmarks/harness/trim_diagnostics.py) changed only 86 of 15,858 archived Bash results across 52 of 656 attempts. On a fixed command sequence it removed **0.32% of result tokens**, or **0.10%** when counting each result again on subsequent model requests. The change was too small to warrant a paid comparison.

| What the replay counted | Result body tokens | With later requests |
|---|---:|---:|
| All displayed results | 11,390,447 | 198,851,782 |
| All output of the 502 recognized direct test commands | 379,225 | 2,313,921 |
| Tokens saved after inserting summaries | 36,848 | 204,742 |

Nine calls contained long enough runs of verbose passing tests. Keeping the first and last two successes and reporting the omitted count saved 1,339 tokens. Most of the saving came from replacing exact repeats of pytest warning blocks within one worker, affecting 77 calls. The first occurrence stayed visible. The filter skipped pipelines, compound commands and source reads. It covers a narrow subset of test output. Even discarding every recognized test result would remove just 1.16% of the tokens in the last column, including useful failures.

These are local `o200k_base` counts on the five historical panels below. They exclude the final Bash footer. They do not predict provider charges or how a worker would respond to a summary. No installed behavior changed. The [counts by panel](harness-samples/trim-history.json) include hashes of the replay and filter.

## Does keeping error lines make a short limit safer?

29 December 2026 · [Replay counts](harness-samples/salient-history.json) · [Filter](../benchmarks/harness/salient_trim.py)

**Not worth a paid run on this workload.** The [candidate filter](../benchmarks/harness/salient_trim.py) keeps whole lines from the head and tail and spends up to 1,500 of its characters on error-like lines from the middle, each with its original line number. It keeps more errors than plain head and tail at the same size. But long output from commands that run something is rare, so even clipping all of it would remove under 1% of the tokens sent to the model.

The replay reuses the 15,858 archived Bash results above and keeps every command sequence fixed. Error-like lines match the [preflight patterns](../benchmarks/harness/preflight_features.py), such as tracebacks, `FAILED`, pytest `E` lines and compiler errors. Each command is classed from its leading words as an inspection (`sed`, `cat`, `grep`, `git show` and similar), a run (tests, scripts, `git apply`) or unknown, such as a heredoc.

| Policy | Results changed | Attempts | Tokens saved | With later requests | All error lines kept |
|---|---:|---:|---:|---:|---:|
| Head and tail, 6,000, every command | 2,394 | 548 | 2,280,350 | 42,136,838 (21.2%) | 94 / 142 |
| With error lines, 6,000, every command | 2,394 | 548 | 2,250,181 | 41,544,734 (20.9%) | 121 / 142 |
| Head and tail, 6,000, runs only | 123 | 91 | 267,167 | 1,736,572 (0.87%) | 37 / 66 |
| With error lines, 6,000, runs only | 123 | 91 | 266,333 | 1,724,412 (0.87%) | 50 / 66 |
| With error lines, 12,000, runs only | 67 | 57 | 128,783 | 656,351 (0.33%) | 33 / 42 |

The last column counts results that contained error-like lines and kept every one of them. At 6,000 characters on run commands, keeping error lines raised this from 37 to 50 of 66 at almost the same size. Some outputs held hundreds of errors, so the budget kept 1,264 of 2,361 error lines overall.

**Long output is mostly source.** Inspections produced 2,236 of the 2,394 results above 6,000 characters and 7.77 million of the 9.09 million characters beyond that limit. They held just 323 error-like lines, so the filter falls back to head and tail there. That is the case the live comparison above found counterproductive, because workers asked for an overlapping range again. Run commands produced 123 results above the limit, in 91 of 656 attempts.

Stock FreeHand clips at 40,000 characters and clipped one result in its 12 live attempts above, so no shorter limit is installed for this filter to improve. It could replace the plain clip inside that limit at no measurable cost. These are `o200k_base` counts on fixed histories. They cannot show whether a worker would rerun a command after seeing the markers.

The [next experiment](harness-repair-locations.md) tried supplying likely source locations before the first Bash call. Stock already named a file from the upstream fix in the first three commands on 44 of 52 high-effort repairs.

## What could a limit remove?

I replayed 15,858 Bash results from 656 archived attempts, including all arms of the [focus study](harness-repair-focus.md), the [grouping study and its repeat](harness-repair-bundles.md). The same issues appear many times. After removing the final Bash status and duration line, **only 12,174 of 45,379,596 bytes (0.027%)** repeated an earlier result exactly within the same worker. That leaves little room for suppressing identical results. A different range of the same file counts as a new result.

| Maximum displayed characters per call | Results above limit | Share of results | Share of body characters above limit |
|---:|---:|---:|---:|
| 4,000 | 4,112 | 25.9% | 34.1% |
| 6,000 | 2,394 | 15.1% | 20.0% |
| 8,000 | 1,388 | 8.8% | 11.9% |
| 12,000 | 429 | 2.7% | 4.7% |
| 16,000 | 155 | 1.0% | 2.5% |
| 24,000 | 46 | 0.3% | 1.0% |

These counts start with the text workers actually saw, including any earlier truncation. They measure characters beyond each threshold before adding a new notice. A 6,000-character limit would have affected 548 of 656 attempts. Only 22.4% of the excess characters were in the first three calls per attempt.

Keeping the same command sequence and inserting a truncation notice, the local `o200k_base` tokenizer counted 2.22 million fewer tokens out of 11.39 million in result bodies (−19.5%). Counting the same bodies again on every later model request gives 41.12 million fewer tokens out of 198.85 million (−20.7%). The [replay](../benchmarks/harness/limit_history.py) uses a common tokenizer to compare text. DeepSeek billing depends on its own token counts, cache credit and what the worker does after seeing a shortened result.

## How the live comparison worked

I selected issues where a limit had a chance to help. For each of the 52 calibrated issues I summed the first three results' byte counts across four earlier stock attempts, one at each effort in the focus and grouping studies. I took the three largest totals in each repository, using the issue ID to break ties. Selection used 208 stock attempts and no grades. This deliberately favors issues with large initial reads. It cannot estimate a production-wide saving.

The [runner](../benchmarks/harness/limit_run.py) launched two fresh attempts per issue with the same issue text and system prompt. Both used low-effort DeepSeek 1214 Standard in FreeHand compact-both, no memory, the same offline Bash tool and separate historical checkouts. The [client wrapper](../benchmarks/harness/limit_client.py) recorded display lengths and hashes in both groups. The installed FreeHand and delegate configuration stayed unchanged.

- **Stock** kept FreeHand's 40,000-character limit with the standard notice and full output path when clipped.
- **Short** kept the first and last 3,000 characters, plus an omission notice and status line. The notice omitted the host output path because the guest shell cannot read it. Both the limit and the notice therefore changed.

The seeded schedule assigned six issues to each first condition, then reversed the assignments. The first short attempt on pytest 7205 ran as the client check before the rest of the batch and counts once. Up to four workers ran together. The schedule balances order overall. Django was stock-first on all three issues and Sphinx was short-first on all three. Other tasks shared the host and provider. The timing figures sum client time and exclude guest setup and grading.

**One pair was replaced.** The short worker on Django 15957 lost its connection during request 57. The relay reported `ConnectionResetError`, and the client and wall clocks differed by about 919 seconds. I kept the original records and started both sides again together, leaving the other 22 submissions unchanged. The assigned order above describes the original schedule. The [excluded attempts](harness-samples/limit-interruption.json) account for an additional $0.0859 for stock and $0.0667 for the 56 completed short requests. The interrupted request has no usage figure. Neither original attempt contributes to the paired scores.

I used [the earlier cost model](harness-repair-focus.md#what-the-measurements-include) and [held-out grading](../benchmarks/harness/limit_grade.py). Estimated spend was $0.3961 for the paired comparison and $0.5487 across all metered responses including the excluded attempts. A verified repair must apply, leave tests untouched, fix the upstream failures and preserve the previously passing checks. The [paired analysis](../benchmarks/harness/limit_report.py) uses 5,000 bootstrap samples of 12 whole issue pairs. Its intervals describe variation among these selected issues. Each condition has just one scored attempt per issue.

## Reproduction

The first block uses local exports. The chart requires Matplotlib and the tests import the harness dependencies.

```bash
/bin/bash -e -o pipefail <<'BASH'
python3 -SB benchmarks/harness/limit_report.py
python3 -B benchmarks/harness/limit_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_limit.py'
python3 -B -m unittest discover -s benchmarks/harness -p 'test_output_volume.py'
BASH
```

The historical text counts require the private focus and grouping directories and local transcript archive. Omit `--tokens` and use plain Python to skip the optional locally cached tokenizer.

```bash
/bin/bash -e -o pipefail <<'BASH'
uv run --offline --no-project --with tiktoken==0.14.0 python -B \
  benchmarks/harness/limit_history.py "${FOCUS:?}" "${BUNDLE:?}" --tokens
uv run --offline --no-project --with tiktoken==0.14.0 python -B \
  benchmarks/harness/trim_history.py "$FOCUS" "$BUNDLE"
uv run --offline --no-project --with tiktoken==0.14.0 python -B \
  benchmarks/harness/salient_history.py "$FOCUS" "$BUNDLE"
python3 -B -m unittest discover -s benchmarks/harness -p 'test_trim_diagnostics.py'
python3 -B -m unittest discover -s benchmarks/harness -p 'test_salient_trim.py'
BASH
```

A fresh run launches **24 paid workers** and uses the [same calibrated directories, Podman images and provider setup](harness-repair-bundles.md#reproduce-the-results). Set `LIMIT_EXISTING` to the private directory containing `experiment.json` and `frozen.json` to replay existing submissions and grades without model calls. The benchmark pins the earlier shared harness and uses the current limit scripts. Keep the private run directory and transcript archive for re-export.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
previous=$(cd "${PREVIOUS:?}" && pwd)
source_dir=$(cd "${REPAIRS:?}" && pwd)
work=$(mktemp -d)
echo "$work"
mkdir "$work/pin"
git archive 953033cb benchmarks/harness docs/harness-samples | tar -xf - -C "$work"
git archive 5eb3f7cf benchmarks/harness/{historical_suite.py,historical_repairs.json,swebench_bench.py} | tar -xf - -C "$work/pin"
git archive 208da386 skills/delegate benchmarks/harness/swebench_container_runtime.py | tar -xf - -C "$work/pin"
export PYTHONPATH="$work/pin/benchmarks/harness:$work/benchmarks/harness:$PWD/benchmarks/harness"
if [[ -n "${LIMIT_EXISTING:-}" ]]; then
  run=$(cd "$LIMIT_EXISTING" && pwd)
  grade=()
else
  run="$work/live"
  grade=(--grade)
  python3 -B -P -m limit_run "$previous" "$source_dir" "$run" --live --smoke --jobs 1
  python3 -B -P -m limit_run "$previous" "$source_dir" "$run" --live --jobs 4
fi
python3 -B -P -m limit_grade "$previous" "$source_dir" "$run" "$work/limit.csv" "${grade[@]}" --jobs 2
python3 -SB -P -m limit_report "$work/limit.csv"
BASH
```

### Verification checks

1. A missing result, incomplete pairing, grading failure or digest mismatch stops export. A zero-pass denominator leaves cost per pass undefined.
2. Tests cover a single altered character, missing receipts, impossible counts just beyond the tool count and a billion beyond it, duplicate launches and changed task prompts.
3. Before starting the rest of the batch I verified that the 6,000-character client actually clipped a result and that the receipt matched the displayed text.
4. The runner binds each attempt to its input, wrapper, receipt log, patch, worker data and transcript hashes. I checked every displayed tool result against the corresponding message in the request archive. Offline replay verifies the selected task and prompt pairs against the four public stock tables. Authenticating the original submissions requires the private archive.
5. The runner freezes all submissions before grading. Existing grades must match that frozen set and the grader version. Failed or incomplete runs cannot produce a complete table.
6. The historical replay describes text workers already saw. The new comparison uses measured provider usage. The optional tokenizer uses local files only. The public exports omit commands, output, patches and credentials.
7. I checked a missing client record, mismatched treatment and edited output. Each was rejected. The complete historical replay took about 4.7 seconds for text counts alone and 7.2 seconds with token counts on this Mac.
8. The 6,000-character treatment changes the actual text sent to the model. The offline checks do not remove any failed repairs from the cost comparison.
9. The selective replay checks the frozen inputs, command and result pairing, remaining requests and tool totals. Unknown or compound commands are left alone. Tests cover a substitution hidden in a directory change, incomplete warning sections and near matches. The replay took about nine seconds including tokenization. The filters alone took 0.6 seconds for all 15,858 results. An independent pass confirmed the same 135,797 bytes removed and unchanged counts of failure, error and traceback markers.
