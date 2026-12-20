# Four harnesses on historical repairs

18 December 2026 · [Source comparison](harness-leaderboard-source.md) · [Task calibration](harness-historical-repairs.md)

[432 attempts](harness-samples/four.csv) · [Manifest](harness-samples/four.json) · [Runner](../benchmarks/harness/four_run.py) · [Analysis](../benchmarks/harness/four_report.py)

**I would use minimal Pi for these test-backed Python repairs.** It matched FreeHand and OpenHands at 86 verified repairs and cost 18.9% less per success than FreeHand. Pi had the lowest spend in each of the three rounds. The evidence supports a cost advantage on this suite. It gives little reason to expect higher correctness. Production defaults remain unchanged.

| Worker | Verified | Issues passing 3/3 | Estimated spend | USD per verified repair | Median worker time |
|---|---:|---:|---:|---:|---:|
| Minimal Pi, Bash only | 86/108 | 28/36 | $1.7770 | $0.02066 | 73.7 s |
| FreeHand compact-both | 86/108 | 26/36 | $2.1916 | $0.02548 | 99.9 s |
| DeepSeek Harness 0.2.2-rc.1 | 83/108 | 24/36 | $2.0762 | $0.02501 | 81.9 s |
| OpenHands SDK 1.62.0 | 86/108 | 28/36 | $2.3814 | $0.02769 | 111.0 s |

Worker time includes checkout, startup, patch collection and cleanup, excluding hidden grading. The native adapters run inside the worker container and pay their own runtime startup costs. The host adapters pay for a Podman invocation per shell command. These timings describe this setup.

### Where the workers disagree

All four solved 30 issues at least once. On 24 issues every attempt passed. On five issues none passed, accounting for 60 of 91 unsuccessful attempts. The five were pytest 5840, Sphinx 7748 and 9229, and SymPy 20438 and 21930. These are the first cases I would investigate before tuning prompts. For example, nine of 12 attempts on SymPy 21930 passed five regression checks but still failed the complete gate.

Pi and OpenHands had identical per-issue pass counts. Two matched attempts differed in outcome, and just 21 of their 108 matched patch hashes were identical. Pi and FreeHand split their six disagreements evenly. One Pi trial on SymPy 20438 timed out at 900 seconds, counted as a failure and retained its $0.02476 spend. All other 431 patches applied, 341 passed and 90 failed at least one regression check. One of those 90 also failed preservation. No test edits were detected.

### Cost and uncertainty

| Worker | Requests | Tool calls | Cached input | Uncached input | Output incl. reasoning |
|---|---:|---:|---:|---:|---:|
| Minimal Pi | 2,018 | 2,746 | 56,326,010 | 5,259,146 | 1,365,252 |
| FreeHand | 2,475 | 3,002 | 74,069,230 | 6,248,186 | 1,720,237 |
| DeepSeek Harness | 2,227 | 2,978 | 72,954,576 | 5,911,301 | 1,617,779 |
| OpenHands | 2,402 | 2,931 | 82,406,248 | 7,305,499 | 1,730,583 |

All 9,122 requests were metered. The [local pricing function](../skills/delegate/scripts/telemetry.py) estimates $8.4262 total at $0.003 per million cached input tokens, $0.15 per million uncached input tokens and $0.60 per million output tokens. Per-success cost divides each worker's full spend by verified successes. Pi used fewer requests, fewer uncached tokens and fewer output tokens than every alternative. Tool counts include different native actions, including OpenHands finish calls.

Resampling 36 whole issues with replacement 20,000 times kept each issue's three rounds and four workers together. The descriptive 95% percentile intervals for Pi's savings per verified repair were 4.7–31.1% versus FreeHand, 7.2–26.0% versus DeepSeek Harness and 18.1–32.0% versus OpenHands. Point estimates were 18.9%, 17.4% and 25.4% respectively. These are separate comparisons without a multiple-testing adjustment. The sample is restricted to calibrated issues in four Python projects. The bootstrap cannot capture new model variation on a task where the observed pass counts matched.

## Design

The comparison covered 36 issues, three attempts per issue and four workers. Each block rotates the workers across four shuffled tasks. All receive the same source-only task and a 900-second budget. The two native harnesses run inside the task container. Minimal Pi and FreeHand compact-both run on the host with Bash inside the same type of container. The testbed uses the pinned ARM64 image, historical commit and offline grading from calibration. The native adapters use a read-only runtime volume. A host relay supplies Fireworks DeepSeek 1214 high through a local HTTP endpoint over Podman standard input and output. No provider credential enters the trial.

## Measurement and guard review

1. Missing usage, absent model identity, provider errors or missing worker output leave a failed or unpriced attempt. Never impute zero spend. Grader infrastructure failures remain unresolved.
2. A test edit, empty diff, timeout or failed worker cannot earn a pass. A larger number of passing tests cannot overcome any of these conditions.
3. Exercise the real route with a one-command trial on each worker. Confirm the working directory, Python environment, tool calls and billing. Use the existing historical grader in a separate container.
4. Bind the run to the task catalog, dataset digest, image IDs, historical code, adapters and schedule. Record dependency versions separately. A named volume alone does not establish immutable contents.
5. Keep patches, attempt status and grading output per trial. Inspect interrupted folders and archive failures before any retry. Preserve prior spend.
6. Report incomplete coverage, unmetered attempts and retries explicitly. A smoke run does not count toward the repair comparison.
7. Test a malformed provider response, wrong model, missing usage, edited tests and nonzero grader exits. Measure decision overhead separately from live inference.
8. Correct the adapter or data source on a mismatch. Do not relax the grading contract or delete failed attempts to improve the score.

## Reproduction

The runtime uses ARM64 Linux, Node 24.11.1, dsh 0.2.2-rc.1, uv 0.14.0, Python 3.12.16, OpenHands SDK and tools 1.62.0 and LiteLLM 1.105.7. The setup downloads transitive dependencies, so a fresh install can differ. The measured npm lock SHA-256 was `b50cba70f58960f53ea0811fe03cd8231b176c5da6b98807527e4087dfc6cd87`. The two native harnesses share the same Podman volume. The host adapters use the existing delegate installation. Run these setup commands only for a new volume.

```bash
/bin/bash -euo pipefail <<'SETUP'
podman volume create four-replica
podman run -i --rm --pull=never -v four-replica:/opt/arms 1bdcbfa32541 /bin/bash < benchmarks/harness/four_setup.sh
SETUP
```

From the repository root, with the local dataset, route, images and Podman machine available, the following commands print the schedule and run the offline tests. Add `--live --smoke` with a separate empty output directory to test model calls. Add `--live` alone to run the full experiment.

```bash
/bin/bash -euo pipefail <<'CHECK'
cd benchmarks/harness
python3 -B four_run.py /private/tmp/four-replica-run --volume four-replica
python3 -B -m unittest test_four test_historical_suite test_historical_results
CHECK
```

The original run stores local logs and patches in `/private/tmp/harness-four-1218/run`. To inspect partial coverage, use `/bin/bash -c 'python3 -B benchmarks/harness/four_report.py /private/tmp/harness-four-1218/run'`. The first smoke checks confirmed the same clean /testbed and Python 3.6.15 in Django 11400 on all four workers, one tool call each, with 9/9 provider requests metered. The schedule, relay fault and historical suites passed 24 tests. Rejecting a test edit took 108 ns per call at best over five batches of 10,000. The smoke and test setup costs are excluded from live repair costs.
