# How to retry a failed coding assignment

17 December 2026 · [Attempt data](harness-samples/worker-recovery.csv) · [Manifest](harness-samples/worker-recovery.json) · [Runner](../benchmarks/harness/worker_recovery.py) · [Earlier worker replay](harness-worker-replay.md)

**Keep the failed patch and give FreeHand high a concrete failing example or interface correction.** On this run, a single revision recovered 5 of 15 failures for $0.052 each. Adding minimal Pi high before revision recovered the same five and nearly doubled recovery spend. Reserve review for a separate assurance goal. This experiment measured repair success and did not score reviewers on finding untested defects.

**High with feedback cost 47% less per verified completion than high with a fresh retry** ($0.091 vs $0.173). It also finished with three more passes. The advantage in pass count is uncertain and depends heavily on two interface clarifications. No routing defaults changed.

## Seven policies on the same 21 tasks

| First attempt and action on failure | Pass | Added wins | Total USD | USD/pass | Retry USD/win | Summed min | Tools |
|---|---:|---:|---:|---:|---:|---:|---:|
| Low only | 5 | — | 0.6234 | 0.1247 | — | 43.9 | 413 |
| High only | 6 | — | 0.7442 | 0.1240 | — | 50.5 | 417 |
| Low → fresh low | 7 | 2 | 1.1576 | 0.1654 | 0.2671 | 83.0 | 739 |
| Low → fresh high | 8 | 3 | 1.3804 | 0.1725 | 0.2523 | 105.5 | 875 |
| High → fresh high | 8 | 2 | 1.3862 | 0.1733 | 0.3210 | 99.1 | 766 |
| High → feedback and revision | 11 | 5 | 1.0027 | 0.0912 | 0.0517 | 71.3 | 621 |
| High → feedback, Pi review and revision | 11 | 5 | 1.2514 | 0.1138 | 0.1014 | 88.9 | 860 |

The 134 launches used 2,343 requests, 2,614 tools, 8,990,874 uncached input tokens, 116,690,748 cached input tokens and 3,946,031 output tokens including 2,814,747 reasoning tokens. Estimated experiment spend was $4.0663. Policy rows share first attempts and cannot be summed.

## What did the extra review buy?

| Continuation after a failed high attempt | Full passes | Symptom fixed | Estimated USD | Summed min | Tools | Requests | Output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fresh high retry | 2/15 | 4/15 | 0.6419 | 48.6 | 349 | 317 | 656,304 |
| Feedback and revision | 5/15 | 9/15 | 0.2585 | 20.8 | 204 | 186 | 238,720 |
| Same feedback, Pi review and revision | 5/15 | 9/15 | 0.5071 | 38.4 | 443 | 350 | 468,284 |

Pi itself accounted for $0.2131, 15.0 minutes and 230 tools. Including the downstream revision, the extra review workflow used 96% more spend and 85% more time than feedback alone. Zero discordant completions does not establish equivalence. There was only one pair per failed task.

The two branches both recovered `bms-ant`, `caption`, `claims`, `paper-export` and `paper-grid`. Both also fixed the disclosed check on `grouped`, `lattice`, `spec-rows` and `units` while leaving other failures. **Keep the full acceptance suite.** Stopping after the disclosed check would have counted four extra successes.

## How much of the gain was a repair?

Fresh high retries solved `paper-grid` and `paper-export`. The two revision strategies solved those same assignments plus `claims`, `bms-ant` and `caption`. Of the three additional wins, two clarified the representation expected by the caller. The paired result was 3 wins and 0 losses for feedback against a fresh retry, exact two-sided **p = 0.25**. The cost difference is useful for choosing a workflow on these tasks. The success-rate difference is uncertain.

Ten high failures had another independently scored assignment check beyond the disclosed one. Among these ten, a fresh retry solved 1 and each revision workflow solved 2. Only `caption` separated them. Its seven other checks already passed before revision, so the extra win shows preservation of existing behavior alongside the targeted fix. Five tasks had a single aggregate result or a single assignment check. Showing that symptom may reveal much of the acceptance contract. The original acceptance criteria remained in force. A failed assertion can prevent later assertions from running.

Only `claims` and `bms-ant` among the ten formerly unsolved tasks passed with feedback. Both were contract clarifications. For the other eight, tighten the brief and expose a small runnable example before spending on further repetitions. An independent reviewer remains reasonable when the task is to look for additional defects outside the grading suite.

## Should low escalate to high automatically?

