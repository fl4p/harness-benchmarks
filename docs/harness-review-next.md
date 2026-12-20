# Reviewer benchmarks — where to resume

18 December 2026 · Paused after the [scoped reviewer experiment](harness-ensemble.md) and [paired screening study](harness-paired-screen.md)

**Keep Astra medium in FreeHand for static review. Keep the existing regression suite as the acceptance criterion.** No routing changes are pending. The next question is whether requiring a runnable counterexample reduces time spent checking weak findings while retaining useful catches.

## Start with the seven extra flags

Adding adversarial DeepSeek to Astra flagged four more failing patches and three more passing patches. The four reports on failing patches described different concerns from the hidden regressions. Across all reviewers, only four of 55 reports on failing patches directly explained a designated failure under strict grading. Other claims could still identify real defects.

1. From the [paired scores](harness-samples/paired-screen.csv), group by patch and select `adversary=flag` with `astra!=flag`. Recover the seven original reports from the private run and match their hashes to the CSV. The four failing patches concern Django 12325 and 11400. The passing controls concern Django 11999, Django 13121 and Sphinx 9658. If private reports are unavailable, label fresh reviews as a new run.
2. Give a separate worker the issue, candidate and one claim. Ask for the smallest standalone Python example showing the trigger, expected result and actual result. Require a public contract or documented invariant for the expectation. Withhold the reference fix, hidden tests and outcome labels.
3. Freeze each script before replay. Use the [offline replay helpers](../benchmarks/harness/verification_replay.py) to run it twice on the original, candidate and upstream fix in clean guests. Record setup errors, timeouts and unstable outcomes as unverified. Keep the scripts and transcripts private.
4. Distinguish an incomplete fix (original and candidate fail, upstream passes) from a new regression (original and upstream pass, candidate fails). Inspect the actual failure for agreement with the claim. If upstream also fails, check the contract separately before crediting a distinct defect. A passing example leaves the claim unproven.

Use Django 13837 as a positive control for the package-name error. Use Django 12325 and pytest 5840 to check that an incorrect expected exception or dependency on a removed helper cannot earn credit. The [study notes](harness-paired-screen.md) explain all three.

## Decide whether to expand

Treat the seven cases as a feasibility pilot. If none yields a supported additional defect, stop pursuing a second reviewer on this evidence. If examples are useful, compare Astra alone with Astra plus a separate reproduction step on 30–50 fresh issues across repositories. Hold out entire issue families. Freeze the prompts, budgets and scoring rules before running.

Measure distinct confirmed defects, missed known regressions, unsupported flags, abstentions, reviewer minutes, model cost and elapsed time. Report results by issue as well as patch. Record confirmed findings outside the hidden suite separately. Keep the current workflow unless the fresh comparison preserves known-defect coverage and either reduces triage time or adds verified defects at an acceptable cost. Agree on the cost and time tradeoff before the larger run.

## Archived handoff from 16 December

The earlier plan and reproduction notes below are retained for context. Resume with the seven cases above.

16 December 2026 · Paused after the strategy comparison

**Keep general static review with Astra medium in FreeHand as the default.** The next decision is whether a second reviewer finds enough additional, verified defects to justify its cost and the time spent checking its findings. Start by collecting fresh patches and validating a sample of findings outside the existing rubric.

### What we learned

The [small-function screen](harness-review.md) saturated at 60/60 for Astra. The full-patch studies used six overlapping dsdig patch families with ten distinct regression tests, each presented twice. A score of 11/20 means eleven hits across repeated opportunities. Only six distinct defects were found by the baseline.

| Study | Result that matters for the next run |
|---|---|
| [Harnesses](harness-patch-review.md) | FreeHand, minimal Pi and Codex CLI each scored 11/20 with Astra. FreeHand cost an estimated $7.65 for 24 reviews, including corrections. |
| [Models](harness-patch-models.md) | Adding DeepSeek 1214 Ultrafast raised coverage from 6/10 to 7/10 for $2.71 extra. Its one additional hit took 13 Bash calls against a requested limit of 12. Opus, Luna and GLM added no targets. |
| [Strategies](harness-patch-strategies.md) | Adversarial static review caught the same extra OCR defect once within budget, scoring 9/20 overall with one timeout. Executable review matched Astra’s 11/20 exactly and cost 48% more. |

Three targets escaped every approach. A caption could bind to a disjoint column, a partially overlapping panel could win without covering the caption center, and knot checks could miss a large local charge or energy error. Keep these cases for regression testing. They are already familiar and should stay out of any fresh holdout.

### Next session

1. **Build a fresh set of 30–50 historical Python defects.** Start with dsdig and at least one other project. Inventory candidate commits, cluster related revisions and reserve whole patch families for final validation before tuning prompts. Check for overlap with the [existing cases](../benchmarks/harness/patch_cases.py), the [coding tasks](../benchmarks/harness/dsdig_tasks.py) and any local cases in `benchmarks/harness/history_cases.py`. For each pair, replay the same hidden test against both versions. Require an assertion failure before the fix and a pass afterward. Record skips, dependency failures and exceptions as unverified. Keep tests, history, grading hints and future fixes out of reviewer workspaces.
2. **Measure the value of unmatched findings.** The redacted CSVs contain counts and hashes. Look for the private session directories under `~/Library/Caches` with prefixes `patch-retry-`, `review-models-` and `patch-strategies-`. Verify the answer hashes before using their text. If unavailable, collect fresh answers. Sample across models, strategies and both patch versions. Hide reviewer identity, deduplicate equivalent claims, and independently reproduce each trigger on the base, candidate and correction. Record confirmed, refuted and unresolved claims separately. Report the sampling method, unique confirmed defects and triage effort. Zero alarms on a specific corrected target says little about overall precision.
3. **Run the matched comparison.** Freeze the rubric and budget. Run Astra and DeepSeek independently on the same fresh patches. Compute the union of their verified findings from those runs. Report additional distinct defects, repeated hits, false alarms, timeouts, command overruns, latency and incremental cost. Show how excluding over-budget answers changes the result. Decide whether to add a second pass only after checking the held-out families.
4. **Then try specialist prompts** for numerical correctness, data ownership and validation logic if the new results show recurring gaps. Keep hidden counterexamples out of the prompts.

### First example to reproduce

An executable review found a separate rounding issue on historical dsdig revision `f850e20`. At 22.5 V, the internally checked curve used 99.93% of the allowed charge error. The published rounded knots used 100.33%. The [independent replay](../benchmarks/harness/patch_rounding_replay.py) includes smaller and larger steps as controls. Whether this still affects current dsdig is **unverified**. Check before proposing a fix.

Run these from the vibe root. They consume no model quota. The last command requires the local dsdig history and its Python environment.

```bash
python3 -B benchmarks/harness/patch_strategies_score.py --report docs/harness-samples/patch-strategies.csv
python3 -B -m unittest discover -s benchmarks/harness -p 'test_*.py'
python3 -B benchmarks/harness/patch_rounding_replay.py
```

All 39 harness tests passed at handoff. The older model comparison pins a previous `run.py`. Its archived report replayed successfully with the runner from commit `515279a64ed405d8db16e5bc47e8c28c47062eaf` in a temporary copy. Preserve the active runner and the original evidence. The review work is uncommitted in a shared working tree. Keep raw logs, credentials and private session data outside Git.
