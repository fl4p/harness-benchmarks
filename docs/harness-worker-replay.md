# Worker cost per verified completion on 30 production assignments

17 December 2026 · [Attempts](harness-samples/worker-replay.csv) · [Manifest](harness-samples/worker-replay.json) · [Runner](../benchmarks/harness/worker_replay.py) · [Prior comparison](harness-worker-selection.md)

**Keep compact FreeHand high as the general coding worker.** With one fresh retry available it verified 10 of 21 code assignments at $0.137 per pass. Minimal Pi high verified 8 at $0.196. FreeHand high solved every task Pi solved plus two more. The difference in pass counts is uncertain. This experiment covers workers only. The reviewer recommendation stays with minimal Pi.

**Use FreeHand low when a task is cheap to verify and a miss is tolerable.** On code, low cost less on 17 of 21 first attempts and finished sooner on 16 compared with high. It used 31% less first-attempt spend and 22% less summed time, with 7 passes versus 8. After retries low saved only 5.8% per verified pass and missed two tasks high solved. Low passed all nine documentation checks at the lowest cost. There is too little evidence for automatic effort routing by file count. Requested medium tied high on final passes and cost 8% more per code pass.

**Avoid an automatic repeat of the same brief.** Of 54 blind retries, six recovered a failure, at $2.516 total or $0.419 per additional pass. On code the retry policy took the four settings together from 30 to 36 verified completions for 86% more spend. Ten assignments failed under every setting and absorbed $3.80 of $5.44 in code spend. After a failure I would send the failing check or narrow the interface contract before paying for another attempt. The [follow-up on the same 21 code tasks](harness-worker-recovery.md) measured feedback, Pi review and low-to-high escalation.

All 174 launches completed with 2,859 metered requests and $5.716 estimated model cost. The numbers below include unsolved tasks. The time columns sum launch durations and give the median duration per assignment, including retries.

## Code assignments

| Setting | First pass | First USD | Retries | Recovered | Final pass | Total USD | USD per pass | Total min | Median s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Pi high | 8/21 | $0.8529 | 13 | 0 | 8/21 | $1.5694 | $0.1962 | 169.2 | 381.1 |
| FreeHand low | 7/21 | $0.5470 | 14 | 1 | 8/21 | $1.0297 | $0.1287 | 132.0 | 261.2 |
| FreeHand medium | 7/21 | $0.7300 | 14 | 3 | 10/21 | $1.4756 | $0.1476 | 182.6 | 294.8 |
| FreeHand high | 8/21 | $0.7958 | 13 | 2 | 10/21 | $1.3665 | $0.1367 | 157.3 | 341.7 |

FreeHand low had the shortest median assignment time. Dividing all code time by verified completions gives 15.7 minutes for FreeHand high, 16.5 for low, 18.3 for medium and 21.1 for Pi. High recovered enough extra tasks to offset the slower median on this sample.

The two high-effort settings were much closer before retries. Both passed 8 tasks. FreeHand spent $0.0995 per pass and Pi $0.1066. With retries, FreeHand high spent 12.9% less in total and 30.3% less per verified pass. It used 29% fewer uncached input tokens on code (3.22 million versus 4.51 million) with almost identical output (1.28 million each).

## Including the nine documentation assignments

| Setting | First pass | First USD | Retries | Recovered | Final pass | Total USD | USD per pass | Total min | Median s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Pi high | 17/30 | $0.9170 | 13 | 0 | 17/30 | $1.6336 | $0.0961 | 182.4 | 212.1 |
| FreeHand low | 16/30 | $0.6061 | 14 | 1 | 17/30 | $1.0889 | $0.0641 | 144.9 | 201.1 |
| FreeHand medium | 16/30 | $0.8024 | 14 | 3 | 19/30 | $1.5480 | $0.0815 | 195.1 | 258.2 |
| FreeHand high | 17/30 | $0.8746 | 13 | 2 | 19/30 | $1.4453 | $0.0761 | 172.1 | 229.7 |

### Metered usage across all attempts

