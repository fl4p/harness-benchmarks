# When to revise a FreeHand worker's patch

17 December 2026 · [Launcher usage](harness-delegation.md#one-automatic-pytest-revision) · [Earlier recovery study](harness-worker-recovery.md) · [Offline report](../benchmarks/harness/revision_report.py) · [Follow-up on test timing and Pi review](harness-worker-disclosure.md)

**Start low for frequent repairs with reliable checks. Keep the patch and give high one revision when a concrete failure remains.** Both starting efforts finished at 11/21 on the archived tasks. Low first saved 10% there. On 17 fresh tasks with a second regression both workflows finished at 10/17, with low first costing 17% less. These are small, related samples. Keep high as the general default for work with weak verification.

**A single green public test was a poor stopping rule.** All 40 fresh submissions passed the visible test and only 15 passed the complete suite. The most useful improvement here was a second example that exercised different behavior. The new launcher option is opt-in. It checks one selected file and permits one revision. It never promotes a passing public check to a verified production outcome.

## 1. High revision after a low first attempt

[16 new revisions](harness-samples/revision-manual.csv) · [Original launches](harness-samples/worker-recovery.csv) · [Runner](../benchmarks/harness/revision_manual.py)

I reused all 16 failed low patches, verified their fingerprints and supplied a short human-written symptom to a high worker. The comparison includes every original attempt, including the five low and six high successes that needed no retry. The high-first figures come from the earlier experiment.

| Initial effort | First pass | Recovered | Final | USD | USD/pass | Summed min | Tools |
|---|---:|---:|---:|---:|---:|---:|---:|
| Low | 5/21 | 6/16 | 11/21 | 0.9031 | 0.0821 | 63.7 | 620 |
| High | 6/21 | 5/15 | 11/21 | 1.0027 | 0.0912 | 71.3 | 621 |

The low-first workflow gained `grouped` and lost `tier` against high first. Exact paired p = 1.0. The new revisions alone used $0.2797, 207 tools and 19.8 minutes, or $0.0466 per recovery. First attempts and continuations ran at different times, with subsequent launcher updates. This is a comparison of completed workflows, with different patches and sometimes different feedback.

One diagnostic was imprecise. On `spec-rows` I reused the high attempt's description of selecting the maximum on a dash-placeholder row. The low attempt failed the same test method on a different row with a value label. Both revisions failed. Omitting that task leaves 11/20 for each at $0.0741 per pass for low first and $0.0796 for high first. The historical `units` exception mismatch and `claims` interface ambiguity remain as [previously documented](harness-worker-recovery.md#why-the-ten-earlier-assignments-failed-every-attempt).

## 2. Fresh repairs with automatic pytest checks

[40 initial launches](harness-samples/revision-fresh.csv) · [Task briefs and selectors](../benchmarks/harness/revision_cases.json) · [Runner](../benchmarks/harness/revision_run.py)

I selected 20 distinct dsdig commits outside the earlier replay sets. Each starter is the parent revision's Python source. Each task exposes one failing historical test and withholds the other selected methods. The worker can run the public regression with the installed dependencies. Every unchanged starter failed both the public test and at least one withheld check. Every reference passed both. In total the independent evaluator ran 75 withheld checks per arm, of which 49 failed on the starters. These are software repairs with offline fixtures. No chart values were inferred or published.

| First effort | Visible pass | Full pass | USD | USD/pass | Summed min | Tools | Output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| Low | 20/20 | 7/20 | 0.2241 | 0.0320 | 16.1 | 236 | 191,927 |
| High | 20/20 | 8/20 | 0.2814 | 0.0352 | 20.1 | 248 | 241,276 |

Low alone solved `frame`. High alone solved `starts` and `pivot`. Exact paired p = 1.0. **The one-file automatic workflow triggered zero revisions.** Workers already knew that example and had the tools to address it. No performance effect of automatic revision can be inferred from this first phase alone.

The cases span several parts of one Python package, including parsing, axis fitting and classification. Some require new API behavior. The tests came from the corresponding fixes and may expect details missing from the brief. For example, the `seconds` brief used `time` where the visible regression specifies `time_s`. Both arms passed the full checks for that task. Shared fixtures and historical checks are weaker evidence than a separately authored acceptance suite across repositories.

## 3. Additional regression after the first handoff

[10 linked launches](harness-samples/revision-followup.csv) · [Eligibility and fingerprints](harness-samples/revision-followup.json) · [Follow-up runner](../benchmarks/harness/revision_followup.py)

After seeing the public pass rate I ran an exploratory second phase on all 17 tasks with at least two withheld methods. For each task I selected the first withheld method in fixture order that failed on the **unchanged starter**, without selecting by worker outcome. Each saved low and high patch received the same extra test. On failure the worker got its source in the tree plus an automatic test name, exception category and location. A fresh high client revised the patch once. At least one other method remained withheld. The first and second tests and the remaining acceptance checks all had to pass.

| Starting effort | Before on 17 | Triggered | Both public checks after revision | Full recoveries | Final on 17 | Total USD | USD/pass | Summed min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Low | 6/17 | 5 | 5/5 | 4/5 | 10/17 | 0.2294 | 0.0229 | 17.2 |
| High | 6/17 | 5 | 5/5 | 4/5 | 10/17 | 0.2753 | 0.0275 | 19.9 |

The table includes all 34 original launches, even the 24 that needed no extra call. In the follow-up CSV, `effort` tracks the first effort and `revision_effort` tracks the new launch. `public` is the original regression, `second` the newly exposed check. `remaining_before` and `remaining` track all tests still withheld. Parent hashes identify the original attempts.

- Both workflows repaired `ink`, `captions`, `ladder` and `dotted`. All eight already passed the remaining withheld tests before revision. The additional test caught a concrete failure and the revision preserved the other behavior.
- Both `table` revisions passed the exposed checks while still failing other checks. Six additional incomplete tasks per arm never triggered the second check. Seeing two green checks still left **14 of 34** submissions incomplete.
- Ten extra launches cost $0.1016, or $0.0127 per full recovery. Counting the other three tasks unchanged gives 11/20 for low first versus 12/20 for high first, at $0.0250 and $0.0277 per pass. The primary matched comparison is the 17-task table.

Both arms failed the second test on exactly the same five tasks. Treat the results as five shared repair situations. The study combines additional test disclosure, a new attempt and high effort. It cannot separate those effects. A good next comparison would release a second test versus supplying it at the outset.

## Accounting and verification

All 66 new benchmark calls used DeepSeek 1214 Standard on Fireworks, FreeHand compact-both, offline Bash and no memory. The new estimated spend was **$0.8869**. The first section reuses historical costs. Each other section accounts for initial launches once per policy. Prices per million tokens were $0.15 uncached input, $0.003 cached and $0.60 output including reasoning. Times sum client durations, excluding queueing, external checks and manual diagnosis. The fresh pilot used `waveform`, followed by shuffled pairs with alternating effort order and up to 16 concurrent clients. Concurrent scheduling, caching and model variance limit direct timing inferences.

The launcher and benchmark were reviewed independently. The final audits reproduced the scores from fresh sandboxed copies and reconciled usage with the local event log. During the run the shared launcher gained stricter interpreter path checks. I also corrected subprocess import paths and subtest counting in the public checker. The audit manifests fingerprint the final grading code. All 91 launcher tests and 197 harness tests passed.

### Check design and failure controls

1. A bad interpreter, empty or skipped suite, unexpected collection change or altered test file is unverified. A new collection or fixture failure after valid collection can trigger one repair. A failed final check exits unsuccessfully.
2. Count every collected parent item and retain subtest failures. I reproduced an earlier false rejection of one passing parent with two subtests. A failing subtest now still triggers repair.
3. I verified the public regression can fail, the reference can pass, and the checker cannot write project files. A separate probe confirmed the isolated Python could read neither the original dsdig source nor its tests or private benchmark files.
4. The selected file digest, test inventory, input and submission hashes, prompt digest and parent records bind each result. A test file hash alone cannot protect an entire environment or certify implementation correctness.
5. The launcher caches no success. The research archive preserves attempts separately, and the auditor re-executes grading before export.
6. No raw pytest output or assertion values enter the automatic feedback. The worker itself can inspect the selected file. The launcher reports public pass status separately from independent outcomes.
7. Offline tests cover changed tests, missing dependencies, syntax errors, skipped checks, child-process imports, a linked low-to-high retry, persistent failure and stopping after one revision. Three public checker runs on the `waveform` starter took 1.49, 1.38 and 1.95 seconds.
8. The original, exposed and remaining checks are scored separately. A targeted fix cannot earn full credit by silencing or removing the check. Test success remains limited to the selected behavior.

## Reproduction

Run `/bin/bash -c 'python3 -B benchmarks/harness/revision_report.py'` from the repository root to reproduce the published totals without inference. The output shows cohort, starting effort, full passes, task count, USD, USD per pass, minutes, tools, requests, output tokens and reasoning tokens. CSV sidecars bind the archived cohorts. A new experiment may trigger a different number of retries.

For a new live study on the benchmark Mac use the same local dsdig Git history, Python 3.11 env and installed delegate clients. The following Bash session creates a disposable dependency copy with no editable project registration. Both commands with `--live` incur inference costs. Review the dependency paths before launching if the environment changes.

```bash
set -eo pipefail
umask 077
cd benchmarks/harness
base=$(mktemp -d "$HOME/.local/state/delegate/revision.XXXXXXXX")
cp -cR "$HOME/dev/pv/ee/datasheet-chart-digitizer/.venv" "$base/env"
site="$base/env/lib/python3.11/site-packages"
mv "$site"/__editable__.datasheet_chart_digitizer-*.pth "$base/excluded.pth"
mv "$site"/datasheet_chart_digitizer-*.dist-info "$base/excluded.dist-info"
python3 -B revision_run.py "$base" -j 5
python3 -B revision_run.py "$base" -j 16 --live
python3 -B revision_audit.py "$base" "$base/fresh.csv"
python3 -B revision_followup.py "$base"
python3 -B revision_followup.py "$base" -j 8 --live
python3 -B revision_followup_audit.py "$base" "$base/followup.csv"
```

The optional follow-up requires a single initial public pass for every eligible pair, as observed here. It stops if an original pair already retried. It is a separate research protocol that adds a test after freezing the initial submission. The production flag runs the chosen public file in place, without revealing any other suite.

The [manual continuation](../benchmarks/harness/revision_manual.py) requires the private earlier archive and a separate directory containing `symptoms.json` in the [previous format](harness-worker-recovery.md#reproduction-on-the-benchmark-mac), keyed to the failed low patches. Pass those two directories in order, first without `--live` to validate and then with it to run. Use `revision_audit.py` with the second directory, an output CSV path and `--manual` to regrade. The published CSV uses hashes for private prompts, run identifiers and submissions.
