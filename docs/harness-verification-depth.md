# How much does a second regression catch?

The [follow-up on choosing effort before launch](harness-preflight-routing.md) tested 236 fresh repair pairs and three rounds of 30 reconstructed worker assignments. The rule tied high on fresh repairs but chose high for every reconstructed brief.

**Keep high effort as the general default. Leave automatic revision opt-in.** On 100 fresh historical repairs, starting low and escalating on a failed targeted regression cost **39.7% more per verified repair** than starting high once. Low alone matched high's total of 58 verified repairs and cost 27.4% less, with four different wins in each direction. It is the more promising option for cheap first attempts where a parent can check the work. This sample leaves too much uncertainty to claim equivalent quality.

![Cost per verified repair for the three policies and the outcomes of 34 revisions](harness-samples/verification-depth.png)

## Did the earlier routing result hold up?

No. The [earlier Django study](harness-adaptive-repairs.md) suggested an 8.4% saving after we saw the scores. We froze that rule in `95c6377e` and tested it on 100 new issues. **Routing** means start low on 77 issues with a targeted public regression, allow one high revision on failure, and use high alone on the other 23. The two single-attempt policies run the same first public check. The independent grade requires all tests in the calibrated task suite, including withheld regressions.

| Policy | Verified | Wrong among public passes | Model spend | Cost per verified | Median time per task | Seconds per verified | Tools |
|---|---:|---:|---:|---:|---:|---:|---:|
| High alone | 58/100 | 10/68 (14.7%) | $1.7510 | 3.02¢ | 139.7 s | 324.6 | 2,435 |
| Low alone | 58/100 | 8/66 (12.1%) | $1.2718 | 2.19¢ | 104.3 s | 279.8 | 1,982 |
| Routing | 61/100 | 14/75 (18.7%) | $2.5718 | 4.22¢ | 158.3 s | 412.8 | 3,332 |

Routing won six pairs and lost three against high (two-sided exact sign test p = 0.508). The 95% paired bootstrap interval for cost per verified repair was **15.0% to 68.7% more**. For time it was 3.7% to 54.4% more, with a point estimate of 27.2%. On the 77 targeted issues alone, routing verified 41 versus 38 and cost 46.0% more per verified repair (12.9% to 84.8% more). The one-sided quality lower bounds were −6.28 percentage points overall and −8.05 on targeted issues. Both comparisons missed both thresholds. Even perfect agreement would leave this conservative lower bound at −3.62 points with 100 pairs.

Low alone saved 27.4% per verified repair (14.4% to 38.5% cheaper) against high. Its time difference ranged from 29.0% faster to 4.9% slower. Its quality lower bound was −8.83 points. Report these as secondary comparisons. Each task had only one initial draw per effort.

### Why the cost went up

The low starts saved $0.3361 on the 77 targeted issues. The first check rejected 32 failing patches and two unusable submissions. The resulting **34 revisions cost $1.1570**. Nine revisions passed the public check, five of those still failed the full suite, and four recovered a repair. That is 28.9¢ of extra spend per recovery. Six other low patches passed the first check while failing the full suite, so they never received feedback. Existing tests alone accepted every submission in their group, including three incorrect high patches and two incorrect low patches.

| Source | Issues | Verified high / low / routing | Routing revisions | Verified recoveries | Revision spend |
|---|---:|---:|---:|---:|---:|
| Django Verified | 27 | 26 / 25 / 26 | 1 | 1 | $0.0146 |
| Django full split | 43 | 23 / 23 / 25 | 16 | 2 | $0.4278 |
| SymPy | 25 | 7 / 8 / 8 | 16 | 1 | $0.6583 |
| Sphinx | 5 | 2 / 2 / 2 | 1 | 0 | $0.0563 |

The panel deliberately favors issues with several regressions. The routing rule was essentially cost neutral on the 27 Verified issues ($0.2705 versus $0.2717 for high). The 68 issues from full Django and SymPy generated 32 of 34 revisions. These differences are descriptive. Difficulty, repository and available tests vary together.

