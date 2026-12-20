# Does low effort save money across more repositories?

19 December 2026 · [Round 1](harness-samples/effort-transfer.csv) · [Round 2](harness-samples/effort-transfer2.csv) · [Round 3](harness-samples/effort-transfer3.csv) · [Controls](harness-samples/effort-controls.csv) · [Reproduction](#reproduction)

**Use low effort for routine FreeHand repairs when independent checks can catch misses. Keep high as the general default.** On 102 additional issues in 11 Python repositories, low cost 32% less and took 29% less time per verified repair over three rounds. It also produced nine fewer verified repairs across 306 paired attempts. Two issues accounted for six of those nine net losses. The experiment leaves meaningful uncertainty about quality on new work. A [checkout problem](#generated-files-in-scikit-learn) depressed both scores equally. After correction, low verified **264/306** and high **273/306**.

The tested combination is FreeHand `compact-both` with DeepSeek 1214 Standard and no memory. For a worker with reliable acceptance tests, select `--effort low` if the route allows it. Check the actual route before relying on the setting. Use high when an error would be hard to detect or when a concrete failure needs follow-up. Applying these results with the usual memory selection is an extrapolation. Estimates exclude the cost and time of independent checks. Neither the installed default nor repository rules were changed.

The [adaptive workflow follow-up](harness-adaptive-repairs.md) ran 100 new Django repairs with shortlisted notes and six Go and TypeScript extensions. One high-effort revision recovered all three Django failures that public checks exposed. Those checks missed 14 more low-effort failures.

![Mean cost per attempt by issue and paired changes in model cost and worker time per verified repair](harness-samples/effort-transfer.png)

## What repeated

All 102 candidates passed both controls. Each round launched 102 workers at each effort. We divided total estimated spend and summed client seconds, including failed repairs, by verified repairs at that effort. A negative change favors low. The first round was the primary comparison. The table, chart and analyses below preserve the original frozen scores except where explicitly corrected.

| Round | Verified high / low | Cost per verified high / low | Cost change, paired 95% interval | Seconds per verified high / low | Time change, paired 95% interval |
|---|---:|---:|---:|---:|---:|
| 1 | 91 / 86 | 1.127¢ / 0.755¢ | −33.0% (−44.2 to −19.7%) | 68.8 / 48.9 | −28.9% (−40.2 to −15.9%) |
| 2 | 89 / 88 | 1.089¢ / 0.790¢ | −27.5% (−38.2 to −13.3%) | 73.9 / 57.0 | −22.9% (−34.1 to −8.1%) |
| 3 | 90 / 87 | 1.153¢ / 0.746¢ | −35.4% (−43.9 to −25.7%) | 77.0 / 50.6 | −34.3% (−46.0 to −20.0%) |
| All | 270 / 261 | 1.123¢ / 0.763¢ | **−32.0% (−39.5 to −24.6%)** | 73.2 / 52.2 | **−28.7% (−36.7 to −19.9%)** |

Across all three attempts per issue, low spent less on 93 issues and was both faster and cheaper on 79. Leaving out one repository at a time kept the saving per verified repair between 29.1% and 33.6%. Three attempts on the same issue share one unit in the paired bootstrap. The sample contains 102 distinct issues.

In the first round, high alone verified six repairs and low alone verified one. The exact paired p-value was 0.125. Across rounds the pass rates were 88.2% at high and 85.3% at low. The paired change was −2.94 percentage points (95% interval −6.54 to +0.33). The cost and time savings are more consistent than the size of the quality difference.

The reported intervals use 5,000 bootstrap draws. Sampling noise shifted the lower endpoint for quality by one repair. Low passed three fewer times on two issues, twice fewer on one and once fewer on five. It tied on 90 and passed once more on four. Convolving that empirical distribution 102 times and dividing the total by 306 gives a central 95% bootstrap interval of **−6.86 to +0.33 percentage points** without simulation noise. The checkout correction leaves these differences unchanged.

The [source search comparison](harness-repair-locations.md) had 44/52 verified at each effort in its stock arms. Combining those attempts with **round one only** gives high 135/154 and low 130/154, with 33.8% lower cost and 34.5% less time per verified repair at low. This secondary comparison spans two periods with different host and provider load.

## Where low saved money

| Total over 306 attempts per effort | High | Low | Change |
|---|---:|---:|---:|
| Estimated spend | $3.0331 | $1.9926 | −34.3% |
| Client seconds | 19,776.6 | 13,623.3 | −31.1% |
| Bash calls | 5,345 | 3,901 | −27.0% |
| Model requests | 4,618 | 3,772 | −18.3% |
| Uncached input tokens | 7,900,803 | 5,566,049 | −29.6% |
| Cached input tokens | 84,751,792 | 48,974,668 | −42.2% |
| Output tokens | 2,656,137 | 1,684,561 | −36.6% |
| Of which reasoning tokens | 1,791,082 | 1,035,200 | −42.2% |

Of the $1.0405 estimated difference, $0.4535 came from fewer reasoning tokens, $0.1294 from other output, $0.3502 from uncached input and $0.1073 from cached input. The first three tool results were 4.9% larger at low, but total tool bytes fell 26.7%. Low made fewer tool calls and carried less text across later requests. This is a breakdown of the bill under the study rates. It cannot separate how much of the saving was caused by each change in behavior.

The cache hit rate actually fell from 91.5% to 89.8% of input tokens at low. Both efforts kept the request prefix intact throughout all 306 attempts. Low still sent 2.33 million fewer uncached tokens because it sent so much less input overall.

### Where the time went

Using the corrected grades, low saved **20.84 seconds per verified repair**. About 62% of that saving came during model requests. The [trace timestamps](../benchmarks/harness/focus_trace.py) also show shorter gaps between requests. Those gaps include Bash execution and harness work. The trace cannot separate them or distinguish prompt processing from generation inside a request.

| Seconds per verified repair after correction | High | Low |
|---|---:|---:|
| Model requests, including network time | 45.73 | 32.86 |
| Between a response and the next request | 26.11 | 18.11 |
| Remaining client time | 0.60 | 0.63 |
| Total | **72.44** | **51.60** |

If low alone needs an extra check on every attempt, its time advantage disappears at about **18 seconds per check**, and its cost advantage disappears at **0.31¢ per check**. These are separate break-even estimates holding the verified counts fixed. Each is the difference per verified repair multiplied by 264/306.

For scale, the [upstream repair controls](harness-samples/effort-controls.csv) averaged 17.89 seconds per check. Adding each issue's `gold_s` once per attempt at **both** efforts gives 92.50 seconds per verified repair at high and 72.34 at low, a 22% saving. Charging that time only at low brings the two within 0.11 seconds. This calculation uses control timings as a proxy. Actual check times vary with the patch and host load.

The [second grading pass](#replay-checks) let us measure the checks on submitted patches directly. Excluding the two scikit-learn issues where patch extraction distorted the timing, the 300 checks at each effort took 2,617.31 seconds at high and 2,623.87 at low. Adding them to worker time yields **81.99 versus 61.54 seconds per verified repair**, a 25% saving. These are summed durations from separate runs. Concurrent execution changes wall time.

## Which failures matter?

On 81 issues both efforts passed all three times. On eight both failed all three times. Four issues had more passes at low and eight had more at high. One further issue had one pass at each effort. Low changed verdict across rounds on nine issues, high on five. After the checkout correction the first two counts become 82 and seven respectively.

Two issues passed three times at high and never at low.

- **Astropy 14365** asked for case-insensitive QDP commands. All three low patches changed the command pattern. The high patches also handled lowercase `NO` data values and applied case-insensitive matching to the whole line pattern. Only high passed the held-out round-trip case.
- **Seaborn 3187** concerned legend labels for large numbers. The first two low patches changed only the scale implementation. They passed one new check and missed the relational plot legend. The third touched both files but failed both new checks. All three high patches changed both the scale and the shared utility and passed both checks.

We found these examples after grading. They suggest testing another representation or caller of the same behavior when possible. Choosing effort by issue type would need a separate evaluation.

### What if a check could identify every miss?

In an exploratory replay, start with low and use the fresh high attempt from the same round whenever the hidden grader rejects low. This selects 45 extra attempts. Thirteen recover the repair. Charging all 45 gives 274/306 verified, 0.982¢ and 65.3 seconds per verified repair. The calculation grants perfect selection, charges nothing for checking and gives the second worker no feedback. A production workflow would have to pay for checks and could miss failures. In the [earlier study](harness-repair-effort.md), a public reproduction missed seven of eight low failures. Keep automatic retries off without reliable evidence of failure.

### How interruptions affected the estimates

The relay left five original attempts incompletely metered, four high and one low. Each had one timeout or incomplete stream and was rerun once. No worker reached the overall 900-second deadline. We preserved [the original receipts](harness-samples/effort-interruptions.json). The original patches and replacements received identical pass/fail verdicts in all five cases, including two byte-identical patches. These transport retries are separate from the hypothetical escalation above.

The 612 complete attempts cost an estimated $5.0256. The original 105 metered responses added $0.0731, for $5.0987 in known usage. Five requests have unknown cost. Including the known retry spend and original client time gives 32.1% lower cost and 34.0% less time per verified repair at low. Dropping all six observations for each affected issue instead leaves high at 258/291 and low at 249/291, a 34.8% cost saving and a 31.6% time saving per verified repair. Actual starts were low-first on 51 of 102 issues in every round.

### Generated files in scikit-learn

The original grader could not apply 11 of the 612 submitted patches. All 11 were on two scikit-learn issues. The control checks apply the supplied upstream patch directly. Worker patches go through an additional extraction step. On these images the extractor included untracked generated files that already existed in the untouched guest. Git then rejected those files as additions when applying the patch to another guest.

I reproduced both clean checkouts and [compared complete file diffs byte for byte](../benchmarks/harness/effort_artifacts.py). Issue 14141 had 20 pre-existing generated Cython files and 25747 had one. I removed only identical new-file diffs from separate copies and reran all 12 held-out checks. A file with even a one-byte difference remains in the submitted patch. The originals and [diagnostic results](harness-samples/effort-artifacts.json) are separate.

| Three-round analysis | High verified | Low verified | Low cost change per verified | Low time change per verified |
|---|---:|---:|---:|---:|
| Original protocol | 270/306 | 261/306 | −32.0% | −28.7% |
| After removing unchanged generated files | 273/306 | 264/306 | −32.1% | −28.8% |
| Excluding both issues | 270/300 | 261/300 | −32.1% | −28.8% |

Every attempt on 14141 passed after correction. Every attempt on 25747 applied and failed the new check. The corrected first round was 92 versus 87, with a 33.1% cost saving at low. Future calibration should pass an untouched checkout through patch extraction and flag any nonempty result before launching paid workers. This study leaves the pinned extractor unchanged.

### How much did Django and SymPy influence the result?

These two repositories supplied 60 of 102 issues. Splitting the corrected results after grading shows similar cost savings on both sides. Seven of the nine net losses at low effort came from the other nine repositories. The smaller group includes both cases where low missed all three attempts and high passed all three. This split is exploratory.

| Issues | High verified | Low verified | Low cost change per verified | Low time change per verified |
|---|---:|---:|---:|---:|
| Django and SymPy (60) | 159/180 | 157/180 | −32.6% | −30.2% |
| Other repositories (42) | 114/126 | 107/126 | −31.6% | −26.7% |

## Protocol fixed before worker launches

The earlier low-effort result came from 36 historical repairs. The later location experiment used those issues and 16 more. This comparison excludes all 52. It asks whether low effort is cheaper on additional work when a separate acceptance check exists. Ordinary delegation often lacks that check.

**Primary outcome** — Estimated model dollars spent per verified repair, low relative to high. Count failed attempts in spend and client time. Report the paired change in verified repairs, summed worker seconds per pass, output and reasoning tokens, uncached input, tool calls and model requests. Include paired 95% bootstrap intervals over issues, discordant passes and sensitivity to leaving each repository out. Treat repository breakdowns as descriptive. Keep the 52 earlier issues separate and use only their stock attempts for a secondary combined comparison. One pair per issue cannot prove equivalent accuracy.

### Cases and controls

The [catalog](../benchmarks/harness/effort_catalog.json) contains 102 candidate issues from 11 Python repositories. Earlier screening for the compact prompt experiments supplied candidate IDs, revisions and available local runtime images. The source table names are recorded in the catalog. We excluded all issues from the location panel, including Django 15957 and Sphinx 9602, before launching any workers. This is a new sample for the effort comparison. Some issues have been used for other prompt experiments. Django and SymPy together account for 60 candidates.

[Recalibrate](../benchmarks/harness/effort_controls.py) every candidate using the pinned dataset and offline image. Apply the upstream tests in separate clean guests on the original code and the upstream repair. Require all expected failures on the original, every regression fixed upstream and all required passing checks preserved in both runs. Publish the outcome for every candidate. Use only issues passing both controls, without selecting on worker grades. Record missing or failed controls explicitly.

### Launch and evaluation

Use the [paired order](../benchmarks/harness/effort_order.py) with seed 190321. Randomize the issue order. Assign first effort within each repository and globally with counts differing by at most one. Reverse the effort on the second sweep through the same issue order. Use the same task, FreeHand compact-both system prompt, ordinary Bash tool, no memory, offline guest and Fireworks DeepSeek 1214 Standard model. Only reasoning effort changes. Include the first client check once in the schedule.

The [runner](../benchmarks/harness/effort_pair.py) freezes all submissions before grading. Preserve the 900-second benchmark deadline. A worker reaching that deadline counts as a failure even if its patch looks promising. The runner stops on such a timeout and requires separate accounting before analysis. None occurred here. An unmetered request makes full spend unknown. Report available usage separately and show the effect of excluding the whole issue from paired cost calculations. Replace only confirmed infrastructure interruptions. Preserve original attempts and account separately for retries. Never retry because of an outcome. Use the same hidden grader and [usage rates](harness-repair-focus.md#what-the-measurements-include) as the preceding experiments. Worker seconds exclude checkout, cleanup, grading and queue time.

### Verification requirements

1. Reject missing controls, requests without usage in completed runs, incomplete pairs, changed inputs and inconsistent grades. Keep a failed calibration distinct from a failed repair.
2. Reject duplicate tasks and invalid counts, including far beyond the expected range.
3. Exercise the real historical environments and verify a metered client before continuing. Check the actual model, effort, tool schema, task and system messages in the archived requests.
4. Bind the dataset, image, base revision, prompt, code and control results to each run. Include the task, effort and run ID in the individual grade receipt even for identical patches.
5. Freeze all attempts before scoring. A stale receipt must not be reused across runs.
6. Keep compact public tables separate from the private proofs of grading and model usage. A zero-pass denominator leaves cost per pass undefined.
7. Test a known alteration and measure replay time before accepting the export.
8. Count a success only if the submitted patch applies, leaves tests unchanged and passes the held-out checks. A worker's self-assessment cannot override them.

### Replication plan added during round one

After 88 metered attempts and before inspecting any grades on these 102 issues, we added two full repeats with seeds 190322 and 190323. The first round ran faster than budgeted. Retain the original first round as primary. Use the same cases and launcher for the repeats. Freeze each full round before grading it. Do not select or drop tasks using earlier results. Run at most four worker clients at a time. Grading a frozen round may overlap the next round. For combined intervals resample all six observations for an issue together. Show each round and check how often the verdict varies across attempts at the same effort.

## Reproduction

The first block uses the exported tables and Python. Only the plot needs Matplotlib.

```bash
/bin/bash -e -o pipefail <<'BASH'
python3 -SB benchmarks/harness/effort_transfer.py
python3 -B benchmarks/harness/effort_transfer_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_effort_transfer.py'
python3 -B -m unittest discover -s benchmarks/harness -p 'test_effort_order.py'
python3 -B -m unittest discover -s benchmarks/harness -p 'test_effort_artifacts.py'
BASH
```

For the second block use the local dataset, pinned ARM64 Podman images, worker credentials for new launches and the [historical environment](harness-repair-effort.md#reproduction). `EFFORT_ROOT` holds private directories `calib`, `effort`, `effort2` and `effort3`. Replaying an existing experiment also requires its transcript archive. A new experiment with `NEW_EFFORT_RUN=yes` and a fresh root launches **612 paid workers** if all controls pass. Inspect any failed calibration before proceeding. The client check counts once. The original run used three concurrent clients initially and four after the first interruption. This example uses four after the check.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
work=$(mktemp -d)
echo "$work"
mkdir "$work/pin"
git archive e1391a38 benchmarks/harness | tar -xf - -C "$work"
git archive 5eb3f7cf benchmarks/harness/{historical_suite.py,historical_repairs.json,swebench_bench.py} | tar -xf - -C "$work/pin"
git archive 208da386 skills/delegate benchmarks/harness/swebench_container_runtime.py | tar -xf - -C "$work/pin"
export PYTHONPATH="$work/pin/benchmarks/harness:$work/benchmarks/harness"
root="${EFFORT_ROOT:?}"
if [[ "${NEW_EFFORT_RUN:-}" == yes ]]; then
  python3 -B -P -m effort_controls "$root/calib" --jobs 2
  python3 -B -P -m effort_pair "$root/calib" "$root/effort" --live --smoke --jobs 1
fi
for ext in csv json; do
  cp "$root/calib/calibration.$ext" "$work/effort-controls.$ext"
done
for round in 1 2 3; do
  suffix=$round
  if [[ "$round" == 1 ]]; then suffix=""; fi
  args=("$root/calib" "$root/effort$suffix" --seed "$((190320+round))")
  grade=()
  if [[ "${NEW_EFFORT_RUN:-}" == yes ]]; then
    python3 -B -P -m effort_pair "${args[@]}" --live --jobs 4
    grade=(--grade)
  fi
  python3 -B -P -m effort_pair "${args[@]}" --out "$work/effort-transfer$suffix.csv" --jobs 3 "${grade[@]}" >&2
done
python3 -SB benchmarks/harness/effort_transfer.py "$work"
if [[ "${RECHECK_ARTIFACTS:-}" == yes ]]; then
  python3 -B -P benchmarks/harness/effort_artifacts.py "$root" "$work/effort-artifacts.json" >&2
  cmp "$work/effort-artifacts.json" docs/harness-samples/effort-artifacts.json
fi
BASH
```

The standard public replay includes the separately archived interruption and checkout results. The second block re-exports the complete paired submissions. Set `RECHECK_ARTIFACTS=yes` to repeat the two baseline extractions and 12 offline grades for the original panel. A new experiment has its own transport history. Reusing the earlier interruption costs would misstate its spend.

### Replay checks

The public analysis took 1.74 seconds locally. Replaying the private submissions with the checkout correction took 58.72 seconds. The controls, all three pairs of CSV and JSON files, and the 12 diagnostic grades reproduced byte for byte. The public block regenerated the same chart in a clean checkout. All 352 harness tests passed there.

The controls covered 137 expected failures and 6,451 checks that had to stay green. Changing a required count by one or a billion caused replay to fail. The diagnostic filter rejected empty and unexpected baselines and retained files changed by one byte or a million bytes. It compares whole diffs with a fresh checkout, then runs the hidden tests on the remaining patch. A successful application alone earns no credit.

In a separate pass I ran the same [pinned grader](../benchmarks/harness/boundary_grade.py) on all 612 original submissions in fresh offline guests, four at a time. I matched the run IDs and patch hashes to the exported rows and compared the new results with the archived grades, excluding elapsed time and console output. **All 612 matched**, including the 11 original application failures. This establishes repeatability with the same tests. The corrected scikit-learn grades remain a separate analysis.
