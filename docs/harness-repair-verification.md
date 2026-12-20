# Can an independent check catch a bad FreeHand repair?

18 December 2026 · [216 decisions](harness-samples/repair-verification.csv) · [Manifest](harness-samples/repair-verification.json) · [Reproduction](#reproduction)

**Keep cheap, targeted checks. Use minimal Pi selectively for a second opinion.** Running Pi after every passing public example would have caught five more failing patches at an estimated $1.34, while sending 20 more passing patches for investigation. The original 72 repairs together cost $1.16. One independently generated test per issue added just one detection beyond the public examples. I would keep the current defaults and avoid automatic escalation on either agent’s verdict.

| Check | Failures flagged | Passing patches flagged | Precision | Median added time | Mean cost for one new issue | Experiment spend |
|---|---:|---:|---:|---:|---:|---:|
| Existing public example | 3/15 (20%) | 2/57 (4%) | 60% | 5.9 s | $0 | $0 |
| FreeHand generated test | 2/15 (13%) | 2/57 (4%) | 50% | 80.2 s | $0.0139 | $0.5007 |
| Minimal Pi review | 7/15 (47%) | 22/57 (39%) | 24% | 89.1 s | $0.0201 | $1.4470 |

All three methods returned decisions on all 72 submissions. Costs are incremental model estimates. Public examples already existed, and one generated test was shared across both repairs for an issue. A passing patch here means it passed the held-out suite. It can still have a real defect.

![The checks align on the same 72 repairs. Pi catches seven failures, with many more alarms on passing patches.](harness-samples/repair-verification.png)

The [second-caller experiment](harness-repair-boundary.md) follows these alarms through targeted revisions, matched retries and independent grading on original and fresh issues.

## What would change in the worker workflow?

The public example cleared 67 patches, including 12 failures. Replaying a second check only on those 67 gives the following estimates.

| After the example passes | Additional failures caught | Additional passes flagged | Failures left among accepted patches | Extra model spend |
|---|---:|---:|---:|---:|
| Stop | 0 | 0 | 12/67 | $0 |
| Generate a test | 1 | 2 | 11/64 | $0.4408 |
| Ask Pi | 5 | 20 | 7/42 | $1.3401 |

Pi more than doubled the original repair budget while moving the observed failure rate among accepted patches from 17.9% to 16.7%. The extra review cost $0.268 per additional failed submission detected, before anyone investigated or repaired it. This is a retrospective routing calculation. The reviewers never saw public outcomes. No flagged patch received a revision here.

The result also holds for the **low-effort worker** considered in the earlier study. Pi on its 34 public passes would cost $0.660 and catch three of seven remaining failures while flagging 11 passing repairs. The 36 original low attempts cost $0.540. Use that extra effort where a missed edge case has consequences that warrant inspection.

| Check | Low failures caught | Low passes flagged | High failures caught | High passes flagged |
|---|---:|---:|---:|---:|
| Public | 1/8 | 1/28 | 2/7 | 1/29 |
| Generated | 1/8 | 1/28 | 1/7 | 1/29 |
| Pi | 4/8 | 12/28 | 3/7 | 10/29 |

**Even unanimous clearance left 7 failures among 40 patches.** Both repairs of Django 11400, pytest 5840 and Sphinx 7748 slipped through, along with low on SymPy 21930. For Django 11400 the public example, generated test and Pi all checked admin ordering. The held-out suite also checked field choices directly. The next experiment I would run asks for a check at a different caller or API boundary from the supplied example, then measures recovery on fresh issues.

## Which alarms deserve attention?

Every Pi alarm included a runnable script. Replaying each twice against both the submission and historical fix gave three outcomes.

| Pi example | Hidden failure | Hidden pass | Interpretation |
|---|---:|---:|---|
| Fails on submission, passes on reference | 4 | 10 | Reproducible difference worth inspecting |
| Fails on both | 3 | 11 | The example also rejects the historical fix |
| Passes on both | 0 | 1 | The script did not demonstrate failure by exit status |

The ten differences on passing patches matter. On Django 11999 both repairs preserved a model’s own display override but lost one inherited from an abstract parent. The historical fix preserved it. On Sphinx 8548 both repairs documented an attribute from an explicitly excluded base class. These are reasons to inspect an alarm even when the suite passes. A difference alone does not establish a requirement. The reference fix is also unavailable during real work.

Of 36 generated tests, 29 passed on the historical fix and seven failed. Both generated alarms on hidden failures distinguished the submission from the reference. Only pytest 10051 low added a detection beyond the public example, by checking log records across phases. Both alarms on passing patches came from SymPy 20590. The test extended a requirement about `Symbol` to `sin(x)`, which also failed on the historical fix. Another test imported a helper removed by the historical Django 12155 fix. The seven reference failures remain in the comparison.

### Uncertainty

| Difference in rates | Failure detection, 95% interval | Flagging passing patches, 95% interval |
|---|---:|---:|
| Generated minus public | −6.7 pp [−40.0, +22.2] | 0.0 pp [−10.2, +10.2] |
| Pi minus public | +26.7 pp [−6.7, +64.3] | +35.1 pp [+21.4, +49.2] |
| Pi minus generated | +33.3 pp [+7.7, +62.5] | +35.1 pp [+17.6, +51.8] |

The increase in Pi alarms on passing patches is clearer than its detection gain over the public check. Only nine issues contributed any hidden failures. Pi disagreed with itself on two of eight byte-identical pairs, pytest 7205 and SymPy 21930. The executable checks agreed on all eight pairs. Each pair reused one generated script, so this says nothing about variation between separate generations.

### Model usage

| Workflow | Launches | Requests | Tools | Uncached input | Cached input | Output | Reasoning within output |
|---|---:|---:|---:|---:|---:|---:|---:|
| Generate tests | 36 | 525 | 579 | 1,435,855 | 7,912,268 | 435,979 | 311,472 |
| Pi review | 72 | 1,317 | 1,784 | 4,588,363 | 31,228,444 | 1,108,394 | 851,914 |

Together the 108 launches cost an estimated $1.9477. All 1,842 requests were metered. The relay verified the model, effort and Bash-only tool set. FreeHand had one system prompt hash. Pi recorded 72 different hashes despite the common launch template, so the Pi runs cannot be described as having byte-identical system prompts.

## What each verifier knew

The [repair effort study](harness-repair-effort.md) supplied the 36 low and 36 high FreeHand patches. I excluded the two revisions because they had already received public check feedback. Eight low/high pairs were byte-identical. The 72 submissions therefore represent 64 distinct patches on 36 issues. They cover Django, pytest, Sphinx and SymPy.

- The **public example** reuses the [existing issue reproduction](../benchmarks/harness/repair_probes/) in a clean checkout. Those checks were previously calibrated to fail on the original code and pass with the upstream fix. Their creation and calibration were already paid for.
- **FreeHand** with `compact-both` at low effort got the original issue and unpatched checkout. It wrote one standalone Python regression test per issue, asked to include a nearby boundary or caller. I reused the identical test against both submissions. It saw neither repair.
- **Minimal Pi** at high effort got the original issue and one proposed repair via `git diff HEAD`. A separate reviewer for each submission looked for a concrete counterexample, ignoring style and missing tests. It returned an explicit decision and could leave a runnable example.

Both agent workflows used Fireworks DeepSeek 1214 Standard with Bash, no memory excerpts, no web, a 900-second limit per launch and four concurrent slots in a seeded shuffle. Each agent had a separate offline checkout. The model was the same one that produced the repairs. Neither workflow saw the previous example, grades, reference fix, sibling submission or other agent's work. The benchmark host already had grades and used the old CSV to authenticate patch hashes. The agents were blind to those grades. The comparison varies both the task and the effort, so it cannot isolate harness speed or model quality.

### Scoring

The public and generated examples ran on the original source and each submission. Each executable result had to repeat in a fresh container. Red on the original plus red on the submission is an alarm. Red then green is clear. Missing, syntactically invalid, unstable or timed-out checks and checks that passed the original are inconclusive. An ordinary Python error also returns status 1, so a reproducible alarm can reflect a setup error or an overstrict test. Pi needed a first-line FLAG plus an explanation to raise an alarm. A first-line CLEAR gave a negative decision. All other responses and edits to tracked files count as inconclusive.

I froze these decisions before running any reference diagnostics. I then ran generated tests on the historical fix and any available Pi examples on the flagged patch and the fix. These diagnostics help interpret disagreements. They never change the primary figures. A historical fix need not address every reasonable expectation.

The target is the saved held-out [acceptance suite](harness-historical-repairs.md#scoring-and-safeguards). Detection divides flagged failures by all 15 failures. The apparent false alarm rate divides flagged passes by all 57 passes. Inconclusive cases remain in both denominators as appropriate and are never treated as accepted patches. Precision measures the share of alarms associated with a failed suite. Intervals use 10,000 paired bootstrap draws of whole issues, keeping low and high together. They describe sensitivity to this selected sample, with one run per assignment and related issues within projects.

### Accounting

The CSV reports full standalone time and cost per candidate. Deduplicate model usage and USD by nonempty `run_id` before summing across submissions. This counts a shared generator once for the pair and charges full cost for a single submission. Costs use the [same estimator](../skills/delegate/scripts/telemetry.py) as the repair study at $0.15 per million uncached input tokens, $0.003 cached and $0.60 output. Reasoning is included in output. The estimates exclude container compute, human effort and any further repairs.

Elapsed time includes agent client time with tools and the first necessary replay of a check. A public example only needs the candidate run. A new generated test needs the original and the candidate. Audit repeats, reference diagnostics and hidden grading are excluded, as is worker container setup outside the agent client. Replay times include their own fresh container. Timings reflect shared provider and machine load.

## Reproduction

From the repository root, recompute the comparison without model calls. The optional plot requires Matplotlib.

```bash
/bin/bash -e <<'BASH'
python3 -B benchmarks/harness/verification_report.py
python3 -B benchmarks/harness/verification_plot.py
BASH
```

A fresh model run incurs charges. It requires the [historical environment](harness-historical-repairs.md#reproduce-the-controls), configured Fireworks access and the exact private repair directory from the original study. Set `REPAIRS` to that directory. The CSV alone supports the analysis, without containing the patches or private transcripts. A new set of repairs would need its own matching baseline table.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
source_run=$(cd "${REPAIRS:?Set REPAIRS to the original repair directory}" && pwd)
run=$(mktemp -d)
echo "$run"
cd benchmarks/harness
python3 -B verification_run.py "$source_run" "$run" --live --jobs 4
for phase in public generated freeze diagnostics; do
  python3 -B verification_replay.py "$source_run" "$run" "$phase" --jobs 2
done
python3 -B verification_report.py --export "$source_run" "$run" --csv "$run/results.csv"
BASH
```

## Verification safeguards

1. **Missing evidence.** An incomplete launch, missing metering or a failed checkout stops scoring. An unevaluable test or review is recorded as unknown.
2. **Decision rules.** Only a stable, originally failing test can clear a submission. Tests cover a changed second outcome, malformed Python, unsupported exits, timeouts, missing text and oversized inputs.
3. **Preconditions.** The offline runner checks that assertions are enabled. All 36 public probes and all 36 generated checks failed on the original code. Public decisions matched all 72 earlier records.
4. **Source of truth.** The manifest links the old CSV, model routes, schedule, runner sources, replay code, decisions, diagnostics and exported table by hash. Each original patch was matched to its saved SHA-256 digest.
5. **Persistence.** A replay is reused only with matching input and runner fingerprints. A frozen run is rechecked before diagnostics and export.
6. **Provenance.** The first partial public replay was set aside after a directory creation race. I reran the entire public set after fixing that race and preserving the script’s Python main namespace. No paid launch needed a restart. Separate fields record the original verdict and later reference outcomes.
7. **Calibration and cost.** On a disposable copy I changed an answer, generated script, prompt, public decision, generated timing and patch fingerprint one at a time. All six changes were rejected. Ten audits of the frozen records took a median 51 ms each, excluding loading the source patches and launching containers.
8. **Fix validation.** Regression tests exercise replay before a worker directory exists, Python main-module lookup and stale patch rejection. The replays completed on all 36 issues. No reference failure was used to suppress an alarm.
