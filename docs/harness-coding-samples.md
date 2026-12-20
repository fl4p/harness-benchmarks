# Coding workers on four small tasks

16 December 2026 · [Harness tuning and proxy benchmark](harness-tuning.md)

## Python repair and extension

**FreeHand finished the Astra repair faster. Four-tool Pi was competitive on the extension.** Both used substantially less cumulative input than the larger harnesses. For example, on the initial cache extension attempts Pi used 9,687 tokens and FreeHand used 10,652. Codex used 133,855, of which 122,577 were cache reads. Billing depends on the route and cache rates.

![Passing Python trials with Astra at medium effort](harness-samples/python.png)

The [reproduction guide](../benchmarks/harness/README.md) includes the four fixtures and commands. The [Python CSV](harness-samples/python-results.csv) records individual attempts, including setup errors. The table shows passing runs only. Separate numbers in a cell are individual observations in run order.

| Model | Harness | Repair seconds | Repair input | Extension seconds | Extension input |
|---|---|---:|---:|---:|---:|
| DeepSeek Ultrafast | FreeHand | 3.5 | 9,012 | 16.1 | 50,940 |
| DeepSeek Ultrafast | FreeHand + rules | 3.8 | 10,866 | 9.5 | 21,718 |
| Opus 5.5 | FreeHand | 24.4 | 17,362 | 28.5 | 10,681 |
| Opus 5.5 | FreeHand + rules | 23.8 | 15,842 | 24.4 | 8,217 |
| Astra 6.3 | FreeHand | 21.7 / 20.8 | 6,651 / 6,511 | 32.9 / 30.6 | 10,652 / 8,880 |
| Astra 6.3 | FreeHand + rules | 22.3 | 8,383 | 31.3 | 10,466 |
| Astra 6.3 | Pi minimal | 26.8 / 30.3 | 9,970 / 13,767 | 28.7 / 31.6 | 9,687 / 10,013 |
| Astra 6.3 | Pi configured | 56.4 | 85,995 | 48.4 | 95,586 |
| Astra 6.3 | Claude Code | 53.2 | 161,566 | 38.3 / 36.1 | 72,189 / 71,632 |
| Astra 6.3 | Codex | 40.0 / 42.3 | 116,377 / 118,213 | 46.0 / 35.8 | 133,855 / 93,809 |

### What passed

- **[Repair three Python utilities](../benchmarks/harness/repair/task.md).** I recovered the starting code and seven original tests from the December 8–10 FreeHand trial transcript, line 246. I made the duration grammar explicit and added three independent checks for interval merging, cache eviction and invalid durations. The baseline failed nine of ten tests.
- **[Extend the LRU cache](../benchmarks/harness/expiry/task.md).** The new problem starts from a working cache and adds a clock and per-entry expiration. Two visible tests cover legacy behavior. Four grading tests exercise deadlines, replacement, reclamation before eviction, zero capacity and nonpositive lifetimes. The baseline passed the two original checks and failed the four extension checks.

The runner grades copied source separately with unchanged tests. The worker starts with the visible tests. The harnesses have different filesystem access, so this is not a guaranteed blind benchmark. Test success does not prove behavior beyond the cases checked. The public file names and small changes make these tasks easier than large-repository debugging.

### Measurement limits

The first FreeHand sweep ran the two Python tasks with three models, both with and without search guidance. All 12 patches passed. The two Ultrafast repairs finished in under four seconds. The expiration feature took 9.5–16.1 seconds with Ultrafast. Each condition has just one trial in this sweep.

