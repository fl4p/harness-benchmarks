# Does checking a second caller improve FreeHand repairs?

18 December 2026 · [52-issue comparison](harness-samples/repair-boundary.csv) · [Manifest and controls](harness-samples/repair-boundary.json) · [Reproduction](#reproduction)

**Keep the standard compact-both FreeHand worker. Use independent checks selectively and treat Pi findings as advice.** Asking for a different caller changed the tests. The final repairs had the same success rate as the initial patches. Both test-and-revision workflows recovered one failure and broke one passing patch on the very same issues. Both more than doubled the estimated model cost per verified repair.

| Low worker policy | Verified | Recovered / lost | Time per issue, median | Tools | Model spend | Cost per verified repair |
|---|---:|---:|---:|---:|---:|---:|
| Initial patch alone | **42/52** | — | **68.4 s** | 1,161 | $0.737 | **1.75¢** |
| Standard generated test and targeted revision | 42/52 | 1 / 1 | 171.0 s | 2,221 | $1.506 | 3.58¢ |
| Different caller test and targeted revision | 42/52 | 1 / 1 | 190.0 s | 2,283 | $1.617 | 3.85¢ |

![Verified repairs per issue and model cost for the generated checks, minimal Pi and direct worker comparisons. Each group has its own baseline.](harness-samples/repair-boundary.png)

Even a perfect result on all 52 issues would allow only **17.5¢ of additional spend** to match the initial cost per verified repair. Generating the checks alone cost 68.5¢ for the standard prompt and 81.5¢ for the different-caller prompt. That rules out blanket generation as a cost-saving strategy on this sample, even with free revisions. Higher assurance can still be worth paying for on selected changes.

## What the extra instruction changed

The [earlier prompt](../benchmarks/harness/verification_run.py) already asked for a nearby boundary or caller when relevant. The [new wording](../benchmarks/harness/boundary_run.py) asks the generator to trace a shared operation, exercise a different supported caller or API, and assert something that would catch a fix confined to the reported call site. It also asks the generator to name both paths.

A GPT-6.3 Astra reviewer inspected 56 anonymized test scripts and produced [paired labels](harness-samples/repair-boundary-paths.csv) from 12 randomly selected original issues and all 16 fresh issues. It saw the issue and scripts side by side, with randomized A/B labels and no results. A different caller needed an independent observable assertion. Changing inputs, flags or subclasses on the same path did not count. The codes are D for a distinct caller, V for a variant, S for at most one qualifying example and U for uncertain.

| Scripts exercising a distinct caller | Standard | Explicit instruction |
|---|---:|---:|
| Original sample | 4/12 | 8/12 |
| Fresh issues | 6/16 | 14/16 |
| Combined | **10/28** | **22/28** |

Thirteen pairs gained a distinct caller and one lost it (exact paired p = 0.0018). The classification is a single reviewer’s judgment. Comments sometimes revealed the intended strategy, and distinct APIs already mentioned in an issue could count. One uncertain private API counted as unconfirmed. These labels describe the intended coverage. Execution may stop at the first failed assertion.

| Detector on all 52 initial patches | Hidden failures flagged | Hidden passes flagged | Tests passing on historical fix | Median test creation and replay |
|---|---:|---:|---:|---:|
| Standard | 2/10 | 4/42 | 42/52 | 82.3 s |
| Different caller | 1/10 | 3/42 | 44/52 | 99.4 s |

Both checks produced decisions on all 52 issues. Seven distinct issues triggered ten targeted revisions. There were 17 revision launches in total because each issue also got one matched retry without diagnostic feedback. Each standard or different-caller policy finished at 28/36 on the original issues and 14/16 on the fresh set. Neither test detected either fresh failure, SymPy 14976 or 18211.

## Why recoveries and regressions canceled out

- **pytest 10051** recovered under both prompts. The retry without the generated test also solved it. The data give no reason to credit the detailed feedback for this recovery.
- **Django 12325** passed initially. Both generators assumed that a missing explicit parent link should raise an exception. Both tests also rejected the historical fix. Each targeted retry passed its own generated check. The generic retry passed both. All three lost both hidden regression tests. All 201 preservation checks still passed.
- **Django 15957** passed initially. Both generators miscomputed a sorted slice. The standard test expected ranks 2 and 1 instead of 4 and 3. The second test expected tags 5 and 6 instead of 0 and 5. Both targeted retries retained hidden success. The retry without feedback lost it. After freezing the submissions, I corrected only these expectations in separate copies. Both then failed on the original source and passed on the low patch twice. The historical fix passed the corrected second test and still raised an error on the standard test’s separate related-manager case.

On the same alarms, substituting a generic high-effort retry for each targeted revision finished at **41/52** under either policy. The one difference came from Django 15957 and involved the same shared retry. These runs do not establish that either type of revision reliably helps.

Relative to the initial patch, the paired 95% bootstrap interval for the pass-rate change was −5.8 to +5.8 percentage points for each policy (exact paired p = 1). The two generated policies had identical final pass/fail outcomes on every issue. Resampling those identical outcomes cannot quantify the risk of disagreement on new work. Only ten issues had failed initial repairs.

## Minimal Pi on the original 36 low patches

The [earlier minimal Pi reviews](harness-repair-verification.md) and the [new reviews](harness-samples/repair-boundary-pi.csv) used the same saved candidates, model, Bash tools and high effort. Only the new review request explicitly required a distinct caller. These runs happened at different times with varying provider and host load. This is a historical comparison. It cannot isolate the effect of wording.

| Pi review | Failing patches flagged | Passing patches flagged | Precision | Review spend | Median time |
|---|---:|---:|---:|---:|---:|
| Previous | 4/8 | 12/28 | 25% | $0.698 | 96.2 s |
| Different caller | 5/8 | 9/28 | 36% | $0.727 | 117.8 s |

The new request yielded one more detection and three fewer alarms on passing patches. The small number of differences limits the conclusion. One failing repair, SymPy 20438, triggered a verbal alarm but the replay wrapper treated its `SystemExit("FAILURES…")` as an unsupported exit. That is a limitation of the wrapper. Python normally exits with status 1 here. A separate replay with normal exit handling failed twice on the candidate and twice on the historical fix. I kept the recorded abstention. The revision workflow therefore acted on **13** alarms, including four hidden failures.

| Policy on the original issues | Verified | Recovered / lost | Median time | Model spend | Cost per verified repair |
|---|---:|---:|---:|---:|---:|
| Initial low repair | 28/36 | 0 / 0 | 73.9 s | $0.540 | 1.93¢ |
| Pi check and targeted revision | 27/36 | 1 / 2 | 242.5 s | $1.428 | 5.29¢ |
| Same alarms and generic retry | 29/36 | 1 / 0 | 255.3 s | $1.523 | 5.25¢ |

Each targeted FreeHand revision saw the failing script and its output. The matched high-effort retry started with the same patch and issue, without that feedback. Both policies include the review and replay needed to select the 13 patches.

Pi’s own check passed after all 13 targeted revisions and 7 of the 13 generic retries. The historical fix passed 8 of the same 13 checks. A successful replay and a successful upstream grade answer different questions.

The targeted and generic policies disagreed on only two final outcomes (exact paired p = 0.50). Both recovered pytest 10051. That small sample gives little evidence of a reliable advantage for either revision prompt.

Two losses reveal a specific trap. On Django 12325, Pi and both test authors wanted to preserve the old missing-parent exception. The upstream test change removed that expectation. On pytest 7205, Pi correctly reproduced a change from unquoted to quoted fixture IDs and cited the old tests. The upstream tests deliberately required the quotes. Following the review passed Pi’s check and failed nine upstream regression tests. The generic retry kept both repairs passing. These cases distinguish a reproducible behavior change from an agreed requirement. I would ask a reviewer to identify the requirement behind the assertion and surface ambiguity before authorizing a revision. The [paired follow-up](harness-repair-requirement.md) tests that instruction on all 13 reproducible alarms.

The [Pi manifest](harness-samples/repair-boundary-pi.json) records the inputs and grades. Container removal timed out after three completed revisions had saved their patches. For Django 13837 (generic) and Sphinx 10673 (targeted), the guests were still available. I verified the recorded successful exits and usage, extracted the patches again and matched their bytes and file lists. Their reconstructed job records end at patch extraction. The SymPy 14531 guest was gone. Before grading, I repeated that targeted revision once with a byte-identical brief. The abandoned launch adds $0.00958 to the experiment budget and is excluded from policy estimates.

## What if the worker itself checks a second caller?

I launched two new low-effort FreeHand attempts on each of the 28 issues in the script review. The [extra instruction](../benchmarks/harness/boundary_worker.py) goes directly to one worker. Neither arm gets an independent reviewer or a revision. The launch schedule shuffles issues, alternates which prompt goes first, and separates the two attempts. The [paired attempts](harness-samples/repair-boundary-worker.csv) and [worker manifest](harness-samples/repair-boundary-worker.json) cover one run per prompt per issue.

| Direct FreeHand prompt | Original | Fresh | Total verified | Tools | Output tokens | Median time | Spend | Per verified repair |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Standard | 9/12 | 15/16 | 24/28 | 592 | 282,284 | 91.1 s | $0.337 | 1.40¢ |
| Different caller | 9/12 | 14/16 | 23/28 | 641 | 326,458 | 104.1 s | $0.389 | 1.69¢ |

The extra instruction gained one pass on SymPy 14976 and lost two on Django 15957 and SymPy 18211. The paired change was -3.6 percentage points (95% paired bootstrap interval -17.9 to +7.1, exact paired p = 1). The cost per pass ratio was 1.21× (95% interval 0.94–1.51×). Both intervals use 10,000 paired resamples.

Total spend rose by 15.6%. At that spend the extra instruction would need at least 28 verified repairs to match the standard worker’s cost per pass. The run used 44,174 extra output tokens, including 29,250 additional reasoning tokens. Cached tokens accounted for 91.1% and 91.0% of input respectively.

There was also variation without a prompt change. The 28 saved low repairs included 23 passes. I verified the repeated standard briefs were byte-identical to those originals. Repeating those briefs gained two passes and lost one. This historical comparison illustrates run-to-run variation. Its results are excluded from the direct prompt estimate.

## Design

The primary comparison uses the [previous 36 low-effort repairs](harness-repair-effort.md) and 16 fresh issues. The low-effort worker is FreeHand with its `compact-both` prompt. Both test authors see the same original issue and unpatched code. They see no solution, example written for the earlier study, other test, patch, grade or reference. The candidate effort, generator effort, model, tools and time limit are fixed. The previous generator already asked for a nearby boundary or caller when relevant. The change explicitly requests a different supported caller, an observable assertion that would catch a fix limited to the reported call site, and a description of both paths.

Each issue has one low-effort FreeHand repair and two newly generated tests. Test order alternates within a seeded issue shuffle. Each generator gets its own fresh checkout. The baseline keeps the low repair. Each test policy adds its own check and one high-effort targeted revision when that check flags the repair. A failed or inconclusive check is never called a pass. An inconclusive result leaves the patch unchanged for scoring. On the union of flagged issues, a third revision gets the identical starting patch and a generic request to check it, without the generated test or diagnostic. This estimates what a second attempt alone can do on that selected set.

Both test policies use the same rule. Run the test twice on the original code and twice on the initial repair, each in a clean offline container. Require red on the original and a stable result on the repair. Red on both triggers revision. Save the decisions before revising. The final patch counts even when it loses previously passing behavior. Freeze the submissions, then grade with held-out upstream checks and run diagnostics on the historical fix. Never use the historical fix to choose a revision.

The target is verified repairs per estimated model dollar. I also report absolute recoveries, regressions, tool calls, detection, alarms on passing patches, inconclusive checks and time. One paired observation per issue. The fresh sample uses the first 16 eligible cases in a fixed local candidate order after checking both original and reference controls. Selection uses available local checkouts, Python changes, difficulty, project diversity and bounded test counts. It excludes the original 36 and the nine earlier SWE-bench issues.

### How to interpret the prices and times

All repair, test generation and Pi benchmark calls used Fireworks DeepSeek 1214 Standard. Generator and repair calls used FreeHand `compact-both` at low effort. Revisions used the same harness at high effort. Minimal Pi used its native prompt at high effort. Every agent worked in an isolated offline checkout with Bash, a 900-second client limit and no memory excerpts.

The [local estimator](../skills/delegate/scripts/telemetry.py) prices one million uncached input tokens at $0.15, cached input at $0.003 and output including reasoning at $0.60. All figures are estimates. Policy spend includes unsuccessful attempts. The low baseline is charged in every policy that uses it. The policies share launches, so their budgets cannot be summed. The comparison excludes container compute, historical calibration, grading, the separate code review and human time.

I recalculated the charges from input, cached and output token counts. The 137 new primary launches cost $2.022, the 62 Pi workflow launches cost $1.145 and the 56 worker attempts cost $0.726. Including the additional interrupted launch brings the estimated experiment spend to **$3.903 for 256 launches**. This excludes the 36 reused initial repairs and earlier reviews. Each launch counts once.

Policy time adds the measured worker client time, generator or reviewer client time, all required check runs including repeats, and any revision client time. This represents sequential deployment. The experiment ran work in parallel. Replay includes guest setup, while worker client timing excludes harness setup outside the client. The previous report counted only the first replay. Repeats affected routing here and are included. Shared Podman and provider load were substantial, particularly in the supplemental runs. Small timing differences should be treated cautiously.

### Verification safeguards

1. **Missing evidence.** Missing launches, grade infrastructure failures, wrong routes and incomplete metering stop scoring. Unusable tests or witnesses count as unknown. A non-actionable case retains its initial patch for evaluation.
2. **Decision rules.** A stable original failure and two candidate failures are required to trigger a generated-test revision. Pi needs an explicit alarm plus two candidate failures. Missing or inconsistent repeats cannot become a pass.
3. **Preconditions.** All 52 original-source and reference-fix control pairs met the upstream criteria on the pinned runtime. They cover 94 regression and 2,338 preservation checks. Regrading the original 36 low patches matched the previous table.
4. **Provenance.** The [case catalog](../benchmarks/harness/boundary_cases.json) lists the screened and selected fresh cases. The primary manifest records both experiment schedules, controls, source and CSV digests, frozen decisions and per-issue grade hashes. The analysis treats the 36 familiar issues and 16 new ones separately. Fourteen fresh issues are SymPy or Sphinx.
5. **Persistence.** The route binds each generated script and initial patch. The revision record binds the route and final patch evidence. I pinned the original shared container and delegation runtime sources when concurrent changes were detected. After the mismatch stopped scoring, the matching runtime passed the original input checks without changing the decisions.
6. **Independent checks.** All 104 generated tests were run on the historical fix after submissions were frozen. Diagnostics never removed an alarm. The manual path review and corrected Django example are separate analyses. This assumes ordinary cooperative submissions.
7. **Known failures.** On a disposable copy I separately changed the patch, script, prompt, decision, second outcome, usage, control table and revised patch. The audit rejected all eight. The Pi exporter checks totals against the full grading cases only after submissions freeze. It reproduced the CSV and manifest in 0.86 seconds and rejected an altered regression test count. Separate tests reject duplicate worker IDs, historical launch reuse, conflicting matched retry results and charges on unused retries.
8. **Fix validation and cost.** A review caught a conflict between mandatory editing and allowing an already correct patch to stand. Both retry prompts now explicitly allow no further edit. All 309 harness tests passed. The analysis counts every replay required by the decision and deduplicates shared retries for experiment spend. A batch of ten audits of both primary cohorts took a median 188 ms per audit. A second batch under load took 261 ms per audit. Both exclude model calls, test execution and grading.

## Reproduction

Run the following from the repository root for the offline analysis. It uses Python’s standard library. The optional chart also uses Matplotlib.

```bash
/bin/bash -e <<'BASH'
python3 -B benchmarks/harness/boundary_report.py
python3 -B benchmarks/harness/boundary_pi_report.py
python3 -B benchmarks/harness/boundary_summary.py
python3 -B benchmarks/harness/boundary_plot.py
BASH
```

A new live run incurs charges. It needs the [historical environment](harness-historical-repairs.md#reproduce-the-controls), a configured Fireworks account, the exact 36 saved low patches and related worker records in the earlier private repair directory. Set `REPAIRS` to that directory. The Pi launcher authenticates the old high patches as well. The original source revisions, tool setup and dependency hashes are recorded in the manifests. The example runs phases sequentially. The measured run overlapped some phases on separate issues and used up to four parallel calls per primary cohort. Hardware and provider contention affect time.

The shared container runner and delegation runtime changed mid-experiment. I kept using the versions from `208da386` for the whole study. The following commands do that in a private directory without editing the shared runner. They require Python 3.11 or newer for `-P`.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
source_run=$(cd "${REPAIRS:?Set REPAIRS to the original repair directory}" && pwd)
run=$(mktemp -d)
echo "$run"
mkdir -p "$run/pin/benchmarks/harness"
git archive 208da386 skills/delegate | tar -xf - -C "$run/pin"
git show 208da386:benchmarks/harness/swebench_container_runtime.py \
  > "$run/pin/benchmarks/harness/swebench_container_runtime.py"
export PYTHONPATH="$run/pin/benchmarks/harness:$PWD/benchmarks/harness"
cd benchmarks/harness
for name in original fresh; do
  src=()
  if [[ "$name" == original ]]; then src=(--source "$source_run"); fi
  python3 -B -P -m boundary_grade "$name" "$run/$name" --calibrate --jobs 1
  python3 -B -P -m boundary_run "$name" "$run/$name" --live --jobs 4
  python3 -B -P -m boundary_route "$name" "$run/$name" "${src[@]}" --jobs 1
  python3 -B -P -m boundary_revise "$name" "$run/$name" "${src[@]}" --live
  python3 -B -P -m boundary_grade "$name" "$run/$name" "${src[@]}"
done
python3 -B -P -m boundary_report --export "$source_run" "$run/original" "$run/fresh" \
  --csv "$run/primary.csv"
python3 -B -P -m boundary_pi "$source_run" "$run/pi" --live
for phase in replay revise grade; do
  python3 -B -P -m boundary_pi_recovery "$source_run" "$run/pi" "$phase" --live
done
python3 -B -P -m boundary_pi_report --export "$source_run" "$run/pi" --csv "$run/pi.csv"
python3 -B -P -m boundary_worker --root "$run/worker" --live --jobs 3
python3 -B -P -m boundary_worker --root "$run/worker" --export "$run/worker.csv" --jobs 2
BASH
```