| Setting | Tools | Requests | Uncached input | Cached input | Output | Of which reasoning |
|---|---:|---:|---:|---:|---:|---:|
| Pi high | 885 | 674 | 4,641,728 | 41,735,506 | 1,353,525 | 971,225 |
| FreeHand low | 691 | 664 | 2,771,172 | 25,643,892 | 993,738 | 670,648 |
| FreeHand medium | 842 | 777 | 3,661,833 | 38,790,218 | 1,470,529 | 1,068,432 |
| FreeHand high | 869 | 744 | 3,390,763 | 38,970,446 | 1,366,281 | 990,356 |

## Does scope predict the best setting?

Each cell gives verified completions and total spend divided by completions. A dash means no completion. The scope labels were assigned before launch.

| Assignment scope | Pi high | FreeHand low | FreeHand medium | FreeHand high |
|---|---:|---:|---:|---:|
| Standalone code | 0/2 · — | 0/2 · — | 0/2 · — | 0/2 · — |
| Localized code | 6/12 · $0.1179 | 6/12 · $0.0763 | 7/12 · $0.1042 | 8/12 · $0.0771 |
| Multi-file code | 2/7 · $0.3959 | 2/7 · $0.2555 | 3/7 · $0.2080 | 2/7 · $0.3242 |
| Reference pages | 9/9 · $0.0071 | 9/9 · $0.0066 | 9/9 · $0.0080 | 9/9 · $0.0088 |
| Code excluding claims | 8/20 · $0.1918 | 8/20 · $0.1262 | 10/20 · $0.1440 | 10/20 · $0.1333 |
| Code excluding standalone | 8/19 · $0.1874 | 8/19 · $0.1211 | 10/19 · $0.1353 | 10/19 · $0.1265 |

The seven multi-file assignments include one extra success for medium on `grouped`. The two localized wins for high over low came from C++ decoders. Neither pattern is enough to generalize to other repositories. Both standalone assignments used strict Python return structures. Dropping them leaves the ordering by cost per pass unchanged.

### Paired results on code

Wins and losses count tasks solved by only one setting after retries. Negative cost changes favor the first setting. The intervals cover cost per verified completion.

| Comparison | Wins | Losses | Exact p | Cost change | 95% paired bootstrap |
|---|---:|---:|---:|---:|---:|
| FreeHand high vs Pi high | 2 | 0 | 0.5 | -30.3% | -55.9% to -6.9% |
| FreeHand low vs Pi high | 1 | 1 | 1 | -34.4% | -59.3% to +7.5% |
| FreeHand medium vs Pi high | 2 | 0 | 0.5 | -24.8% | -54.0% to +6.3% |
| FreeHand low vs FreeHand high | 0 | 2 | 0.5 | -5.8% | -27.8% to +50.6% |
| FreeHand medium vs FreeHand high | 1 | 1 | 1 | +8.0% | -28.6% to +53.4% |

Only two assignments distinguished high FreeHand from high Pi on completion. The cost interval favors FreeHand on this sample. Its size depends on the mix of assignments, and treating related tasks as independent can make the interval too narrow.

### Which tasks passed?

**1** means first try, **2** means retry, and **×** means neither attempt passed. All nine documentation assignments passed on the first attempt for every setting.

| Code assignment | Pi high | FreeHand low | FreeHand medium | FreeHand high |
|---|---:|---:|---:|---:|
| paper-grid | 1 | 2 | 1 | 1 |
| reverse-title | 1 | 1 | 1 | 1 |
| paper-export | 1 | 1 | 2 | 2 |
| mlcc-powers | 1 | 1 | 1 | 1 |
| powers | × | × | × | × |
| spec-rows | × | × | × | × |
| grouped | × | × | 1 | × |
| tier | × | 1 | 2 | 1 |
| units | × | × | × | × |
| white | × | × | × | × |
| lattice | × | × | × | × |
| covered | × | × | × | × |
| definition | × | × | × | × |
| caption | 1 | 1 | 1 | 1 |
| split | 1 | 1 | 1 | 1 |
| bms-jk | × | × | × | 2 |
| bms-daly | 1 | × | 2 | 1 |
| bms-ant | × | × | × | × |
| summary | × | × | × | × |
| effort | 1 | 1 | 1 | 1 |
| claims | × | × | × | × |

## What was replayed