**I would keep escalation optional.** After the same 16 low failures, fresh high solved three and fresh low solved two. High alone recovered `paper-grid` and `grouped`. Low alone recovered `tier`. Both solved `paper-export`. The two-sided paired p-value is 1.0. High retries cost 42% more in total and took 57% more summed time. Two failed escalations, `white` and `covered`, consumed 31% of high retry spend and 39% of its time.

Starting low and escalating ended on 8/21, equal to starting high and repeating high. Their costs per pass were within 1% of each other and they traded one task each. The earlier retrospective estimate of 9/21 at $0.123 per pass for escalation did not hold up prospectively. This run's first-attempt scores were also lower than the earlier 7/21 low and 8/21 high. Results vary between runs. The shell change, provider conditions and stochastic variation are confounded.

Use low for cheap, verifiable work where a miss is tolerable. For general coding keep high as the first worker. When a check fails, prefer a revision with the concrete failure. This experiment did not test a feedback revision after a low first attempt. The [follow-up benchmark](harness-worker-revision.md) tests that combination on the archived failures and evaluates automatic pytest feedback on 20 fresh repairs.

## Why the ten earlier assignments failed every attempt

On the [previous 21 code tasks](harness-worker-replay.md), ten tasks failed all eight attempts each. They accounted for **$3.797 of $5.441 (69.8%)**. I reran the failed submissions against the isolated checks and inspected failures by test method, counting a failed subtest even when its parent passed. The cost column includes all four previous settings and their retries. These are overlapping causes, so there is no additive breakdown by cause.

| Assignment | Earlier USD | What failed | What I would change |
|---|---:|---|---|
| claims | 0.125 | All eight used flat verdict counts. The caller required a nested `counts` dictionary that the brief never named. | Supply a sample return value. |
| bms-ant | 0.068 | All eight failed on two unavailable sensors. The brief specified the sentinel but left its output representation implicit. | Specify that unavailable slots keep their positions and return NaN. |
| units | 0.294 | The brief explicitly asked for ValueError on a missing unit. The test catches RuntimeError. All eight also missed a symbol variant and the ambiguous-unit check. | Reconcile the exception contract and supply text examples. |
| summary | 0.230 | Some workers omitted fixed-row tokens. Others returned named fields instead of tuples or an outer mapping. | Give a complete paired-row example, including the shape of the result. |
| powers | 0.706 | Hidden tests required private helpers including `_raised_power_pairs` and `_refuse_unpaired_powers`. Log-axis and superscript handling also failed. | Test the public reading result and provide runnable examples of raised glyphs. |
| covered | 0.746 | Tests imported `covered_text` and patched `covered_glyphs` without naming either in the brief. All eight also failed a span-reader check. | Make the module boundary explicit and test partially visible words. |
| white | 0.594 | All eight retained a word completed by a hidden character and missed the required behavior for absent rendering flags. Seven missed an OCR case. | Provide a mixed visible/hidden word and an OCR example. |
| lattice | 0.123 | All eight missed both valid extensions and missing or displaced intermediate rules. The brief did not spell out half-step subdivisions. | Give a matched positive and negative example with minor rules. |
| definition | 0.484 | Each attempt failed at least one assertion in each of the sibling-frame, text-region and idealized-sketch checks. | Supply a positive and negative layout with geometry. |
| spec-rows | 0.426 | All eight failed the footnote, bounds and typical-column check. Seven failed on placeholders or labels mistaken for conditions. | Expose a row-level regression for the parser. |

**Sensitivity to the interface alone.** In an isolated copy I wrapped each earlier `claims.summarize` result to expose the same four flat counts under `counts`. All 8 then passed the original tests. Converting named family totals into tuples for `summary` recovered 0/8. Neither diagnostic changes the published grades. An interface mismatch can hide a correct solution, and a mismatch on the first assertion can also hide further bugs.

The seven dsdig assignments in this table provided syntax checks only. The evaluator had the dependencies, and all historical references passed. This rules out a blanket evaluator outage. It does not measure how many failures a runnable local regression would have prevented.

## What ran

This is a prospective rerun on [the same 21 reduced code assignments](harness-worker-replay.md). Documentation tasks were excluded. The 42 fresh first attempts used DeepSeek 1214 Standard on Fireworks, FreeHand compact-both low and high, with the optimized shell, no memory, Bash only, offline tools and no overall worker deadline. Each ran in a separate repository. The pilot on `claims` used the same protocol and is included. The remaining first attempts ran in shuffled task order with alternating effort order and up to 20 concurrent clients. Retry groups overlapped the first wave. Task groups were scheduled as results became available with shuffled branches within each task. This scheduling allows contention and provider caching to affect time and cost.

