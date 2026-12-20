# Reproduce the worker benchmark

Run these commands from the vibe root on macOS. The [measurements](../../docs/harness-tuning.md) and [coding results](../../docs/harness-coding-samples.md) are local observations. New trials have fresh session IDs, can hit different caches and share machine and provider load. The runner reproduces the tasks and measurement method. Results will vary.

## Quick start

The [dsdig Python sample](#dsdig-python-sample) adds four standalone curve-processing repairs with independent test data.

For the four-model, 45-task FreeHand comparison see [worker tuning](#worker-tuning-and-independent-problems) and [Luna and GLM](#gpt-6-luna-and-glm-53-flash). For the 450-attempt follow-up see [the randomized suite](#randomized-suite). The four-task pilot uses `run.py`.

The default run checks only the initial fixtures. It invokes no model. It uses `uv` to install pytest 9.2.0 into a temporary directory, which can require network access. The C++ checks need Xcode command line tools. The Python path is `/opt/homebrew/bin/python3`. Use Python 3.11 or newer.

```bash
python3 -B benchmarks/harness/run.py --tasks repair expiry parser queue
```

All four lines should end in `baseline fail`. This is the expected result for incomplete starting code. The runner stops if a baseline passes or a grader cannot run. A separate local calibration checked that all four graders accepted completed solutions.

Live mode calls external models, consumes quota and lets the workers execute code. Use trusted local projects and model accounts. To compare Astra at medium effort on the two Python tasks, run

```bash
python3 -B benchmarks/harness/run.py --live --tasks repair expiry \
  --clients freehand freehand-rules pi pi-full claude codex --model astra
```

Start with `--clients pi --tasks repair` for one run. The defaults are one trial per combination, sequentially. `--jobs 3` allows three concurrent trials. `--repeat 2` repeats the matrix in the same order. Keep load and order in mind when interpreting timing.

`--effort {low,medium,high,xhigh,max}` overrides the reasoning effort for FreeHand and Pi. The runner rejects it for Claude Code and Codex. It also rejects `xhigh` for Pi with `ultra`, because Pi's Fireworks route maps no xhigh level and would raise it to max without saying so. Without the flag each model keeps the effort listed below. Both Pi arms also run `--model luna` through the same Codex login as Astra. For example:

```bash
python3 -B benchmarks/harness/run.py --live --model luna --effort xhigh \
  --tasks repair expiry --clients freehand pi pi-full --repeat 2
```

The FreeHand search comparison uses the [same instructions](search.md) in each rules arm. The unmodified arm gets the task and common setup instructions. For the other coding models, run

```bash
python3 -B benchmarks/harness/run.py --live --model ultra --tasks repair expiry parser queue
python3 -B benchmarks/harness/run.py --live --model opus --tasks repair expiry parser queue
```

## Model and harness setup

- **Astra** uses `gpt-6.3-astra` at medium. Sign into Codex using its normal CLI. The adapters use an existing unexpired login at `~/.codex/auth.json`. Pi receives a temporary auth file containing an access token and no refresh token. Normal exit removes that file. Credentials and raw traces must stay private.
- **GPT-6 Luna** uses `--model luna` in the pilot or `tune.py luna` in the tuning study. The FreeHand client uses the same Codex login as Astra. Luna keeps the normal top-level instructions and uses medium effort unless the experiment requests low.
- **GLM-5.3-Flash** uses `--model glm` in the pilot or `tune.py glm` in the tuning study. The FreeHand client requires `FIREWORKS_API_KEY` and uses the standard `accounts/fireworks/models/glm-5p3-flash` route with high effort unless the experiment requests low.
- **FreeHand 0.1.3** expects the [non-login Bash patch](../../freehand/non-login-shell.patch) and the interpreter beside the resolved `freehand` executable. The [timing wrapper](meter.py) checks for `/bin/bash -c`, wraps the Bash tool with macOS sandbox-exec and timestamps model and tool intervals. It uses private FreeHand methods and may need updating for another release.
- **Fireworks** needs `FIREWORKS_API_KEY` for `ultra` and `direct` (DeepSeek V4.1 Flash 1214 max) or `kimi` (Kimi K3.1 Pro medium). Minimal Pi also accepts `--model ultra` for coding tasks. Its temporary custom provider and FreeHand both use Chat Completions at the Fireworks inference endpoint. **Anthropic** needs `BENCH_ANTHROPIC_BASE_URL` for `opus` and `fable` (5.5 and 5.2 medium). The subscription shim uses the default placeholder. For a different trusted endpoint supply `BENCH_ANTHROPIC_KEY`. **Neon** needs `GOOGLE_CLOUD_PROJECT` and Google application-default credentials for Vertex.
- **Pi 1.10.0** uses four tools and no extensions in `pi`. The `pi-full` arm uses this Mac's package settings, instructions and extensions. The `pi-lean` arm reproduces [pi-worker](../../pi-worker/README.md): its worker rules, its filtered settings and only the guard and `bash-background` extensions. It can start local services. Its results depend on that installation.
- **Claude Code 2.1.329** uses a fresh config and a [temporary loopback adapter](bridge.py) for text and tool calls through Codex Responses. The adapter buffers each model turn before emitting Anthropic events, and checks the actual upstream model. It implements only the benchmark subset. It does not expose a general model proxy.
- **Codex CLI 0.177.4** runs ephemeral with user config ignored. Its shell command count omits edits and other non-shell tools. Its final usage lacks per-request timing and initial input in this mode. The earlier proxy report obtained additional data from saved rollouts.

## Tasks and isolation

`repair` restores the previous Python utilities fixture. `expiry` extends a working LRU cache. Both include visible tests and separate grading cases. Files ending in `.py.txt` become Python source only inside temporary workspaces. `parser` uses the repository's firmware repair fixture. `queue` extends the repaired scope header and must pass the old and new tests. The C++ graders use an explicit sandbox-local scratch path.

The optional proxy investigation runs in this repository. Supply a **sanitized**, pre-install Pi provider list with all real credentials removed. Use an empty registry for a smoke test with a different starting context.

```bash
fixture_dir=$(mktemp -d)
printf '%s\n' '{"providers":{}}' > "$fixture_dir/models.json"
python3 -B benchmarks/harness/run.py --live --tasks proxy --fixture "$fixture_dir/models.json" \
  --clients freehand freehand-rules pi pi-full claude codex
```

The proxy trial reports `manual`. Inspect the final response for the intended subscription shim, both key modes and captured upstream evidence. A successful process exit does not prove a correct answer. The current launcher uses stricter writes and per-session temporary directories than the original trial. The local adapter selects Astra regardless of the model name in an incoming Claude Code request.

Shell isolation differs by harness. FreeHand coding commands and independent grading run offline. Pi and Claude use a macOS file policy plus their own client behavior. Codex uses its own workspace-write mode for samples and read-only for the proxy. The scripts do not provide a hostile-code security boundary or guarantee blind evaluation. Local clients can access other machine state. For untrusted workers use a disposable machine.

## Reading the results

The first line prints a private temporary directory. Each live trial has its own subdirectory, worker logs and candidate source. `results.json` contains per-trial summaries. Wall seconds cover process startup through exit and exclude independent grading. Input includes cache reads. Reasoning can be unavailable or already counted in output. The Anthropic adapter leaves it null. Model time includes network and queueing. Tool sums can include overlapping calls. FreeHand's first-event total is a latency measure, not isolated prompt processing.

Missing measurements stay absent. Crashes, invalid results, altered tests or a failed grader produce a nonzero run status. Inspect the trial's `errors`, `log` and `grade/grading.log` locally. Keep failures in any overall assessment. Recompute statistics from complete runs grouped by task, model and harness, separating controls from the rules arm.

## Grader checks

- **Missing input and failure behavior.** Missing source, altered visible tests, test collection failure, incomplete instrumentation and client errors cannot produce a pass. A missing metric is unavailable. The open proxy question always requires human review.
- **Calibration and regressions.** On this Mac both Python baselines failed. A known passing patch for each task passed, a deleted candidate returned invalid source, a modified test returned tests changed, and an empty module returned unverified. These cases cover the intended failure and more severe input loss. Grading a valid candidate took 354 ms for repair and 340 ms for expiry, excluded from worker time.
- **Preconditions and source of truth.** Fresh workspaces are prepared from the fixtures beside this runner and the original C++ benchmark. Source submissions are copied into a separate grading directory with the original tests. The runner invokes pytest or clang and checks completion, including the legacy C++ checks. The extra queue tests also require two compile-time rejections. Errors in scratch paths were fixed by correcting the paths, keeping the checks enabled.
- **Persistence and provenance.** The runner uses fresh task directories and no verdict cache. Keep the runner, fixture and test revisions together with any results you compare. No previous pass is reused when code or inputs change. The CSV in the report is a historical snapshot, not an input to the runner.

## Randomized suite

The [paired runner](paired.py) schedules **30 Python problems × 5 routes × 3 attempts**. Each block contains one attempt for every route on every problem. The queue is shuffled inside each block with one seeded random generator. At most 12 workers run at once. A worker can start the next block while the previous block is finishing. Each attempt gets a separate directory and a 180-second process timeout.

| Model | Effort | Clients | Endpoint |
|---|---|---|---|
| GPT-6.3 Astra | medium | FreeHand, minimal Pi, Codex | Codex Responses |
| DeepSeek V4.1 Flash 1214 Ultrafast | max | FreeHand, minimal Pi | Fireworks Chat Completions |

**The original 450 attempts used plain FreeHand.** Every FreeHand trial started with a fresh `FREEHAND_HOME`. Its `AGENTS.md` contained only the shared working rules for Bash, the isolated directory, Python, tests and a brief summary. These workers did not load the user's global FreeHand instructions or the [bounded-search prompt](search.md). The separate `freehand-rules` condition appends the search prompt.

Use the installations above, an existing Codex login and a private `FIREWORKS_API_KEY` environment variable. The suite itself uses the standard library. Run the following from the repository root. The first command only exercises graders. The second launches the full batch and consumes provider quota.

```bash
python3 -B benchmarks/harness/paired.py
python3 -B benchmarks/harness/paired.py --live --jobs 12 --seed 20261216
```

Set `root` to the private directory printed after calibration. During execution, the status command exports a partial `results.csv`. After an interruption use the resume command with the original seed and concurrency. The runner locks the batch, compares the recorded source and fixture hashes, versions and job plan, preserves recorded attempts, marks incomplete directories unverified and launches only unstarted attempts. A nonzero exit is expected if any attempt fails. Check the actual counts before using results.

```bash
python3 -B benchmarks/harness/paired.py --status "$root"
python3 -B benchmarks/harness/paired.py --live --resume "$root" --jobs 12 --seed 20261216
```

After the batch finishes, [the exporter](paired_export.py) reads private artifacts locally, reruns the graders and replays token and timing extraction. It checks the source manifest, the 450 scheduled trial directories, the aggregate usage and the removal of temporary Pi auth files. It checks the requested FreeHand model and effort in the trace and the Pi model and thinking setting in its session. Native Codex exposes aggregate usage, including `cache_write_input_tokens`, and the CLI invocation pins the model and effort. The exporter maps that field to `cache_write` in `audited.csv`. Leave raw sessions private.

```bash
python3 -B benchmarks/harness/paired_export.py "$root" --sensitivity
```

The optional `--sensitivity` check reruns the `domain-errors` submissions with invalid strings only. The original held-out check also supplied `None`, which Python's integer parser rejects with `TypeError`. The prompt asks for invalid decimal integers and leaves non-string inputs implicit. The exporter prints this post hoc comparison separately and keeps the original scores in the CSV.

### Task design and grading

- [Localized repairs, feature work and diagnosis](paired_tasks.py) include a variant of the earlier interval repair and the LRU expiration problem. Five diagnosis tasks require an answer file identifying the faulty source file, observed value and expected value. Their score covers these fields and unchanged source. It does not evaluate the prose explanation.
- [Bug localization and multi-file refactors](paired_extra.py) test small packages, with between two and four production modules. [Debugging tasks](paired_tests.py) each start with a visible failing assertion. Related concepts recur across groups, including text decoding, time zones and allocation. This is a small synthetic suite.
- All clients receive byte-identical starter files, task text and common working rules for a given problem. The worker sees `test_public.py`. Grading creates two fresh copies of the submitted Python source and optional `answer.json` after the client exits. One runs the original public assertions, the other the held-out assertions. Each has an eight-second timeout and an offline macOS sandbox. Native harness instructions, client tools, network permissions, shell startup and caching can differ. The grading process is isolated from siblings and from the repository. This setup cannot guarantee blindness against a worker deliberately searching outside its directory.
- Both checks must finish with status zero and emit a fresh completion marker. Missing source or edited tests are invalid. An incomplete grader result cannot pass. Client exceptions and timeouts remain explicit unsuccessful attempts. The preflight tests every starter against its hidden check, all reference solutions against both checks, and every case with missing source and with a changed public test. A further interval-task calibration gave failures for empty or syntactically invalid code, an invalid verdict for a missing module and an unverified verdict for early `SystemExit(0)`. Calibration took 1.66 seconds for 30 cases before the live run. In a separate sample of ten submissions, replaying both checks took 58–104 ms each. Grading time is excluded from `wall_s`.
- Archive [the manifest](../../docs/harness-samples/paired-manifest.json) and [the audited CSV](../../docs/harness-samples/paired-results.csv) together. The manifest includes pairing, shuffle order and hashes of the runner, timing wrapper, fixtures, hidden tests and reference solutions. The exporter replays stored submissions without new model calls. No failed attempt is replaced with a successful retry.

### December 16 audit

The original 450 attempts finished in 572.55 seconds with no setup errors or timeouts. All 450 passed the public checks. Of these, 434 also passed the held-out checks. Fourteen submissions failed `domain-errors` and two failed `iso-week` by omitting the leading zeros in a four-digit year. All 15 `domain-errors` submissions passed the separate string-only sensitivity check. The runner returned status 1 because the original grading included failures.

Replaying the full batch took 11.12 seconds and reproduced all grades and recorded metrics. The audited table adds Codex's cache write field. All 450 reported zero cache writes. No temporary Pi auth file remained. Each of the 180 FreeHand session prompts included the common rules and none included the bounded-search heading. A check of logged tool arguments for obvious paths to other trials, benchmark sources and hidden tests found no matches. This check can miss indirect access.

### FreeHand prompt comparisons

See the [worker comparison](../../docs/harness-paired.md) and [FreeHand recommendations](../../docs/freehand-search.md). The following live commands are independent follow-ups. Run them sequentially under the same environment as the 450-run suite.

```bash
python3 -B benchmarks/harness/paired_search.py --live
python3 -B benchmarks/harness/repo_search.py --live
python3 -B benchmarks/harness/focused.py --live
```

- [Search supplement](paired_search.py) repeats the 180 FreeHand trials with [search.md](search.md) appended. Its audit checks that each completed worker's actual task text contains the prompt once. The audit also repeats all grades and the string-only sensitivity check. The program returns status 1 when submissions fail. The [manifest](../../docs/harness-samples/search-manifest.json) and [CSV](../../docs/harness-samples/search-results.csv) keep separate order IDs 451–630.
- [Source lookup](repo_search.py) checks 36 definitions on the pinned local Pi revision. The offline command without `--live` verifies the targets against the Git archive. The live version copies 1,143 tracked TypeScript files per trial using macOS copy-on-write, denies source edits and checks three ordered path, symbol and value triples per answer. The grader runs outside the worker. All 48 attempts are shuffled together. No Python repair test is involved. See [manifest](../../docs/harness-samples/repo-manifest.json) and [CSV](../../docs/harness-samples/repo-results.csv).
- [Interleaved rerun](focused.py) shuffles plain FreeHand, search and a short direct-read instruction together per repeat on five fixes, five extensions and five localization tasks. It uses the original grader. FreeHand tools alone get metadata access to the immediate parent directory. Offline probes check the original `ls -la` failure, the repaired exit code, and denial of parent file reads, sibling reads and parent writes under both policies. The archived [manifest](../../docs/harness-samples/focused-manifest.json) and [CSV](../../docs/harness-samples/focused-results.csv) are separate from the original suite.

Each command prints a private directory. The supplemental CSV names there are `results.csv`, `repo-results.csv` and `focused-results.csv` respectively. The 450-run exporter produces `audited.csv`. For a new experiment keep its data in a separate directory and preserve the original measurements. In a separate checkout with those four files copied to the linked CSV names, or using the archived CSVs here, regenerate the summary tables and chart as follows. No model calls are needed.

```bash
python3 -B benchmarks/harness/test_pricing.py
python3 -B benchmarks/harness/paired_stats.py
python3 -B benchmarks/harness/prompt_stats.py
python3 -B benchmarks/harness/paired_cache.py
uv run --no-project --with pillow python -B benchmarks/harness/paired_plot.py
uv run --no-project --with pillow python -B benchmarks/harness/prompt_plot.py
```

For a new request-level cache table, use `paired_cache.py --root "$root" --extra "$search_root"` with the original 450 and subsequent 180 private directories and their corresponding CSVs. The script reconciles per-request input, read and output totals before export. The preview without those arguments uses the archived table. A missing per-item attribution leaves the status length unknown. The cache projection omits boundaries that require missing attribution.

[Pricing](price.py) handles missing counters explicitly. The offline tests include impossible cache counts, far-tail values, unrecognized routes, lost usage, billed failures, ties and the small-sample sign test. The analysis checks unique task, worker and repeat combinations. No inference results are cached as passing. Regenerate price and statistics tables after changing rate assumptions. The source of the rates and write assumptions is the [cost report](../../docs/harness-costs.md).

### Interpretation and checks for the follow-ups

Each supplemental grader uses fresh results. Partial input, missing trials and inconsistent counters prevent a complete cost comparison. The first supplement's replay took 8.58 seconds, matched 180 grades and confirmed the exact search text in all 180 prompts. Its five misses were all on the non-string parser case and passed the string-only sensitivity check. The original grades remain in the table. The lookup grader evaluates ordered triples directly. Reversing the entries or changing a value failed the comparison in all 48 submissions. Rereading route, effort, usage and answers from the saved sessions took 0.70 seconds. The tests and prices use separate source files, so retain the code and manifests alongside exported results.

## Astra prompt cache comparison

The original worker comparisons predate [the provider patch](../../freehand/astra-prompt-cache.md). A rerun with the installed FreeHand will use the new adapter. The live [cache comparison](cache_trial.py) runs two copies in isolation, changes only the model launcher import path and checks the outgoing instruction placement before exporting session totals. Set up copies of the patched FreeHand 0.1.3 installation and reverse the provider patch on the control copy only. This experiment uses Astra at medium effort through the existing Codex login. It uses no Fireworks credits.

```bash
/bin/bash <<'BASH'
set -euo pipefail
umask 077
py="$HOME/.local/share/uv/tools/freehand-ai/bin/python"
pkg="$("$py" -I -c 'from pathlib import Path; import freehand; print(Path(freehand.__file__).parent)')"
patch_file="$PWD/freehand/astra-prompt-cache.patch"
copies="$(mktemp -d /tmp/fh-cache-copies.XXXXXXXX)"
for arm in control candidate; do
    mkdir "$copies/$arm"
    cp -R "$pkg" "$copies/$arm/freehand"
done
(cd "$copies/control/freehand" && git apply --reverse --check "$patch_file" && git apply --reverse "$patch_file")
python3 -B benchmarks/harness/cache_trial.py "$copies"
python3 -B benchmarks/harness/cache_trial.py "$copies" --live
BASH
```

The live command writes 60 records in the printed private directory. Add `--smoke` to select just the two CSV-parser attempts. The worker profiles live outside these isolated homes. The archived [results](../../docs/harness-samples/cache-results.csv) use the [recorded hashes](../../docs/harness-samples/cache-manifest.json) from before the model-specific session selector was installed. New repetitions use the selector in both copies if present. It has no profile file in the fresh benchmark home.

## Astra cache reuse on the second request

Run [cache_profile.py](cache_profile.py) with the [provider and worker profile patches](../../freehand/README.md) installed. Both arms use the same installed runtime. Each isolated home gets a profile for Astra 6.3 medium, either empty or the [coding instructions](astra-coding.md). The default command validates the sandbox and records the intended run size without calling the model. The live comparison uses the Codex login and runs one shuffled pair on each of 30 Python tasks. The smoke pair is separate.

```bash
python3 -B benchmarks/harness/cache_profile.py
python3 -B benchmarks/harness/cache_profile.py --smoke --live
python3 -B benchmarks/harness/cache_profile.py --live
```

The runner prints the private output directory. It replays grading, verifies the adapter layout and profile in the trace, and checks cache counts against session totals. Only export `manifest.json` and `profile-results.csv`. The latter includes `second_read` for tokens reused on request two, and `fresh` for total input minus cache reads across the session. See the [cache audit](../../docs/harness-cache-audit.md#second-request-reuse).

## Worker tuning and independent problems

The [worker tuning comparison](../../docs/harness-worker-tuning.md) uses FreeHand 0.1.3, the cache and profile patches above, and the same isolated Bash runner as the paired experiments. [tune.py](tune.py) creates one directory per invocation, randomizes all task × setting combinations within each of three repetitions, and uses an independent worker home for every attempt. Keep the 15 [new tasks](tune_tasks.py) out of development runs. Running with no `--live` flag only calibrates the test fixtures and checks the sandbox.

```bash
python3 -B benchmarks/harness/tune.py astra original
python3 -B benchmarks/harness/tune.py ultra new
python3 -B benchmarks/harness/tune.py astra smoke --live
python3 -B benchmarks/harness/tune.py ultra smoke --live
python3 -B benchmarks/harness/tune.py astra original --jobs 10 --seed 6101 --live
python3 -B benchmarks/harness/tune.py ultra original --jobs 6 --seed 6102 --live
```

Use a dedicated `FIREWORKS_API_KEY` for isolated provider charges if available. [tune_meter.py](tune_meter.py) also labels every Fireworks call with a unique project per batch. These headers are logged privately and verified. The meter makes `status_line` a recognized setting for the worker process. Stock FreeHand 0.1.3 ignores this field when reading user config. Do not rely on the config alone.

For each printed directory, set `batch` to that directory. Run the audit after the last worker exits. The statistics command expects a full three-repeat batch, so skip it for smoke runs.

```bash
python3 -B benchmarks/harness/tune_audit.py "$batch"
python3 -B benchmarks/harness/tune_stats.py "$batch/tuned.csv"
```

The audit recomputes the plan and source hashes, rebuilds requests with FreeHand, checks the exact model and effort, checks the prompt and status messages on the wire, compares response counters against the session summary and grades submitted files in fresh sandboxes. Attempts with failed transmissions followed by a completed response retain the full elapsed time. The export flags missing usage on failed transmissions. A missing successful response, an unreconciled trace, or an unverified grade stops the export. Keep the raw directories private. The manifest and audited CSV contain the reproducible settings and measured outcomes.

Freeze the top two flags printed for each original batch before running the new problems. Pass their plus-separated names to `--combo` on the new batch. All original settings are rerun alongside that pair, with three attempts per task. The [study](../../docs/harness-worker-tuning.md) records the exact combinations. Reuse the audit and statistics commands for each new directory.

The selected settings for this run were `brief+low` for Astra and `batch+quiet` for Ultrafast. To replay those comparisons, run

```bash
python3 -B benchmarks/harness/tune.py astra new --jobs 10 --seed 7101 --combo brief+low --live
python3 -B benchmarks/harness/tune.py ultra new --jobs 6 --seed 7102 --combo batch+quiet --live
```

For offline analysis, the four archived CSVs include all graded attempts and the matching manifests include the run order, fixture and source hashes. Regenerate the summary and plot from the repo root. Only the plot requires Matplotlib.

```bash
python3 -B benchmarks/harness/tune_stats.py docs/harness-samples/tune-*.csv
python3 -B benchmarks/harness/tune_plot.py
```

## GPT-6 Luna and GLM-5.3-Flash

Run the same [45-task study](../../docs/harness-worker-models.md) on the two added models. Model names are pinned for reproducibility. The direct-read profile is used for GLM and the coding profile for Luna. Development runs take one model, five settings and three repetitions on 30 problems. For GLM, the launcher explicitly includes `reasoning_effort` in `request_extra`. The built-in adapter emits only a thinking toggle for the Fireworks `5p3` spelling. The audit checks both the toggle and effort in every request.

```bash
python3 -B benchmarks/harness/tune.py luna smoke --live
python3 -B benchmarks/harness/tune.py glm smoke --live
python3 -B benchmarks/harness/tune.py luna original --jobs 10 --seed 6103 --live
python3 -B benchmarks/harness/tune.py glm original --jobs 16 --seed 6104 --live
```

Audit the two original batches and run the statistics command as above. The two selected flags are combined with a plus sign. A new run can select a different pair. Historical manifests preserve the original source hashes. A private run requires its matching runner revision for a full replay. The offline comparison reads audited exports across revisions and checks their task fingerprints and price calculations.

Both 30-problem runs selected batch tools plus status off. These were the evaluation commands.

```bash
python3 -B benchmarks/harness/tune.py luna new --jobs 10 --seed 7103 --combo batch+quiet --live
python3 -B benchmarks/harness/tune.py glm new --jobs 16 --seed 7104 --combo batch+quiet --live
```

Audit the two new directories as above. The expected number of scored attempts per model is 450 on the first set and 270 on the second. Retain the printed manifests and audited CSVs together. The original-run and new-run outputs use `tune-<model>-<sample>-manifest.json` and `tune-<model>-<sample>.csv` in the archive. Keep independent repetitions in separate directories so the original archive stays intact.

For offline checks and regeneration using all four models, run

```bash
python3 -B benchmarks/harness/test_worker_routes.py
python3 -B benchmarks/harness/test_pricing.py
python3 -B benchmarks/harness/model_comparison.py --plot
```

The [comparison script](model_comparison.py) reads all eight tables under `docs/harness-samples` and exports `worker-models.csv` plus an optional Matplotlib plot. Pass `--data PATH` for another directory of exports. It checks row order, sample identity, repeat coverage and prices before summarizing. The original [two-model plot](tune_plot.py) still reproduces that report.

The updated audit distinguishes an out-of-range Bash timeout rejected before launch from a missing sandbox event. It requires the argument, matching tool result ID, rejection text and sequence of tool events. Each rejected invocation still counts as a call. It also distinguishes recovered server errors from rate limits and interrupted streams. `incomplete_usage` indicates that a failed transmission did not report usage. A completed response without usage still fails the audit.

## dsdig Python sample

The [four-task results](../../docs/harness-worker-models.md#dsdig-python-sample) use a separate sample named `dsdig`. Each Python repair gets a public chart and a distinct held-out chart plus small edge cases. The bundled [numeric fixtures](dsdig.json) come from the matched-48 Astra and Fable Python predictions. No network, source images, NumPy or separate dsdig checkout is needed to run the exercises. The existing macOS harness prerequisites apply.

Run a local calibration first. It requires each starter to fail hidden grading and each reference solution to pass both test sets. The next command regenerates the chart and summary from the archived CSVs and manifests.

```bash
python3 -B benchmarks/harness/tune.py luna dsdig --jobs 4 --seed 8103
python3 -B benchmarks/harness/model_comparison.py --dsdig --plot
```

For a live comparison, run the four commands concurrently in separate terminals with the same credentials as the worker tuning study. Each runs the baseline only, three randomized blocks of four problems. Each prints a private output directory.

```bash
python3 -B benchmarks/harness/tune.py astra dsdig --jobs 4 --seed 8101 --live
python3 -B benchmarks/harness/tune.py ultra dsdig --jobs 4 --seed 8102 --live
python3 -B benchmarks/harness/tune.py luna dsdig --jobs 4 --seed 8103 --live
python3 -B benchmarks/harness/tune.py glm dsdig --jobs 4 --seed 8104 --live
```

Run `python3 -B benchmarks/harness/tune_audit.py RUN_DIR` on each directory. Store the resulting `tuned.csv` and `manifest.json` in a fresh directory as `tune-MODEL-dsdig.csv` and `tune-MODEL-dsdig-manifest.json` using the four short model names above. Pass that directory to `model_comparison.py --dsdig --plot --data DIR`. The output files are `worker-dsdig.csv` and `worker-dsdig.png`.

### Fixture provenance

[export_dsdig.py](export_dsdig.py) pins the authenticated December 3 export, checks prediction hashes and pairs traces by chart ID and curve label. Trace A is Astra and trace B is Fable. The dsdig scorer computes differences relative to B, or normalizes A for the diode task. Neither model prediction serves as physical ground truth. The [exercise definitions](dsdig_tasks.py) include the extra boundary tests. The original source archive and dsdig worktree are needed only to verify the export.

```bash
set -o pipefail
~/dev/pv/ee/datasheet-chart-digitizer/.venv/bin/python -B benchmarks/harness/export_dsdig.py | cmp - benchmarks/harness/dsdig.json
```

## Historical dsdig repairs

The [historical study](../../docs/harness-history.md) tests production code repairs in FreeHand. This sample is separate from the four numeric exercises. It needs the local Git history of `~/dev/pv/ee/datasheet-chart-digitizer`, its installed `.venv` and the same FreeHand installation and credentials as the worker tuning study. The default command is offline. It reads committed objects with Git, leaving the dsdig checkout alone.

```bash
python3 -B benchmarks/harness/test_history.py
python3 -B benchmarks/harness/history_run.py
```

[history_cases.py](history_cases.py) specifies the issue text, commit and test selectors. [history_fixtures.py](history_fixtures.py) extracts the parent package, pins the selected regression methods and loads the package from the temporary directory first. The runner calibrates all 20 tasks against both revisions. Each old revision must pass three smoke tests and fail at least one hidden test. Each fixed revision must pass every selected test. Collection errors, missing methods, skips and timeouts cannot pass.

For the live run, provide the existing Fireworks and Codex credentials. Keep the computer awake with its lid open. The 24 slots are shared across models. A full run starts 240 workers, each with a fresh project copy and an eight-minute deadline.

```bash
caffeinate -is python3 -B benchmarks/harness/history_run.py --seed 9101 --jobs 24 --live
```

Use the printed private output directory as `RUN_DIR`. The audit verifies the runtime, source digests, task schedule, model settings, request traces, tool events and per-call accounting. It copies only production Python changes into clean grading directories. Public and held-out pytest runs are separate. A nonzero worker exit or missing evidence requires investigation.

```bash
python3 -B benchmarks/harness/history_audit.py RUN_DIR
```

If sleep interrupted the run, use `python3 -B benchmarks/harness/history_recover.py RUN_DIR` to list affected assignments. Only if it lists interruptions, append `--jobs 8 --live` to repeat those assignments. Then audit with `--recovery RECOVERY_DIR` using the second printed path. Originals remain in place. The audit requires a one-to-one match between the recorded clock gaps and the replacement plan.

Copy the audited `history.csv` and `manifest.json` into a fresh directory as `history.csv` and `history-manifest.json`. Keep any `interrupted.csv` separately. Use `--data DIR` below to summarize that directory. Without it the command rebuilds the published tables and figure offline from the repository exports.

```bash
python3 -B benchmarks/harness/history_report.py --plot
```

The [summary](../../docs/harness-samples/history-summary.csv), [task results](../../docs/harness-samples/history-tasks.csv) and [paired comparisons](../../docs/harness-samples/history-contrasts.csv) include all scored attempts. Private transcripts and candidate source trees stay outside the repository.

### DeepSeek 1214 Standard follow-up

The separate Fireworks batch takes the 60 Ultrafast assignments in their original order. It sends the same max effort, worker prompt and status settings to `accounts/fireworks/models/deepseek-v4p1-flash-1214`. Supply `FIREWORKS_API_KEY` in the environment. The Standard run needs no Codex credentials.

```bash
caffeinate -is python3 -B benchmarks/harness/history_run.py --standard --live --jobs 24 --seed 9101
python3 -B benchmarks/harness/history_audit.py STANDARD_RUN_DIR
```

In the directory with the original exports, put the new audited `history.csv` and `manifest.json` under the names `history-standard.csv` and `history-standard-manifest.json`. Rebuild the five-route chart and tables with the following command. Append `--data DIR` to use your own directory.

```bash
python3 -B benchmarks/harness/history_report.py --standard --plot
```

The report writes `history-combined*` files separately. It checks the assignments, runtime, task and test fingerprints, settings, accounting and shared code. It accepts a common runner version or the original pair of recorded versions that introduced the Standard option. A private run still requires its exact runner for raw trace verification. Keep each batch's original source and manifest together.

### Interleaved DeepSeek 1214 efforts and deadlines

[Effort study](../../docs/harness-effort.md) · [Runner](effort_run.py) · [Offline analysis](effort_report.py)

Use the same macOS host dependencies as the historical suite and supply `FIREWORKS_API_KEY` for the live run. The runner calibrates the 20 issues offline by default. With `--live` it starts 360 trials in 24 shared slots. Each repetition shuffles the issues and then shuffles the six route and effort settings within each issue. Each trial has a fresh FreeHand home and a 900-second limit.

```bash
python3 -B benchmarks/harness/effort_run.py
caffeinate -is python3 -B benchmarks/harness/effort_run.py --live --jobs 24 --seed 9104
python3 -B benchmarks/harness/history_audit.py RUN_DIR
```

Replace `RUN_DIR` with the printed private path. Add `--watch` to grade submissions as workers finish. Keep the runner and metering sources unchanged until the audit completes. It checks the hashes, schedule, test coverage, request bodies, tool launches, timings and usage, then tests the patches in clean sandboxes. A partial progress log cannot certify a complete run. The historical sleep recovery command is only for the eight-minute runs.

To analyze another audited run, copy its `history.csv` and `manifest.json` into an empty directory as `effort.csv` and `effort-manifest.json`. Append `--data DIR` to the following command. Without that option the script regenerates the local tables and plot from the archived exports.

```bash
python3 -B benchmarks/harness/effort_report.py --plot
python3 -B -m unittest discover -s benchmarks/harness -p 'test_effort.py'
```

The report uses the worker exit time to count submissions that later passed the grader by 120, 240, 480 and 900 seconds. Only the last deadline physically stops workers. The other thresholds describe completed submissions and cannot measure whether an unfinished edit would already have passed. Costs use all reported usage over the full 15-minute window.

## Worker queues and a single review round

[Results](../../docs/harness-fleet.md) · [Queue runner](fleet_run.py) · [Paired runner](loop_run.py) · [Review audit](loop_audit.py)

Use the historical suite's macOS setup plus Pi, Node and the local Claude project memory. Only live commands need `FIREWORKS_API_KEY`. Each live command incurs provider charges. Keep its private output directory and runner versions intact through audit. Run the two batches sequentially. In the following commands replace `QUEUE_DIR` and `PAIR_DIR` with the respective printed paths.

```bash
python3 -B benchmarks/harness/fleet_run.py
caffeinate -is python3 -B benchmarks/harness/fleet_run.py --live --seed 9106
python3 -B benchmarks/harness/fleet_report.py --audit QUEUE_DIR

python3 -B benchmarks/harness/loop_run.py
caffeinate -is python3 -B benchmarks/harness/loop_run.py --live --jobs 24
python3 -B benchmarks/harness/loop_report.py --audit PAIR_DIR
```

The queue runner tries 45 short tasks at each of five limits, then reverses the order. The paired runner checks both Bash sandboxes and session continuation with a simulated provider, then calibrates the archived Python issues. The live comparison requires a successful provider handshake and a known-good and known-bad review before it starts 72 pairs. Use `--live --probe` for the six-request provider check alone. There is no worker deadline in this comparison. The separate grading process retains its 45-second per-test-suite limit.

Inspect [memory selection](loop_launch.py) before replaying. This Mac's project memory link and index, the project guidance and the global checklist must be present. The live prompts include those excerpts. The manifest records hashes so an altered memory snapshot can be distinguished from the original. The temporary provider accepts only the expected user prompts, Bash tool and model settings. An authorization token scoped to the local relay replaces the provider key in each CLI. Each reviewer receives just the issue, public result and source diff. The second worker turn uses `-c` if the reviewer requests changes, the response is inconclusive, or the public check fails or finds no change.

The two audit commands export separate CSVs and manifests under the private run directories. Keep memory, raw traces, session logs and candidate trees private. The offline commands below regenerate summaries and the figure using the sanitized inputs under `docs/harness-samples/`. Each report also accepts `--data DIR` to analyze an alternate exported dataset.

```bash
python3 -B benchmarks/harness/fleet_report.py
python3 -B benchmarks/harness/loop_report.py
python3 -B benchmarks/harness/fleet_plot.py
python3 -B -m unittest discover -s benchmarks/harness
```

## Bash batching

[Results and limitations](../../docs/harness-batching.md) · [System prompt](batch_run.py) · [Opening requests](batch_probe.py) · [Audit](batch_audit.py)

The offline report reads the archived CSVs and manifests. The mock CLI tests use the installed Pi and FreeHand, with a synthetic local provider. They do not consume model quota.

```bash
python3 -B benchmarks/harness/batch_report.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_batch.py'
```

For new runs use the same local setup and private memory as the review experiment. Use the actual private paths in place of the directory placeholders. The following three commands are offline. The history export requires the original audited review directory, including its private traces.

```bash
python3 -B benchmarks/harness/batch_audit.py history LOOP_DIR
python3 -B benchmarks/harness/batch_probe.py
python3 -B benchmarks/harness/batch_run.py
```

Live runs require a working Fireworks account with available quota and `FIREWORKS_API_KEY`. The two commands with `--live` incur charges. The first sends 432 opening prompts and runs no proposed commands. The second runs up to 144 coding workers. Both leave the installed defaults unchanged. Keep their respective printed output directories private.

```bash
caffeinate -is python3 -B benchmarks/harness/batch_probe.py --live
python3 -B benchmarks/harness/batch_audit.py frames FRAMES_DIR
python3 -B benchmarks/harness/batch_report.py --only frames --data FRAMES_DIR

caffeinate -is python3 -B benchmarks/harness/batch_run.py --live --jobs 24
python3 -B benchmarks/harness/batch_audit.py experiment BATCH_DIR
python3 -B benchmarks/harness/batch_report.py --only experiment --data BATCH_DIR
"$HOME/.local/share/uv/tools/freehand-ai/bin/python" -B benchmarks/harness/batch_reads.py BATCH_DIR
```

The December run recovered all 53 interrupted pairs. For a similar interruption, use `batch_audit.py partial BATCH_DIR` to validate HTTP 412 failures and identify complete pairs before starting recovery. Once access returns, the following commands validate the original design and repeat both sides of missing pairs in the same order. Only the second command sends requests. Then run the complete experiment audit, report and read replay above. The recovery script requires the original private directory. The sanitized CSVs alone cannot resume a run.

```bash
python3 -B benchmarks/harness/batch_resume.py BATCH_DIR
caffeinate -is python3 -B benchmarks/harness/batch_resume.py BATCH_DIR --live
```

## Bash command descriptions

[Results](../../docs/harness-bash-schema.md) · [Transcript analysis](../../docs/harness-transcript-analysis.md)

Rebuild the summaries and chart offline from the archived data. The tests exercise FreeHand locally with a simulated provider.

```bash
python3 -B benchmarks/harness/transcript_analysis.py
python3 -B benchmarks/harness/schema_report.py
python3 -B benchmarks/harness/schema_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_schema.py'
```

For fresh trials use the same setup as the Bash batching study. Only the live step incurs provider charges and requires `FIREWORKS_API_KEY`. It runs 72 pairs with no review or overall worker deadline. Both arms use the installed system prompt. The benchmark changes the Bash arguments only in the worker process. Set `SCHEMA_DIR` below to the private directory printed by the live command.

```bash
python3 -B benchmarks/harness/schema_run.py
caffeinate -is python3 -B benchmarks/harness/schema_run.py --live
python3 -B benchmarks/harness/schema_report.py --audit SCHEMA_DIR
```

For an interrupted run, pass `--resume SCHEMA_DIR` to the live runner after the prior process exits. It retains complete pairs and archives incomplete directories before rerunning both assignments. The audit writes sanitized exports in that directory. Use `schema_report.py --data SCHEMA_DIR` to regenerate the summaries from them. Keep session directories, frozen memory and raw traces private.

## Pi system prompt in FreeHand

[Comparison by repetition and issue](../../docs/harness-pi-system.md)

Rebuild the tables and chart from the archived CSVs and manifests. The last command also runs Pi and FreeHand locally against a mock provider.

```bash
python3 -B benchmarks/harness/prompt_report.py
python3 -B benchmarks/harness/trial_consistency.py
python3 -B benchmarks/harness/consistency_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_prompt_trial.py'
```

For fresh measurements use the same local setup as the Bash batching study. The first command captures the minimal Pi system message, checks both variants against FreeHand's stock Bash tool and calibrates the tests. Only the second command sends paid requests. Both arms use FreeHand for all 72 pairs with no review or overall deadline. Set `PROMPT_DIR` to the private directory printed by the live run.

```bash
python3 -B benchmarks/harness/prompt_run.py
caffeinate -is python3 -B benchmarks/harness/prompt_run.py --live
python3 -B benchmarks/harness/prompt_report.py --audit "$PROMPT_DIR"
```

After an interruption, stop the old runner before using `prompt_run.py --live --resume "$PROMPT_DIR"`. It preserves finished pairs and restarts both workers for incomplete pairs. Keep memory, sessions and traces private. The audit replays submissions and writes four `pi-system*` files in the private directory. Use `prompt_report.py --data "$PROMPT_DIR"` to recalculate that run's summaries. To recompute the comparison, copy the earlier `loop`, `batch` and `schema` CSVs and manifests into the same directory and pass `--data "$PROMPT_DIR"` to the last two reporting scripts. They require the same tasks, user prompts, memory, model and effort.

Audit a private run with the source files recorded in its manifest. For the December 16 prompt run, an unrelated Pi profile was added to the shared `run.py` during execution. The audit used a private copy of the runner tree with `run.py` from Git blob `dd7d17d5c076f1e47069b51ac4fff712312ee2c5`, matching the launch hash. No source restoration is needed to read the archived exports.

## FreeHand-specific instructions

[Results](../../docs/harness-adapted.md) · [Prompt](adapted_run.py) · [Eight new cases](adapted_holdout.py)

Use the sanitized records to recalculate the results for each set and the combined sample. The local tests also require the dsdig Git history and installed clients.

```bash
python3 -B benchmarks/harness/adapted_report.py
python3 -B benchmarks/harness/adapted_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_adapted.py'
```

For fresh measurements use the Pi prompt experiment setup. Each worker uses FreeHand with its stock Bash definition. The original 24 issues use 24 concurrent pairs and the eight new issues use eight. Both sets run three randomized rounds. Only the commands with `--live` send paid requests. Set `ORIGINAL_DIR` and `NEW_DIR` to the respective private directories printed by those commands.

```bash
python3 -B benchmarks/harness/adapted_run.py
python3 -B benchmarks/harness/adapted_holdout.py --jobs 8
caffeinate -is python3 -B benchmarks/harness/adapted_run.py --live
caffeinate -is python3 -B benchmarks/harness/adapted_holdout.py --jobs 8 --live
python3 -B benchmarks/harness/adapted_report.py --audit "$ORIGINAL_DIR"
python3 -B benchmarks/harness/adapted_report.py --audit "$NEW_DIR" --holdout
```

Resume an interrupted run with the same live command plus `--resume` and its private directory once the runner exits. Each audit requires the benchmark sources recorded at launch and checks the runtime, stock system prompt, Bash schema, effort and memory against `pi-system-manifest.json`. To combine fresh results privately, place that reference manifest and both audited `adapted-{original,new}.csv` files with their `-manifest.json` companions in one directory and run `adapted_report.py --data DIRECTORY`. Leave raw sessions and memory private.

## Decision instructions in FreeHand

[Results and instructions](../../docs/harness-decisions.md) · [First-response design](../../docs/harness-samples/clause_first.md)

Use the historical experiment setup, Python with NumPy and the measured FreeHand version. The first two reports below rebuild the opening tests from public counts in a scratch directory. The third rebuilds the repair tables from the local exports.

```bash
out=$(mktemp -d)
python3 -B benchmarks/harness/clause_report.py docs/harness-samples/clause_first.csv --out "$out"
python3 -B benchmarks/harness/clause_split_report.py docs/harness-samples/clause_split.csv --out "$out"
python3 -B benchmarks/harness/decision_report.py
python3 -B benchmarks/harness/decision_context.py
python3 -B benchmarks/harness/clause_tests.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_decision.py'
```

For fresh measurements the first three commands below use the local mock provider. The two opening experiments request 576 and 384 responses and execute no generated command. The repair trial runs 128 sequential pairs across 24 concurrent slots, with no review or overall deadline. The three bits in each trial ID indicate omission of the context paragraph, the edit rule and the grouping rule, in that order. The stock control is `000`.

```bash
python3 -B benchmarks/harness/clause_run.py
python3 -B benchmarks/harness/clause_split.py
python3 -B benchmarks/harness/decision_run.py
```

Set `DECISION_DIR` to the private directory printed by the third command. Run the preflight against the two earlier repair manifests before paying for the new batch. It checks fixtures, prompts, memory and runtime. The live runner uses the same calibrated directory and checks for drift on resume. The three commands using `--live` incur provider charges and require `FIREWORKS_API_KEY`.

```bash
python3 -B benchmarks/harness/decision_report.py --preflight "$DECISION_DIR" &&
  caffeinate -is python3 -B benchmarks/harness/decision_run.py --live --resume "$DECISION_DIR"
caffeinate -is python3 -B benchmarks/harness/clause_run.py --live
caffeinate -is python3 -B benchmarks/harness/clause_split.py --live
```

Store the private paths printed by the two live opening runners as `FIRST_DIR` and `SPLIT_DIR`. For an interrupted opening experiment add `--resume` and its private directory to the original live command after the runner has exited. Repeat the same repair command to resume it. The repair trial preserves complete pairs and archives incomplete pairs before restarting both members. Use the same frozen launch files and reference manifests for the audit.

```bash
python3 -B benchmarks/harness/clause_report.py "$FIRST_DIR" --out "$FIRST_DIR"
python3 -B benchmarks/harness/clause_split_report.py "$SPLIT_DIR" --out "$SPLIT_DIR"
python3 -B benchmarks/harness/decision_report.py --audit "$DECISION_DIR"
python3 -B benchmarks/harness/decision_context.py --audit "$DECISION_DIR"
```

## Removing only the editable context advice

This follow-up compares stock FreeHand (`base`) with the exact four-sentence deletion (`trim`). Both keep the image guidance. These are variants `11` and `01` from the [opening experiment](../../docs/harness-samples/clause_split.md). Each issue receives a pair in each order. The schedule balances the first worker across issues within each round. The primary metric is total estimated spend divided by the number of drafts passing both public and hidden tests.

Use the same historical fixture setup and installed runtime as the decision experiment. To rebuild the aggregate tables from the local data, run the following commands at the repository root.

```bash
python3 -B -m unittest discover -s benchmarks/harness -p 'test_advice.py'
python3 -B benchmarks/harness/advice_report.py
```

To collect fresh data, run `python3 -B benchmarks/harness/advice_run.py` first. The offline probe checks the two messages and tool definitions, calibrates all 32 issues and compares them with the decision reference manifest. Set `ADVICE_DIR` to the private directory it prints. The live command uses `FIREWORKS_API_KEY` and incurs provider charges for the model check and 128 full repairs across 24 concurrent slots. Repeat the command with the same directory after an interruption to keep complete pairs and rerun incomplete pairs. Preserve the runner, dependencies and grading files for replay.

```bash
caffeinate -is python3 -B benchmarks/harness/advice_run.py --live --resume "$ADVICE_DIR"
python3 -B benchmarks/harness/advice_report.py --audit "$ADVICE_DIR"
```

The audit grades the submitted files independently and writes redacted tables in the private directory. The offline report checks the registered design, assignment sequence, data and analysis hashes, prices, grades and usage. Interrupted requests without usage stay marked. When this happens the report also compares only the pairs with complete usage.

## Pi and compact FreeHand on the same issues

The [runner](compact_run.py) compares minimal Pi, stock FreeHand, compact FreeHand, compact plus the edit rule, and compact plus both decision rules. Use the same dsdig fixture setup and Claude memory as the decision experiment. Keep the four local reference manifests for the decision, Pi system prompt and two adapted prompt runs. The runner verifies the frozen model, runtime, task and memory hashes before launch.

To reproduce the tables from the local data, run these offline commands from the repository root.

```bash
python3 -B -m unittest discover -s benchmarks/harness -p 'test_compact.py'
python3 -B benchmarks/harness/compact_report.py
```

For fresh data, run `python3 -B benchmarks/harness/compact_run.py` to probe both clients with a mock provider and calibrate all 32 issues. Set `COMPACT_DIR` to its printed private directory. Only the live command below uses paid inference. It requires `FIREWORKS_API_KEY`, makes a route check and runs 480 independent workers. Keep the launch files and manifests unchanged for replay.

```bash
caffeinate -is python3 -B benchmarks/harness/compact_run.py --live --resume "$COMPACT_DIR"
python3 -B benchmarks/harness/compact_report.py --audit "$COMPACT_DIR"
```

The three rounds each queue five drafts together per issue. Dispatch positions rotate within issues. Up to 32 drafts can run concurrently. There is no overall deadline or review round. Repeat the live command after an interrupted run exits to archive incomplete attempts and resume missing drafts. Audit the entire run after completion. The [auditor](compact_audit.py) checks actual prompts and tool schemas, reconciles each tool launch and independently replays public and hidden tests. The redacted results go into the private directory. The offline analysis pairs variants within each issue and repetition, includes failed drafts and also reports comparisons restricted to fully metered pairs when usage is missing.