I selected 30 distinct worker launches from 24 November through 17 December 2026 for which a repository snapshot and an offline acceptance check could be reconstructed. The first 27 came from confirmed Claude subagent calls. Three came from the delegate log and its saved local briefs. The log by itself had only 17 production worker starts and omitted task text. Each assignment contributes **one** observation per setting. The second attempt is part of the retry policy.

These are reduced versions of real assignments. I rewrote the briefs to remove machine paths, sensitive context and operations such as deployment. Some assignments supplied several fixes and I chose one slice. The selection favors work with reconstructible checks, and nine pages came from one documentation batch. This sample cannot estimate the average production success rate. The exercise differs from the [clean sweep on 15 small problems](harness-worker-selection.md).

| Work | Count | Starting point and acceptance |
|---|---:|---|
| dsdig Python repairs | 14 | Git parent of each fix, source package and syntax check. Three baseline tests plus selected regression methods from the fix run separately with dsdig dependencies. No corpus PDFs. |
| dsdig refactor | 1 | Move named helpers and constants while preserving the original definitions, module imports and line limit. Uses AST comparisons and sandboxed imports. |
| Fugu C++ protocol decoders | 3 | Remove one decoder body from `0d58ab4a` and supply the protocol contract. Compile and run the original host tests outside the worker tree. These checks cover decoding, not hardware. |
| Vibe reporting tools | 3 | Two empty Python modules and one existing CLI. Selected original unittest checks for statistics, pairing and formatting. No raw production data. |
| Fugu reference pages | 9 | One page per assignment before `a7184091`, including one page from a larger brief. Check preserved key/default rows, grouping, enum placement where specified, example syntax, a console example and paired fences. Editorial quality and firmware behavior are outside this rubric. |

The historical reference for the charger page also changed a default description. The telemetry page added a duplicate row. I normalized both references to the original rows for this narrower assignment. The new report task `claims` specified counts by verdict, but the historical tests expect a nested `counts` mapping. Several submissions used equivalent flat counts. Treat this as a strict compatibility result. The `summary` task also failed on unexpected tuple or mapping shapes as well as missing token counts. The sensitivity calculations remove `claims` and then both standalone assignments including their retries.

## How to read the comparison

