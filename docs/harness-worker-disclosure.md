# When to give a FreeHand worker the second regression

17 December 2026 · [Prior repair study](harness-worker-revision.md) · [Task results](harness-samples/disclosure.csv) · [Reproduction](#reproduction) · [Follow-up on worker instructions](harness-worker-brief.md)

**Give both examples upfront when they are safe to share.** On 17 paired offline Python repairs this saved 39.5% in estimated cost and 42% in summed client time versus revealing the second example after the first patch. Use independent Pi review when the consequences justify checking callers or overlooked behavior. A review on every repair cost 3.74 times as much as upfront alone and gained one functional pass.

| Workflow | Strict passes | Functional passes | Estimated USD | USD/strict pass | Summed min | Median s/task | Tools | Output incl. reasoning |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Both upfront | 11/17 | 11/17 | 0.1637 | 0.0149 | 11.7 | 35.3 | 169 | 150,368 |
| Second delayed | 9/17 | 10/17 | 0.2706 | 0.0301 | 20.1 | 37.4 | 248 | 243,901 |
| Upfront + Pi review + revision on finding | 11/17 | 12/17 | 0.6122 | 0.0557 | 42.8 | 133.4 | 522 | 549,410 |

Strict passes require all selected tests and only permitted source edits. Two submissions also left Python bytecode under `src/`, the delayed `captions` retry and the reviewed `endpoints` revision. Both passed all tests on clean source copies. I kept both as strict failures and show the functional result separately. No production settings changed.

## Where the savings came from

Both examples passed on the first attempt for 17/17 upfront workers and 12/17 delayed workers. All five delayed retries fixed the exposed example. They accounted for $0.0843, or 79% of the cost gap. Three recovered full functional passes, all on tasks already passing every remaining check. The retry did not improve the number of tasks passing the still-withheld tests. The slowest delayed retry, `captions`, took 265 seconds. Removing that whole pair still leaves upfront 28% cheaper. The median time difference was only two seconds.

Upfront won three strict pairs (`endpoints`, `ladder`, `captions`) and lost one (`sides`), two-sided exact sign p = 0.625. Excluding the contradictory `model` assignment leaves 11/16 versus 9/16. Upfront was cheaper on 11 of 17 tasks. One paired draw per task gives little precision about success rates or future savings.

## What review bought

Minimal Pi flagged 15/17 patches. It cleared `ink` and `model`. Its 17 calls cost $0.3462 and the 15 high revisions cost another $0.1023. The 71 unique benchmark calls cost **$0.8828** in total. The review comparison reuses the same upfront patches, including every successful one.

- **One extra functional pass.** On `starts`, Pi proposed a case with two late traces at different offsets. The revision stopped treating this as a single late outlier and passed the remaining checks. On strict scores that gain was offset by the bytecode in `endpoints`, one win and one loss, p = 1.0.
- **One independently confirmed compatibility bug outside the suite.** On `endpoints`, the upfront implementation inserted an optional parameter before a positional caller's existing fifth argument. This silently disabled the source-ink warning. I ran [Pi's proposed regression](../benchmarks/harness/disclosure_probes.py) separately. It passed on the starter, reference, delayed patch and reviewed revision, and failed on the upfront patch. The original historical tests passed on that broken upfront implementation. This post-hoc check adds no points to the score.
- **Limits.** I counted Pi’s findings as suggestions. I did not independently verify every proposal. The comparison measures the combined review and revision policy. It cannot isolate Pi's contribution from additional effort, or estimate review precision.