### Does a second test help?

Only 40 issues had two separately calibrated methods covering distinct behavior and at least one withheld regression. In this subset each policy allows one high revision. The same initial patch is used at both depths. Comparing identical patches isolates the extra detections from the second check. Whenever the feedback changed, we sampled a fresh revision. Those outcomes reflect both the feedback and model randomness.

| Start and number of checks | Revisions | Verified | Wrong among public passes | Cost per verified | Median per task | Seconds per verified | Tools |
|---|---:|---:|---:|---:|---:|---:|---:|
| Low, one | 19 | 19/40 | 7/26 (26.9%) | 5.37¢ | 101.0 s | 469.2 | 1,394 |
| Low, two | 19 | 20/40 | 4/24 (16.7%) | ≥6.97¢ | 110.7 s | 610.3 | 1,568 |
| High, one | 16 | 20/40 | 6/26 (23.1%) | 6.47¢ | 133.9 s | 461.1 | 1,556 |
| High, two | 17 | 19/40 | 6/25 (24.0%) | 7.75¢ | 136.7 s | 553.3 | 1,653 |

* **Initial submissions.** The extra check rejected zero of the 21 low passes and one of the 24 high passes (Django 13607). Three low and five high submissions passed both checks and failed the full suite. Separate methods often failed together.
* **Same final patch.** As a post hoc check, apply the second test to all 26 public passes from each one-check policy, without another revision. Reuse 46 isolated results and [run the six missing checks](harness-samples/verification-recheck.csv) on frozen patches (22.0 seconds). This rejected two of seven incorrect low-start passes and one of six incorrect high-start passes. Five incorrect patches still passed in each group. All verified repairs survived.
* **Different feedback.** Including both failures in the revision brief can change the patch. Low with two checks gained Django 12091 and high with two lost Django 14109. Both paired comparisons had just one discordant verified result (p = 1). The difference in false accepts cannot all be credited to a stricter final check. These observations give little reason to require a second method by count alone. Prioritize a test of a different failure mode.

One pending model request in the low two-check arm prevents a complete price comparison. The table shows its metered minimum. Omitting that entire pair leaves 39 issues and a 34.8% cost increase per verified repair relative to one check (exploratory). The high two-check cost increased 19.9% (4.3% cheaper to 57.1% more expensive).

### Accounting and sensitivity

| Totals across 100 | Requests | Uncached input | Cached input | Output | Reasoning within output | Model seconds | Between calls | Public checks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| High | 2,038 | 3,995,252 | 61,957,652 | 1,609,664 | 1,201,528 | 6,788 s | 8,432 s | 1,814 s |
| Low | 1,784 | 3,007,194 | 40,994,544 | 1,162,908 | 832,671 | 5,200 s | 7,438 s | 1,923 s |
| Routing | 2,886 | 5,497,231 | 85,059,784 | 2,486,771 | 1,933,761 | 10,311 s | 10,649 s | 2,216 s |

These are estimated USD at $0.15 per million uncached input tokens, $0.003 cached and $0.60 output. Actual provider invoices were unavailable. Count each shared attempt once per policy. The 278 distinct blind submissions (200 starts and 78 revisions) cost at least $6.3648. The 24 separate launcher runs cost an additional $0.2530. The blind study's 124 passes, 142 observed failures and 12 invalid submissions leave no unresolved grades. The timing includes selection, worker setup, model calls, gaps, teardown where measured and assigned local checks. Gaps include tool execution. Machine load and concurrent Podman jobs affected wall time. These sums describe serial work per policy, excluding calibration and hidden grading. Intervals use 10,000 paired task resamples, seed 191230.