- **Low failures** each got two independent new attempts on the original starter, one low and one high. They received the identical initial prompt. This measures a real escalation after a failure, separate from the earlier retrospective estimate.
- **High failures** each got a fresh blind high attempt, a high revision of the failed submission with one short symptom, and another high revision with that symptom plus a minimal Pi high review. The reviewer saw the same failed code and symptom. The reviewer never edited the tree. Each revision began from its own copy. Workers saw neither the reference patch nor the test source.
- **Feedback** came from inspecting a failing check and writing a short description of the mismatch. It sometimes clarified an otherwise unknowable interface. This compares two recovery workflows. It cannot isolate the effect of feedback from keeping the patch. Comparing the two revision branches does isolate the additional review step within this design.
- **Scoring** kept the original full-suite pass rule. The symptom check is no longer blind. In the CSV, `target` measures that check and `remaining` measures all other assignment checks excluding three generic smoke tests. Blank means no separate evidence, including tasks whose harness reports one aggregate result. A test method can have many assertions. Other checks can depend on the same fix.
- **Accounting** includes failed attempts. A policy pays for its first attempt once and only its own continuation on failure. Reviews contribute time and cost, never an extra success. The per-recovery denominator counts newly solved tasks. Times sum client durations, excluding queueing before launch, external grading and human diagnosis. Spend uses the replay tariff per million tokens of $0.15 uncached input, $0.003 cached input and $0.60 output including reasoning. These are estimates. Review and implementation of the benchmark itself are outside the comparison.

## Reproduction on the benchmark Mac

Use a new private directory and the [original fixture prerequisites](harness-worker-replay.md). Run the following in Bash from the repository root. Calibration and offline reporting make no inference calls. Both commands with `--live` incur provider usage.

```bash
cd benchmarks/harness
base=$(mktemp -d "$HOME/.local/state/delegate/recovery.XXXXXXXX")
python3 -B -c 'import worker_recovery as w, sys
from pathlib import Path
for k in w.KEYS:
    w.r.calibrate(Path(sys.argv[1]), k)' "$base"
python3 -B worker_recovery.py "$base" first --live -j 20
```

For each high failure inspect the submission and independent checks. Create a private `$base/symptoms.json` keyed by task. Each value has the exact `source` digest from `runs/TASK/high/verdict`, the full key of one false entry in `results` as `check`, and one sentence describing the actual mismatch as `message`. Do not reuse a diagnosis for another patch or copy test source into the prompt. This manual step is part of the treatment. A repeat will have different submissions and potentially different symptoms. The public manifest contains hashes of the private records.

```bash
python3 -B worker_recovery.py "$base" retry --live -j 12
python3 -B worker_recovery_audit.py "$base" "$base/recovery.csv" -j 4
python3 -B worker_recovery_report.py "$base/recovery.csv"
```

Both phases accept a task subset and print the planned work without `--live`. The alternatives sharing a failed launch use explicit parent hashes in the experiment data. The production launcher supports a single retry chain, so each experimental call is logged as a separate benchmark run. Use the CSV for policy costs. To recompute the published comparison anywhere with Python 3.10 or later, pass `docs/harness-samples/worker-recovery.csv` and keep its JSON sidecar beside it.

## Audit design

1. Missing evidence stops publication. The audit requires both first attempts, every applicable continuation, complete usage records and independently reproduced verdicts.
2. Any missing or extra launch invalidates the batch. Success requires the full calibrated set of checks, including checks that passed before editing.
3. Run both the historical reference and the unchanged starter in the external evaluator. Check the original worker route, the reviewer role and the provider's metered requests.
4. Save digests of the code, task, tests, inputs, outputs, symptom and parent links. Reconstruct each prompt and tree from its recorded predecessor.
5. A partial launch has no verified result. Preserve the private files and investigate before restarting it. A completed launch can be regraded without another inference request.
6. Keep reviewer rows separate from worker scores. Each policy includes the full cost of every attempt it needs. Each actual launch counts once in experiment spend.
7. Test missing and duplicate stages, invalid usage and changed predecessor code. Check the unchanged starters as negative controls.
8. Keep the historical scorer and report grading sensitivities separately. No production routing changes.

The independent code reviewer identified an empty-task export gap. I reproduced it, required the exact task set before export and added a regression test. The manifest now fingerprints the imported local grading modules, including the sandbox policy. The final audit reconciled all 134 launches with the event log and reproduced every worker verdict. It took 121.6 seconds with five grading threads. Checking branch completeness took about 79 µs per call over 2,000 iterations on the exported rows. All 187 harness tests passed.