For frequent, well-tested repairs, start with compact-both low and make the public examples runnable immediately. Reserve a high revision for concrete failures. Have the parent run independent acceptance checks. For an interface change, include a real caller or ask a reviewer to exercise one. Keep high as the general default when verification is weak. The existing [launcher option](harness-delegation.md#one-automatic-pytest-revision) checks a single file, which can contain both examples. This study's delayed release and Pi loop are benchmark procedures.

## Why the same six tasks failed at low and high

I reran the withheld tests on both saved patches for each shared miss in the [earlier follow-up](harness-worker-revision.md#3-additional-regression-after-the-first-handoff). In all six pairs the same methods failed. The [diagnostic script](../benchmarks/harness/disclosure_probes.py) runs these checks offline. The probes below do not change any grades.

| Task | Reproduced behavior | What would have helped |
|---|---|---|
| `model` | Both workers implemented the requested `log`. Three historical methods called `log10`. Mapping that spelling to `log` made all eight withheld methods pass for both patches. | Resolve the contradictory API requirement before launch. |
| `sides` | Both found the right axis for unitless S. Both reported `unit-label`. Tests required the exact basis string `elimination`, absent from the brief. | Specify the provenance value and how verification should use it. |
| `ceiling` | Both returned `None` on invalid maps. Tests expected a diagnostic object with a missing ceiling and a false flag. | Define the failure return value in addition to requiring refusal. |
| `endpoints` | Both used a direct greater-than comparison. In Python `1.0 - 0.94` is slightly above `0.06`. Rounding the difference to 12 places in a probe resolved the equality failure in both. | Include the exact boundary specified in the brief. |
| `rectangles` | Both counted the edges of a full-width, short bar. The brief said to reject short shapes. The fixture used height under half the plot. | Give a negative example with the relevant dimension and cutoff. |
| `table` | Both dropped a complete row on conflicting shared evidence. Low returned 25 instead of the typical 42. High omitted that value. | Separate row-local and inherited evidence, and test min/typ/max explicitly. |

More effort alone would not resolve the spelling mismatch. For repeat work, give the worker one representative failure and a second case exercising a different constraint. Keep a separate acceptance suite. Specify return shapes and error behavior when the caller depends on them.

## Design

- I reused the 17 eligible historical dsdig tasks but launched **fresh** low workers in both arms. Every starter failed the first example. The second method was the first starter-failing withheld method in fixture order, fixed by the prior experiment. Shuffled task order used seed 121421 with alternating arm submission order. The 12 concurrent slots can complete out of order.
- Upfront saw both files and both pytest commands. Delayed received just the first file and command. After each first submission the parent checked both. On either public failure the same high-effort fresh client policy received the patch, both files and a short public failure description. Each arm could retry once. The two policies have the same maximum worker calls, with different realized spend.
- After each upfront patch passed both checks, a read-only minimal Pi reviewer at high effort saw its source, changed paths, brief and tests. It was asked to propose one concrete uncovered regression or say clear. A finding triggered one high FreeHand revision on the saved patch, with instructions to reproduce and verify the suggestion. Pi never saw the withheld tests or their results. Review batches overlapped some initial launches. No independent self-review control was run.
- I graded 55 remaining checks per arm, 29 of which failed on the starters. Four tasks already passed every remaining check before any edit. All reference versions passed. The two public examples and all remaining tests must pass, with edits restricted to Python source under `src/`. All methods come from related historical test modules in one package. The holdout is disjoint by method and shares helpers. These are software fixtures only.
- Each launch used Fireworks Standard DeepSeek 1214, offline Bash, no memory and the same isolated project dependencies. FreeHand used compact-both. Estimated USD uses $0.15 per million uncached input tokens, $0.003 cached and $0.60 output including reasoning. Times sum client durations, excluding queueing and external grading. Provider load, caching and overlapping clients limit timing comparisons. Costs exclude benchmark development and code review of the runner.

## Reproduction

From the repository root, run `/bin/bash -c 'python3 -B benchmarks/harness/disclosure_report.py docs/harness-samples/disclosure.csv'` for the offline paired results. The [CSV](harness-samples/disclosure.csv) has one row per workflow and task. The [manifest](harness-samples/disclosure.json) fingerprints the export, calibration records and final audit dependencies. The reviewed row includes the same upfront launch, so sum only reviewed and delayed for unique benchmark spend.

For a new experiment use the [dependency copy instructions](harness-worker-revision.md#reproduction-on-the-benchmark-mac) through the two moves, in a fresh private directory on the benchmark Mac. From `benchmarks/harness` run these commands in Bash. Both live steps incur inference costs. The review step expects two passing public examples on each completed upfront submission. Labels other than FINDING or CLEAR require inspection.

```bash
python3 -B disclosure_run.py "$base" -j 5
python3 -B disclosure_run.py "$base" -j 12 --live
python3 -B disclosure_review.py "$base" -j 5 --live
python3 -B disclosure_audit.py "$base" "$base/disclosure.csv" -j 7
python3 -B disclosure_report.py "$base/disclosure.csv"
```

The optional probe command `python3 -B disclosure_probes.py "$archive" "$base"` requires the original private revision archive and this study’s saved submissions. It expects these specific historical patches.

## Audit and failure controls

1. Missing launches, invalid review decisions, incomplete telemetry and changed test inventories stop the export. An unverified submission receives no pass.
2. Strict success requires scope, both public checks and every remaining check. A source-only success with extra bytecode stays a strict failure. The reporter rejects a full pass with a failed holdout, nonfinite charges and incomplete pairs.
3. I calibrated starters and references with the installed dependencies and used the selected failing method from the starter. I reran the selected method independently as part of the historical suite.
4. The audit compares source bytes against the saved public-check copy before grading. It checks prompt, input, parent and run fingerprints, reconciles launch counts and records the grading code. These are local consistency checks. The manifest describes the final audit code. It does not attest to every in-flight script version.
5. The offline audit reruns tests on disposable trees. A failed probe cannot supply a previously cached success. Each raw submission is retained separately from its runnable source.
6. Initial scope handling stopped two launches after inference on generated bytecode. I applied a uniform rule, checked the saved attempts without relaunching and retained both strict failures. Reviews and patches were kept separate. The published rows account for all paid benchmark calls once per policy.
7. I reproduced a reviewer concern by changing a copy of the `model` source without altering test behavior. The new snapshot comparison rejected it. The comparison took a median 14.7 ms on the 34 first submissions. The full offline audit took 40 seconds with seven jobs. A second audit reproduced the CSV and manifest byte for byte.
8. The score cannot improve just by removing the warning or changing the visible tests. Test edits invalidate grading. A probe that clears an archived failure is diagnostic only. All 206 harness unit tests passed.