All five timeouts count in their applicable arms. The primary comparison includes four fully metered interruptions. Only the low two-check arm used the partially metered Sphinx 8539 revision. SymPy 19885 alone hit 900 seconds on both starts and the low-start revision, costing $0.2826 combined. Excluding that issue leaves routing 36.2% more expensive per verified repair. The 100 issues have 99 distinct base commits. Excluding both SymPy 21259 and 21260, which share a base, leaves a 36.9% increase. Both checks are post hoc.

## Did the savings survive the production launcher?

**Low was cheaper here, but the revision path never activated.** After grading the 100 blind issues, we ran the installed `delegate worker` on [eight earlier dsdig fixtures](../benchmarks/harness/revision_cases.json). The 16 checked runs all passed the visible test without revision. Independent replays agreed, including eight passes in the separate control. **All three arms failed the same four tasks on hidden tests.** This is a workflow check on known fixtures. It cannot validate the economics of a live revision.

| Launcher setting | Verified | Wrong among visible passes | Cost per verified | Median per task | Seconds per verified | Median launcher overhead | Tools |
|---|---:|---:|---:|---:|---:|---:|---:|
| Low with `--repair-check` | 4/8 | 4/8 | 1.70¢ | 29.9 s | 70.1 | 1.24 s | 76 |
| High with `--repair-check` | 4/8 | 4/8 | 2.08¢ | 32.1 s | 84.5 | 1.25 s | 87 |
| High with the same visible assignment, no automatic check | 4/8 | 4/8 | 2.54¢ | 33.1 s | 94.6 | 0.12 s | 96 |

With checks enabled, low cost 18.2% less and took 17.0% less total time than high. It was cheaper on six of eight tasks. Launcher overhead is process duration minus the metered worker duration, including checks when enabled. The observed difference between the two high overhead medians was 1.14 seconds. The high arms use independent model runs. Their total spend difference cannot be attributed to the launcher. Each arm includes 1.90 seconds for automated shortlist lookup across eight tasks. Human review time and independent grading are excluded.

The [24-run ledger](harness-samples/verification-launcher.csv) records actual model use, timings, decisions and run IDs. Each shortlist searched 72 memories and returned five candidates. The parent selected the same 180-byte pytest note for all eight. Within each task the initial messages matched after normalizing the two absolute worktree paths in FreeHand's environment header. The raw paths contained the arm names. The first scheduled job (`table` high control) ran alone as a smoke test. The rest ran in seeded order with up to four workers. All workers used offline Bash, hybrid memory and compact-both.

The passing tasks were `decade`, `endpoints`, `floor` and `overlay`. Every arm missed the same withheld cases for `table` (conflicting voltage evidence, units and typical values), `ink` (an orphan source branch), `model` (forced log fits and minimum count) and `rectangles` (short shape). The next useful experiment is to test acceptance criteria for those kinds of edge cases on fresh fixtures, holding the submitted patches fixed. Adding another worker after a public failure cannot repair a false pass.

## Replaying the results

The [attempt ledger](harness-samples/verification-attempts.csv) has one row per model run. The [screen](harness-samples/verification-screen.csv) records the 204 controls from the eligible roster, including 103 rejected controls (13 with at least one timeout) and one spare qualifying issue. Two SymPy second probes matched multiple tests and Django 10997 passed its second probe on the base version. Of 41 pairs that calibrated independently, Django 11622 repeated an inherited test on another field variant. This leaves 40 double, 37 single and 23 existing-test cases.

Run from the repository root for offline replay. The plot needs Matplotlib. The private export and new live runs are described below.

```bash
/bin/bash
set -eo pipefail
python3 -B benchmarks/harness/verify2_report.py
python3 -B benchmarks/harness/verify2_recheck.py
python3 -B benchmarks/harness/verify2_launcher_report.py
python3 -B benchmarks/harness/verify2_plot.py
```

## Protocol frozen before model trials, 19 December 2026

Follow up [the original adaptive study](harness-adaptive-repairs.md). Use Fireworks DeepSeek 1214 Standard, compact-both FreeHand, offline Bash, one fixed parent-reviewed memory selection per issue and paired low and high efforts in seeded blocks. No change to production settings during the study.