- Fireworks Standard DeepSeek `deepseek-v4p1-flash-1214`, offline Bash, no memory, one isolated Git tree per attempt. Identical brief, files and allowed edits within each assignment. FreeHand used `compact-both`. Minimal Pi used its native prompt. The benchmark calls the production runtime directly so it can also request medium without changing the route policy. The relay checks the requested setting on each request. The [effort study](harness-effort.md) explains why medium may map to high internally.
- The runner shuffled task order by seed and rotated the four settings within each block of four assignments. Jobs overlapped. Batches of 14, 13 and 3 tasks started at different times with concurrency limits of 12, 6 and 4. Each setting got the same eligibility for a second, fresh attempt from the original files after a failed check. No worker saw prior patches, test code or failure messages. There was no worker deadline. This measures a blind retry, not a critique and revision loop.
- The denominator counts distinct assignments passing all checks within the allowed attempts. The numerator sums **all** attempts, including failed and unresolved ones. The fixed [estimate](harness-costs.md) per million tokens is $0.15 uncached input, $0.003 cached input and $0.60 output. Reasoning is included in output. The provider did not supply a bill in the recorded metrics. Parent selection, grading and maintenance reviews are excluded.
- Time sums metered launcher seconds. It includes child tool execution and excludes external grading, queueing between attempts and parent setup. The benchmark ran on a busy Mac with overlapping jobs. All three runner processes loaded the scratch fix before the [Apple command lookup optimization](harness-delegation.md#xcode-cache-writes-from-the-sandbox). Large absolute times may reflect tool startup and contention. This batch cannot measure the end-to-end gain from that later change.
- The paired bootstrap resamples whole assignments 10,000 times with both settings and all retries together. Intervals are descriptive. A shared repository or a common documentation batch can correlate results. An exact two-sided sign test uses only assignments where one setting solved the task and the other did not. There was one initial draw per setting. Small subgroup results are exploratory.

## Reproduction

The [attempt CSV](harness-samples/worker-replay.csv) and [manifest](harness-samples/worker-replay.json) contain metrics and fingerprints. Recompute the public tables locally with Python 3 and the standard library.

```bash
/bin/bash -c 'python3 -B benchmarks/harness/worker_replay_report.py docs/harness-samples/worker-replay.csv'
```

[Fixtures](../benchmarks/harness/worker_replay_cases.py) and [additional assignments](../benchmarks/harness/worker_replay_more.py) use local Git objects from Vibe, Fugu and dsdig. The [runner](../benchmarks/harness/worker_replay.py) and [independent grader](../benchmarks/harness/worker_replay_audit.py) require this Mac's sandbox, Python environments, Xcode and configured delegate clients. The default calibrates without provider calls. Only `--live` starts paid work. A new run uses the installed launcher and fresh model draws. Use the same task set for all four settings.

```bash
/bin/bash <<'BASH'
set -eo pipefail
umask 077
ulimit -c 0
d=$(mktemp -d "$HOME/.local/state/delegate/replay.XXXXXXXX")
runner=benchmarks/harness/worker_replay.py
python3 -B "$runner" "$d" -j 3
printf 'Calibrated archive %s\n' "$d"
# Paid. These limits reproduce the submission groups. Lower them on a busy host.
python3 -B "$runner" "$d" --batch 1 -j 12 --live & repairs=$!
python3 -B "$runner" "$d" --batch 2 -j 6 --live & mixed=$!
python3 -B "$runner" "$d" --batch 3 -j 4 --live & reports=$!
wait "$repairs"
wait "$mixed"
wait "$reports"
python3 -B benchmarks/harness/worker_replay_audit.py "$d" "$d/results.csv"
python3 -B benchmarks/harness/worker_replay_report.py "$d/results.csv"
BASH
```

For an offline regrade on the original Mac, use the private archive at `~/.local/state/delegate/workers.4ZFBke49` as the first argument of `worker_replay_audit.py` and a fresh CSV path as its second. The archive contains the per-attempt worktrees. It requires the local delegate log.

## Verification and limitations

1. A launch without complete usage, a nonempty final answer or an expected retry prevents export. An ungradable submission receives no completion credit. The [auditor](../benchmarks/harness/worker_replay_audit.py) checks the source fingerprint and independently re-executes grading in a fresh directory.
2. Missing tests, extra files outside the allowed scope, unchanged trees and failed subtests cannot earn credit. An early scorer could replace a failing subtest with a passing parent event. I corrected this and recalibrated. Three bad baselines then showed more failed checks. All three still failed overall. The final grading used the stricter rule.
3. Every starter failed a selected acceptance check and every reference passed before launch. The runner requests the same model for all settings. All runs must match the benchmark flag, route, prompt fingerprint, parent, no-memory setting and retry link. A role is a routing label. It cannot certify the returned work.
4. The manifest binds task fingerprints, tests, references, grading scripts and CSV. Worker source trees and answers stay private. The reference checks were written for the historical fixes and sometimes require exact interfaces. Passing this subset cannot establish full feature correctness.
5. The auditor replays each saved submission, checks the recorded verdict and reconciles each run against the private event log. A mismatch stops the export. An interrupted launch directory is preserved for inspection. Starting a new batch does not erase the old one.
6. This is a reduced replay. The code used in the original worker processes predates the Git and Python startup change in `b61e35d6`. The current manifest identifies the regrading implementation. [Scratch measurements](harness-delegation.md#disposable-scratch-space-on-macos) cover the separate launcher change.
7. [Negative controls](../benchmarks/harness/test_worker_replay.py) reject altered effort and retry links, incomplete meters, impossible counts, an unknown assignment, non-binary success values and a late pass following a failed subtest. They check that failed work contributes to cost. All 175 harness tests and 82 launcher tests passed.
8. The Pi reviewer flagged the original public reader's weak task and pass validation, incomplete pairing labels and a missing constants check in the refactor. I fixed all three and rechecked the historical refactor. The stricter grader preserves all four correct submissions. Three single-attempt regrades on `paper-grid` took 4.27, 2.30 and 2.11 seconds including sandboxed tests.

A separate Pi reviewer recomputed the primary totals, retries, pass counts, paired comparisons and recommendations from the exported CSV and found no material discrepancy. This cross-check covers the arithmetic. The replay and source checks establish the route and grading evidence.
