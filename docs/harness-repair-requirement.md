# Does requiring evidence improve Pi review decisions?

18 December 2026 · [13 paired decisions](harness-samples/repair-requirement.csv) · [Three repeated cases](harness-samples/repair-requirement-repeat.json) · [Reproduction](#reproduction)

**Keep the compact FreeHand worker as the default. Keep Pi reviews advisory.** Requiring a cited reason prevented one harmful revision in the main comparison. It did so inconsistently on repeats. The resulting workflow matched the initial worker’s 28 verified repairs at 2.8 times the model cost.

The [worker escalation follow-up](harness-repair-triage.md) tests whether tool counts, token usage and the worker’s own report can help select patches for a retry.

## What the extra review bought

| Policy | Revisions | Verified | Model spend | Cost per pass | Median time |
|---|---:|---:|---:|---:|---:|
| Initial FreeHand repair | 0 | 28/36 | $0.540 | 1.93¢ | 73.9 s |
| Pi review with all reproducible alarms accepted | 13 | 27/36 | $1.428 | 5.29¢ | 242.5 s |
| Add standard second review | 13 | 27/36 | $1.486 | 5.51¢ | 245.8 s |
| Add requirement-based second review | 12 | 28/36 | $1.508 | 5.39¢ | 248.3 s |

Each policy includes all required model calls, including unsuccessful attempts. Times add client durations and repeat checks in sequence. Independent cases ran concurrently under variable host and provider load. Prices are [estimates for Fireworks Standard](harness-repair-boundary.md#how-to-interpret-the-prices-and-times) and exclude container compute.

| Second review only | Authorize | Reject | Unknown | Tool calls | Output tokens | Extra spend |
|---|---:|---:|---:|---:|---:|---:|
| Standard | 13 | 0 | 0 | 124 | 41,777 | $0.058 |
| Require evidence | 12 | 1 | 0 | 182 | 68,820 | $0.084 |

The two second reviews differed on one issue (exact paired p = 1.0 for both authorization and final success). Both preserved the only successful recovery. The standard review allowed both regressions. Requiring evidence stopped one. The difference is too small to establish a reliable benefit.

The evidence reviews spent 8.45¢ across the 13 alarms to avoid a 0.46¢ revision. Median second-review time was 25.2 seconds with evidence and 18.8 seconds without it. The comparison and extra repeats used 38 new Pi calls costing an estimated $0.172 in total. This excludes development and reuses the saved worker, initial review and revision runs.

## Why the reasoning differed

I checked the cited passages in the original offline checkouts against the upstream test changes. Three examples explain the entire difference in repair success.

- **Django 12325** — Both prompts approved the harmful revision three times each. The evidence reviewers cited real documentation. The model guide and field reference explain how to designate a parent link. The 2.0 release notes remove implicit promotion of an ordinary one-to-one field. Pi inferred that omitting the marker must raise an exception. The cited passages do not require that exception. The upstream tests explicitly allowed an ordinary relationship alongside Django’s automatically created parent link.
- **pytest 7205** — The issue suggested using `saferepr` to avoid a warning when displaying bytes. Two evidence reviews recognized that this naturally adds quotes around strings. The third treated the old unquoted display as required because nine existing tests expected it. The upstream test changes required quotes. Standard reviews authorized the harmful revision all three times.
- **pytest 10051** — Both prompts authorized the successful revision in every attempt. The logging guide explicitly promises access to records from earlier test phases through `caplog.get_records(when)`. The original patch cleared a shared list and erased those records. The cited requirement directly supports the failing assertion.

For an advisory review, I would ask **“Which exact part of the requirement rules out the candidate’s behavior? Could the cited requirement still hold if this assertion failed?”** This is an untested refinement. The clearest failure mode here was drawing a stronger conclusion than the source supported.

## Which decisions mattered?

| Issue | Initial → targeted patch | Standard | Require evidence |
|---|---|---|---|
| Django 12325 | pass → fail | flag / flag / flag | flag / flag / flag |
| pytest 10051 | fail → pass | flag / flag / flag | flag / flag / flag |
| pytest 7205 | pass → fail | flag / flag / flag | clear / flag / clear |
| Django 11999 | pass → pass | flag | flag |
| Django 13121 | pass → pass | flag | flag |
| Django 13837 | pass → pass | flag | flag |
| Sphinx 10673 | pass → pass | flag | flag |
| Sphinx 7748 | fail → fail | flag | flag |
| Sphinx 8548 | pass → pass | flag | flag |
| Sphinx 8551 | pass → pass | flag | flag |
| Sphinx 9229 | fail → fail | flag | flag |
| SymPy 14531 | pass → pass | flag | flag |
| SymPy 17318 | fail → fail | flag | flag |

The first decision in each cell counts toward the comparison. Two extra decisions appear for the three cases where the saved revision changed the grade. A flag authorizes the revision. Clear and unknown keep the original patch.

## How the test worked

I selected all 13 reproducible alarms from the [prior Pi review of 36 low-effort FreeHand repairs](harness-repair-boundary.md#minimal-pi-on-the-original-36-low-patches). Nine passed the held-out tests and four failed them. The 23 other cases retain their initial patches in every policy. A second review cannot find a missed defect outside those 13.

Each pair used two fresh minimal Pi sessions with Fireworks DeepSeek 1214 Standard at high effort, offline Bash, no memory and separate containers. The [runner](../benchmarks/harness/requirement_run.py) supplied the same issue, candidate, previous report and twice-failing script. It withheld the historical fix, later revisions and grades. A seeded shuffle alternated which prompt launched first. A second sweep reversed the prompt assignments. The native Pi system messages had different hashes across launches, as in the previous study. We can verify the route, task text and tool configuration. We cannot claim byte-identical system messages.

The extra instruction was the only change to the task text.

> Before authorizing a revision, cite the specific requirement in the issue, documentation or supported API contract that establishes the expected behavior. Check whether the repair is supposed to change the old behavior. An old test or the failing script alone cannot establish that requirement. If the requirement is ambiguous, choose UNKNOWN and explain the ambiguity.

Only an explicit FLAG with an explanation selects the previously saved high-effort targeted FreeHand revision. CLEAR rejects the finding. UNKNOWN or an unparseable response keeps the original patch and counts as an abstention. The decision uses the verdict, with no automated assessment of citation quality. The experiment measures whether an additional review would have selected better patches. It does not measure a fresh rewrite using the second reviewer’s reasoning or a change to the first review prompt.

The two earlier regressions suggested the wording. Only three of the 13 revisions could change the upstream score. This is an exploratory test on familiar cases. A hidden pass can coexist with a real defect outside the tests. The [repeat runner](../benchmarks/harness/requirement_repeat.py) reversed the order of the three decisive pairs for round two and restored it for round three. These selected repeats are excluded from the main estimates.

## Verification and limitations

The launcher checks the prior study, exact candidate patch, saved alarm, model route, prompt and unchanged tracked checkout. The report requires one metered review per scheduled task and arm, rejects duplicate launches and recomputes charges from cached input, uncached input and output tokens. Missing evidence stops scoring. An unknown verdict never authorizes a revision. More authorizations can increase or decrease verified repairs.

Collection stopped after seven reviews because Python normalized line endings while reading some saved prompts. I verified the original bytes and file hashes, then carried those seven records forward unchanged with a byte-level comparison. No review was selected by verdict. The initial runner hash was `8a30d8e8c8ae0a07f682d42ebd374505e12c830ad726e94efadc062f797e9995`. The current runner hash and input fingerprints are in the manifest.

The collector rejected altered prompts, worker usage and answers on a disposable copy. It also rejected normalized line endings even with a refreshed file digest. All 317 harness tests passed. A hundred collections averaged 0.40 ms each, excluding model calls. Synthetic tests cover missing pairs, reused launches, wrong charges, missing usage, invalid hashes, mismatched repeat prompts, and both extreme policies. The published data support recomputing the estimates. Independent inspection of full model responses requires the private run records.

## Reproduction

The [decisions and usage](harness-samples/repair-requirement.csv), [manifest](harness-samples/repair-requirement.json) and [repeat records](harness-samples/repair-requirement-repeat.json) support offline analysis with the Python standard library. Run from the repository root.

```bash
/bin/bash -e <<'BASH'
python3 -SB benchmarks/harness/requirement_report.py \
  --repeat docs/harness-samples/repair-requirement-repeat.json
python3 -B -m unittest discover -s benchmarks/harness -p 'test_requirement*.py'
BASH
```

A new live run incurs charges. It needs the [previous environment](harness-repair-boundary.md#reproduction), the original private repair directory in `REPAIRS`, and the saved Pi review directory containing the matching experiment, patches, witnesses and frozen records in `PRIOR_PI`. Fresh independent runs of the earlier study will have different hashes. Use Python 3.11 or newer.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
source_run=$(cd "${REPAIRS:?Set REPAIRS}" && pwd)
prior=$(cd "${PRIOR_PI:?Set PRIOR_PI}" && pwd)
run=$(mktemp -d)
echo "$run"
mkdir -p "$run/pin/benchmarks/harness"
git archive 208da386 skills/delegate | tar -xf - -C "$run/pin"
git show 208da386:benchmarks/harness/swebench_container_runtime.py \
  > "$run/pin/benchmarks/harness/swebench_container_runtime.py"
export PYTHONPATH="$run/pin/benchmarks/harness:$PWD/benchmarks/harness"
cd benchmarks/harness
python3 -B -P -m requirement_run "$source_run" "$prior" "$run/pairs" --jobs 4 --live
python3 -B -P -m requirement_repeat "$source_run" "$prior" "$run/repeats" \
  --jobs 2 --live --export "$run/repeat.json"
python3 -B -P -m requirement_report --export "$source_run" "$prior" "$run/pairs" \
  --csv "$run/study.csv" --repeat "$run/repeat.json"
BASH
```