**Primary comparison.** Route to low with one high revision on failure of the first independently calibrated public regression. Otherwise start high and stop after that submission. Compare to high alone. Use all 100 and separately the subset that routes to low. Require both a one-sided 95% quality lower bound above −3 percentage points and an upper paired 95% cost-per-verified ratio below 0.95 on both groups before recommending automatic routing. Use a conservative paired bound from simultaneous exact marginal bounds on the two discordant probabilities. Treat cost intervals as task-bootstrap estimates. No optional stopping based on scores.

**Verification depth.** On issues with at least three distinct failing methods, reserve at least one for hidden grading. Compare low with one public check, low with two and high with two. Each gets one high revision if any assigned check fails. Also report high with one for context. Check separate test methods, exclude parameter-only variants and inspect the behavior of the second method before scoring. Use the same first check throughout. Each must fail alone on the base version and pass alone with the upstream change. Keep control failures and downgraded eligibility visible. With one failing method, reserve it and use only already passing original tests as public evidence. With two, make one public. Never disclose hidden results.

The initial worker cannot see the post-submission tests. Share each initial patch across applicable policies. Run both public checks independently even if the first fails. Give a fresh reviser the original brief, patch and failing public names only. Share a revision only for identical initial attempt and feedback. Missing or test-editing patches fail the public submission requirement and the reviser starts on the base tree. An unavailable check cannot pass. Record infrastructure interruptions and preserve receipts. No retries for disappointing outcomes. Grade each unique submission in a fresh checkout against the complete suite including withheld failures. Count a public acceptance as false when the complete grade fails. Separate missing evidence from demonstrated failures.

**Selection.** Screen the remaining 40 Django Verified candidates in prior order. Target 30 more issues from the unused SymPy and Sphinx tail of the [neighbor screen](harness-neighbor.md), prioritizing Sphinx and multiple listed failures within repository. Fill the remaining places from full SWE-bench Django, prioritizing issues with at least three listed failures. Exclude Verified IDs and commits from full, earlier screens and duplicate descriptions or matching test patches and targets. Use seed 191230 for fresh shuffles and preserve exact rosters. Require working offline base and reference controls. This deliberately enriched panel measures conditional effects. Its mix need not match production. Disclose any shortfall.

**Accounting.** Charge every policy its own calls, failed attempts, selection, elapsed worker time, assigned public checks and rechecks, including shared work. Exclude control setup and hidden grading from deployable latency. Report false accepts among public passes, missed defects, verified counts, costs per success, time, tools and paired uncertainty. Price model usage using the same local estimates as the earlier study. Run a separate production launcher check after the main study using historical dsdig regressions, normal shortlist review and actual delegate --repair-check. Separate visible-test behavior, telemetry and overhead from the blind benchmark. These are workflow replications on earlier fixtures.

## Verification design and failure controls