Astra ran at medium effort in all four harnesses. The two Pi profiles are distinct. Claude Code used the local Responses adapter described in the [Astra comparison](harness-tuning.md#astra-across-four-harnesses). Codex reports shell commands separately in the CSV because file edits can occur outside shell calls. Additional runs during runner validation appear as separate observations. Concurrency and startup caches varied.

Four early configured Pi starts failed before inference when extensions could not create scratch files or inspect the temporary root. I changed the sandbox to provide a writable per-trial temporary directory and metadata access to its parent. I also corrected the grader's handling of macOS `/tmp` aliases and regraded the saved submissions. I stopped two Claude Code repair repeats on the first upstream request. One received no content for 205 seconds. The retry received an event after 2.2 seconds but the first response remained incomplete at 148 seconds. The traces do not isolate the cause. The successful 53.2-second run came first. Overall, 27 of 33 Python starts produced passing submissions, four failed during Pi setup and two were interrupted.

## FreeHand on two C++ coding tasks

**All eight runs passed.** DeepSeek 1214 Ultrafast finished the parser repair in 13–16 seconds. Opus 5.5 used fewer tools and fewer total input tokens in every matched run. Both tasks named the source file, so these results tell us about focused edits. They say little about discovering where an unfamiliar bug lives.

![Eight passing runs. A long search for C++ headers accounts for most of the slowest run.](harness-samples/timing.png)

### Results

Each row is one fresh FreeHand 0.1.3 worker. DeepSeek used Fireworks Ultrafast at max effort, Opus used the subscription shim at medium. Both used non-login Bash. Off and On denote absence or presence of the bounded-search instructions. Seconds include worker testing and exclude independent grading.

| Task | Model | Rules | Wall | Model time | Bash | Other | Requests | Tools | First input | Total input | Output | Reasoning |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Repair | Ultrafast | Off | 13.19 | 6.73 | 5.89 | 0.57 | 7 | 7 | 1,312 | 26,599 | 3,515 | 2,151 |
| Repair | Ultrafast | On | 16.31 | 10.08 | 5.63 | 0.60 | 9 | 11 | 1,430 | 53,351 | 5,419 | 3,235 |
| Repair | Opus | Off | 29.07 | 24.40 | 3.94 | 0.73 | 4 | 3 | 1,851 | 11,702 | 2,121 | — |
| Repair | Opus | On | 34.77 | 26.02 | 8.01 | 0.74 | 5 | 4 | 2,029 | 15,812 | 2,120 | — |
| Extension | Ultrafast | Off | 131.59 | 15.18 | 116.12 | 0.29 | 8 | 7 | 1,332 | 65,622 | 9,099 | 5,428 |
| Extension | Ultrafast | On | 33.73 | 24.66 | 8.75 | 0.32 | 16 | 15 | 1,452 | 207,454 | 17,052 | 11,475 |
| Extension | Opus | Off | 45.13 | 41.05 | 3.32 | 0.75 | 4 | 3 | 1,892 | 15,526 | 4,059 | — |
| Extension | Opus | On | 43.34 | 38.96 | 3.47 | 0.92 | 4 | 3 | 2,072 | 15,881 | 3,864 | — |

**The rules increased cumulative input in all four pairs.** On the extension, Ultrafast with the rules used 207k input tokens versus 66k without them. The 131.59-second control spent 114.5 seconds in one `find` across developer tool directories looking for standard headers. All four extension workers encountered a compilation failure in their own checks. Giving workers a working build command would address that problem directly.

Total input includes cache hits. Fireworks reports reasoning within output. The Anthropic adapter does not expose a reliable reasoning split. Rounding can affect timing sums. With one observation per condition and overlapping runs, these data do not establish an expected speedup or a dollar-cost ranking.

### Independent grading

1. **Parser repair.** Used the repository's [original task](../agent-benchmark/problems/fugu-strntof-oob/fix-task/task.md) and source. Its [existing grader](../agent-benchmark/problems/fugu-strntof-oob/fix-task/run_eval.sh) failed on the unchanged fixture and passed on the reference solution and all four submissions. Only `src/util.cpp` changed in each source tree.
2. **Queue extension.** Started with the [repaired two-buffer header](../agent-benchmark/problems/fugu-scope-bufsel-underflow/fix-task/gold/scope_ring.h) from the earlier benchmark. The [new task](harness-samples/queue-task.md) asks for a bounded FIFO with 2–256 buffers and compatibility with legacy callers. Each submission passed the [original regression test](../agent-benchmark/problems/fugu-scope-bufsel-underflow/fix-task/run_eval.sh) and the [additional queue test](harness-samples/queue.cpp). The latter compares against a FIFO at sizes 2, 3, 7, 255 and 256, including wraparound, zero lengths, full and empty cases and preservation of positions. Clang rejected sizes 1 and 257 by static assertion in every submission. The baseline passed the legacy tests and lacked the new API. The new checks were written after launch and kept outside worker directories.

Workers saw only their isolated source copy and task, with network disabled for shell commands. Each of the 53 Bash calls passed through the sandbox wrapper. The first independent grading attempt could not create the grader's temporary directory under the macOS sandbox. I directed `mktemp` in the scratch copies to the permitted directory and reran the original tests unchanged. All 57 worker requests were checked using FreeHand trace verification. Raw session and grading files were temporary under `/tmp/fh-code.0YhJe3EN/`. These public firmware fragments are small samples, and prior exposure to the original source is possible.