1. **Missing evidence.** Missing grades, incomplete pairs, changed inputs or incomplete usage stop export. A completed check that cannot establish an expected outcome is unverified. A grading timeout or unavailable runtime gets its own receipt. Both count as no verified success. Show unresolved public accepts separately and calculate false acceptance on resolved accepts.
2. **Monotonicity.** A passing grade needs a successful return and every required passing identity. Removing one required test, omitting all results, recording a failure or losing the runtime cannot pass. A second check adds a requirement. A new revision gets a new grade.
3. **Preconditions.** Calibrate the failing base, passing reference and each isolated probe. For a test with no public reproduction, require the original test inventory to pass identically on base and reference. External grading uses fresh offline checkouts. A changed or empty submission cannot reuse a pass.
4. **Source of truth.** Match exact method names, count subtests and parameter groups once, and inspect the second method's behavior. Bind control files, source commits, image IDs, worker and grader code, prompt, patch, selected notes and raw model records. Check block manifests again during export. The CSV replay checks arithmetic and pairing. It cannot certify the original test runs without private records.
5. **Persistence.** Keep the submission, ordered public feedback and complete grade separately. Grading follows a per-task submission freeze. On resume, compare existing receipts. A recorded unavailable check stays unavailable. A missing worker receipt requires inspection before resuming.
6. **Provenance.** The same calibrated first regression applies in both depths. Charge shared attempts and only the tests assigned to each strategy. In the baseline, run the first public check for measurement with no revision. The production study has its own unchecked high-effort control. Keep the public decision, independent grade and estimated cost distinct.
7. **Known failures.** Tests cover a lost runtime, a forged pass after interruption, absent expected tests, changing attempt cost, duplicate workers, missing trials, zero discordant pairs and a second check changing the feedback. Test the actual verbose SymPy terminal format with both success and failure. See the [focused tests](../benchmarks/harness/test_verify2.py).
8. **Effect and runtime.** The prior parser missed a last test line of the form `test_name F [FAIL]`. This study strips only the trailing file status on recognized test lines and still requires a matching test identity and return code. Five preliminary SymPy controls were archived and rerun before SymPy submissions. The first 20 private request audits took 0.172 seconds in total. The 100-pair bootstrap example took 0.231 seconds for 10,000 resamples. Report the cost of real checks separately.

### Implementation notes

The original 40 remaining Verified candidates yielded 30 passing controls. Three IDs appeared on a previous screening list. The exclusion of those IDs and a session-related issue left 27 eligible. Additional screening excludes out-of-scope subject matter. The earlier Django order uses seed 191226, full-split candidates use 191230 and the earlier block scheduler retains seed 191227. Keep the original and extended Django panels separate when interpreting transfer. The full split has less curation than Verified.

The blind benchmark uses the launcher sources at `95c6377e`. Another session changed the reviewer instructions during the study. A fingerprint check paused work, and the original code was restored in a private copy. No worker trials were repeated. To re-audit the original private runs, use a separate archive of this report's revision with `skills/delegate` from `95c6377e`. This reproduced all three blind CSVs byte for byte. The study normalizes issue text to LF when reading a brief and stores the earlier exclusion IDs in `verify2_prior.json`.

The benchmark Mac has the pinned SWE-bench Verified parquet, the full SWE-bench test parquet with SHA-256 `db4f70ef735b3162c74801ddcdf8d7bae8d704193788c6d844f898c20b571cbb`, the historical ARM64 Podman images, DuckDB and Python 3.14. For a new run set `FULL` to the full parquet's absolute path. Use a private scratch directory. The launch, public and native live steps incur model charges.

```bash
/bin/bash
set -eo pipefail
umask 077
root=$(mktemp -d "$HOME/.local/state/delegate/verify2.XXXXXXXX")
cd benchmarks/harness
python3 -B verify2_study.py "$root" "$FULL" verified
python3 -B verify2_study.py "$root" "$FULL" extra --jobs 3
python3 -B verify2_study.py "$root" "$FULL" other --jobs 2
```

Before scoring, inspect the first two isolated tests for distinct behavior in every selected issue with two passing controls. Review the project-safe notes in `verify2_run.py` and `adaptive_memory.py`. In `$root/depth/ID.json` save `{"task":"ID","checks":["first method","second method"],"distinct":true,"reason":"behavioral distinction"}` with the actual names from `control/ID.json`. Use false for redundant checks. Preserve that decision if replaying. The live study streamed frozen blocks during the remaining controls. The following sequential version uses the same order.

```bash
python3 -B verify2_resume.py "$root" "$FULL" launch --jobs 5
python3 -B verify2_resume.py "$root" "$FULL" public --jobs 4
python3 -B verify2_resume.py "$root" "$FULL" full --jobs 2
mkdir "$root/export"
python3 -B verify2_report.py --export "$root" "$FULL" --data "$root/export"
python3 -B verify2_recheck.py --export "$root" "$FULL" --data "$root/export"
```

### Interrupted attempts

Two early interruptions at the existing 900-second worker limit left no submitted patch. An initial high attempt on SymPy 19007 ended during a tool call. A two-check revision on Sphinx 8539 ended during a model request. Preserve both as invalid submissions. The initial attempt is still charged. The second revision's completed requests provide a lower bound. Omit comparisons with incomplete pricing. The first 40 responses on that revision cost an estimated $0.03281793. These interruptions coincided with heavy shared-machine load. This does not establish a cause.

A receipt requires the error record, actual assignment, model route, prompt, exact attempt identity, elapsed time, memory, completed request counters and the single pending tool or request. Missing or extra pending events, changed counts, a shifted prompt, contradictory cost and an existing nonempty submission prevent reconstruction. A separate empty patch explicitly represents no submitted change, never a successful result. The original meter remains untouched. Worker elapsed time is measured from brief creation to the meter flush on these rows, omitting container teardown. A fresh audit of the first 32 fully graded pairs, including the interrupted revision, verified 69 submissions in under two seconds.

The five interruption traces took 0.170 seconds to audit. All 15 deliberate changes to tool counts, completed requests and prices were rejected. For the post hoc second check, reuse the original isolated verdict when present and otherwise bind the new isolated result to the original patch, frozen submission and recheck script. A missing or duplicate supplemental row stops replay. A missing test result cannot count as a pass. These extra measurements never change the preregistered outcomes or timings.

### Reproducing the delegate comparison

Use the historical dsdig checkout and dependencies described in [the fixture code](../benchmarks/harness/history_fixtures.py). The visible check used a private copy of the project Python 3.11 environment with the editable dsdig install removed. Keep it outside every worker tree. The independent grader uses the original project's test environment. Run from `benchmarks/harness` on the benchmark Mac.

```bash
/bin/bash
set -eo pipefail
umask 077
d=$(mktemp -d /private/tmp/verify2-repair.XXXXXXXX)
repo="$HOME/dev/pv/ee/datasheet-chart-digitizer"
cp -cR "$repo/.venv" "$d/env"
site="$d/env/lib/python3.11/site-packages"
find "$site" -maxdepth 1 \( -name '__editable__.datasheet_chart_digitizer-*.pth' -o -name 'datasheet_chart_digitizer-*.dist-info' \) -exec mv {} "$d/" \;
python3 -B verify2_native.py prepare "$d" --memory-root "$repo"
```

Inspect each `$d/prepare/KEY/shortlist.json` before launch. Save the selected provider-safe text in `$d/memory/KEY.md`. This study selected one checkout-specific pytest import tip for every task. The same note applies to all arms and revisions. Use the same shell for the paid run.

```bash
python3 -B verify2_native.py run "$d" --python "$d/env/bin/python" --live -j 4
python3 -B verify2_native.py report "$d"
mkdir "$d/export"
python3 -B verify2_launcher_report.py --export "$d" --data "$d/export"
```

The launcher's initial check and post-run replay have separate records. The high control has only the independent replay. Each arm gets a fresh tree. Only complete records that match the original command, task, memory, process output, meter and grading files can be reused. Partial attempts block relaunch. The export checks the actual requests, efforts, selected text, tools and totals, then requires all eight matched triplets. Missing evidence stays unresolved. The [native tests](../benchmarks/harness/test_verify2_native.py) corrupt saved evidence, simulate incomplete metering and exercise a disagreement with the launcher. The [CSV tests](../benchmarks/harness/test_verify2_launcher_report.py) reject swapped assignments, duplicate runs, missing arms, impossible durations and incorrect prices.

Replaying the private receipts and reviewing the request traces for all 24 launches took 0.258 seconds including Python startup. The public CSV replay checks arithmetic and pairing. It has no access to the private assignments or hidden grading environments.
