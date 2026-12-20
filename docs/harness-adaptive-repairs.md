# When does a failed check justify a high-effort revision?

19 December 2026 · [100 fresh repairs](harness-samples/adaptive-repairs.csv) · [Six feature tasks](#feature-results) · [Controls](harness-samples/adaptive-screen.csv) · [Reproduction](#replay-the-published-results)

**Follow-up on 100 additional repairs.** The [frozen routing rule](harness-verification-depth.md) cost 39.7% more per verified repair than high alone. Only four of 34 revisions recovered a repair. Keep automatic revision opt-in. The recommendation below describes the original Django sample.

**Keep high effort as the general FreeHand default. Use low with one targeted high revision when an independent test reproduces the defect and the parent can check the remaining requirements.** All three revisions recovered a repair. The public checks missed 14 other low-effort failures. Every final patch from the adaptive workflow passed its public check, but only 86 passed the complete suite.

| Policy | Verified | Missed by a passing public check | Model spend | Cost per verified | Seconds per verified | Bash calls |
|---|---:|---:|---:|---:|---:|---:|
| High | 90/100 | 7 | $0.9772 | 1.086¢ | 139.4 | 1,629 |
| Low | 83/100 | 14 | $0.6314 | 0.761¢ | 130.4 | 1,187 |
| Low with one high revision on failure | 86/100 | 14 | $0.6842 | 0.796¢ | 131.4 | 1,268 |

The adaptive workflow cost **26.7% less per verified repair** than high (paired 95% bootstrap interval 12.8% to 37.9% cheaper). Time per verified repair fell 5.7%, with an interval spanning 15.5% faster to 5.6% slower. The verified rate changed by −4 percentage points (−11 to +3). High alone passed eight issues and adaptive alone passed four. The two-sided exact paired p-value was 0.388. The sample supports a cost saving. It leaves meaningful uncertainty about quality and speed.

![Initial spend for each Django issue and total cost, time and verified counts by policy](harness-samples/adaptive-repairs.png)

### What the checks caught

| Public evidence | Issues | Verified high | Verified low | Verified adaptive | Low failures detected |
|---|---:|---:|---:|---:|---:|
| One independently failing method | 31 | 24 | 23 | 26 | 3 of 8 |
| Existing tests only | 69 | 66 | 60 | 60 | 0 of 9 |

The public checker ran the targeted test only after submission. When it failed, the reviser received the initial patch, the method name and the failure status. Each revision extended a one-file fix to a second file.

| Django issue | Initial change | Additional change in the revision |
|---|---|---|
| 13512 | Form JSON serialization | Admin JSON display |
| 12406 | Form choice handling | Related model field configuration |
| 15252 | Migration recorder | Migration executor |

An independent invocation of Django's ordinary test runner agreed with all nine recorded verdicts on these three issues. The initial high worker also failed on 13512 and 15252. The extra three launches cost $0.0529 and added 474 seconds including checks, about 1.76¢ and 158 seconds per recovery. Three recoveries are too few to predict a reliable future recovery rate.

Existing tests passed for every initial submission in their group, even though nine low patches and three high patches missed the held-out behavior. The type of check was determined by available tests. Issues with different checks can differ in difficulty. This comparison cannot isolate the effect of adding a regression test to an arbitrary issue.

**Exploratory routing rule.** Combining high on the 69 existing-test issues with adaptive on the other 31 would have verified 92/100 for $0.9151 and 135.2 seconds per verified repair. That is 8.4% less model spend per verified repair than always high. We selected this combination after grading, so it needs an independent sample. The [existing pytest revision option](harness-delegation.md#one-automatic-pytest-revision) supports a similar opt-in workflow. The benchmark used isolated Django guests and a method name for feedback. The launcher runs a project pytest file and has its own check and feedback costs. No launcher, repository or review default changed.

### What drove the cost and time

| Total across 100 issues | High | Low | Low with revisions |
|---|---:|---:|---:|
| Model requests | 1,413 | 1,081 | 1,146 |
| Uncached input tokens | 2,407,932 | 1,713,318 | 1,832,828 |
| Cached input tokens | 28,726,936 | 14,697,844 | 16,214,808 |
| Output tokens | 882,997 | 550,447 | 601,110 |
| Of which reasoning tokens | 618,136 | 354,088 | 392,064 |
| Worker seconds | 7,366 | 5,594 | 5,968 |
| Setup and cleanup seconds | 1,816 | 1,903 | 1,943 |
| Shortlist seconds | 34 | 34 | 34 |
| Public check seconds | 3,331 | 3,296 | 3,356 |

Model spend uses the [study rates](harness-repair-focus.md#what-the-measurements-include). The adaptive workflow used 15.2% less worker time per verified repair than high. Setup, cleanup, shortlist lookup and public checks reduced that advantage. Durations exclude hidden grading and calibration. All 2,559 requests on 203 Django submissions had complete usage. The low and adaptive policies share initial trials, so actual measured Django spend was $1.6614. The 12 feature submissions added $0.0849. These figures exclude fixture authoring.

The quality difference for low alone was −7 points, with nine high-only and two low-only passes. The percentile bootstrap interval was −14 to −1, while the two-sided exact paired p-value was 0.065. With only 11 discordant pairs the methods differ near a conventional threshold. The practical risk matters when a failed patch would be hard to catch. Comparisons use 10,000 paired resamples of the 100 issues. Each keeps the complete worker and check history together. All 100 pairs had different run IDs and low started first on 50.

## Replay the published results

Run from the repository root. The JSON report uses Python's standard library. The chart uses Matplotlib.

```bash
/bin/bash -e -o pipefail <<'BASH'
python3 -SB benchmarks/harness/adaptive_report.py repairs
python3 -B benchmarks/harness/adaptive_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_adaptive.py'
BASH
```

## Plan before model trials

Use the first 100 qualifying fresh Django issues in seed 191226 order. Exclude prior model trials from the 52-case location panel, 102-case effort comparison and nine earlier SWE-bench issues. An earlier calibration without model submissions is eligible. Screen all available candidates if needed and publish any shortfall. No worker outcomes enter task selection.

Run two independent initial FreeHand compact-both workers with Fireworks DeepSeek 1214 Standard per task. Randomize order in balanced blocks, with fixed project memory per issue. Compare high alone, low alone and the **same low** followed by at most one fresh high revision on public failure. Share the low observation so both policies start with exactly the same patch. Use a fresh checkout for each submission. Give the reviser the initial patch and the public evidence only. Never retry because of a hidden result. A revision replaces the initial submission even when it makes things worse.

Measure cost per verified repair including failed attempts. Compare the adaptive policy with high as the primary contrast, paired by issue. Include model requests, tokens, Bash calls, worker time and checks. Count one public check per initial submission and another on each revision. Report checks separately from hidden evaluation. Count a public pass followed by a hidden failure as an undetected miss. Show recoveries and harms, public failures and cases with no usable public result. Report paired 95% resampling intervals over tasks, keeping initial and revision work together. Use the same price assumptions as the [earlier study](harness-repair-effort-transfer.md).

### Controls and feedback

Use a pinned offline Django image and original base commit. Record actual unittest identities, which differ from some docstring labels in the dataset. On the untouched code require at least one failing and one passing test with the upstream test patch. Require all of those tests to pass on the upstream fix. Group subtests under their parent method.

- When multiple methods fail, make the first failing method in execution order available to the public checker. Validate it in isolation on the original code and the upstream fix. Retain at least one other failing method for hidden evaluation. Feedback can name the single failing method, with its expected and observed status. No raw guest logs or test source are sent.
- For a single failing method, use the original test modules without the upstream test patch. Require the same passing tests on both controls and no overlap with the failing method. This gate can detect regressions in existing behavior and can miss the reported defect. Analyze the two groups separately.
- Require the final source patch to apply, leave tests untouched and pass all calibrated regression and preservation checks. Grade in new guests after freezing submissions. Keep interruptions visible and distinguish incomplete metering from zero spend.

### Extension panel

Use three new feature requests in Go's CSV library and three in Paseo's TypeScript explorer utilities. Each starts from its original source. Calibrate a small smoke check and independent edge cases on the original source and a reference implementation. Run the same policies, restricting edits to the named source files. Keep these six tasks descriptive and separate from the repair estimates. The tasks are newly authored against real code. The utility modules are smaller than a full application.

### Memory and deployment

The historical projects have no contemporaneous Claude memory archive here. Use the delegate shortlist on frozen, project-specific notes about the test environment and source conventions. Review the notes before selection. Select zero to two relevant notes, pass the same selection to both initial efforts and reuse it for revisions. Report this as a simulation of shortlist use. No measurements from unrelated live sessions enter the comparison.

Only consider changing delegation defaults when the quality risk is small enough for routine work and the savings survive the cost of checking and revising. Respect explicit pins and repository rules. Retain high for complex work and sole or final reviews.

### Checks before accepting results

Reject missing, incomplete and inconsistent control records. Require real execution in the specified environment, unique test identities and a nonempty scored set. Reject unexpected status, missing results, timeouts and changed measurements. Check near misses and large discrepancies. Fingerprint inputs and implementing code. A failed calibration stays in the screening record and cannot become a verified repair. Keep raw receipts separate from public summaries. Calibrate with known failing original code and a working reference. Measure the cost of the checks and test the actual quantity that matters, including hidden verdicts after public passes.

## Feature results

All 12 workers passed their public check and independent feature tests. None needed a revision. The adaptive policy therefore has exactly the same results as starting and stopping at low effort. [Attempt table](harness-samples/adaptive-features.csv) · [Manifest](harness-samples/adaptive-features.json) · [Requests, tests and reference patches](../benchmarks/harness/adaptive_features)

| Feature group | Verified high / low | Spend high / low | Total seconds high / low | Bash calls high / low |
|---|---:|---:|---:|---:|
| Go CSV | 3 / 3 | $0.0206 / $0.0193 | 147.4 / 151.0 | 16 / 22 |
| TypeScript explorer | 3 / 3 | $0.0261 / $0.0189 | 141.6 / 110.8 | 15 / 19 |
| Combined | 6 / 6 | $0.0467 / $0.0382 | 289.1 / 261.8 | 31 / 41 |

Low spent 18.1% less and took 9.4% less summed time. All of the time saving came from the TypeScript tasks. Low made ten more Bash calls overall, yet emitted fewer reasoning tokens (21,053 versus 37,236). The extra calls increased total input by 45%, mostly cached. The six cases share two codebases. They provide no estimate of revision effectiveness.

Summed time includes measured shortlist lookup, fresh checkout, worker launch and cleanup, and a public check in another checkout. The Go checks each compiled against a fresh cache. Parent reading time, fixture preparation, hidden evaluation and queueing are excluded. Time is summed over attempts even when several ran concurrently. One shortlist selection is charged per policy per task. The notes were authored for these fixtures. Every shortlist yielded two eligible notes.

The Go tasks added header-based map reads, optional escaping and forced quoting. They used Go 1.23.1's CSV package, including its original reader and writer tests. The TypeScript tasks added platform-aware parent traversal, entry path resolution and workspace-relative paths to two Paseo utilities at revision `c6a012015df2b5034d729c963e9cdb2628fb66d9`. The extracted import received an explicit `.ts` extension for Node 26. The hidden check also ran TypeScript in strict mode. All six original implementations failed both checks, and all six reference implementations passed both. Five of the six baselines lacked a required symbol or field. A compile or import error on the baseline is expected where the feature adds an API.

## Reproducing the feature results

From the repository root, replay the published data without launching workers.

```bash
/bin/bash -e -o pipefail <<'BASH'
python3 -SB benchmarks/harness/adaptive_report.py features
python3 -B -m unittest discover -s benchmarks/harness -p 'test_adaptive.py'
BASH
```

The live scripts use Python 3.14 on macOS, the installed delegate launcher, the pinned benchmark dataset and offline runtimes described in the [historical environment](harness-repair-effort.md#reproduction). Both panels use the same selection directory. The feature replay also needs the local Go tree, Node, TypeScript, and the Paseo revision at `~/dev/paseo`. Use a fresh private root. The live feature commands launch 12 paid workers and at most six revisions. The smoke submission counts once. For the original input fingerprints, use the archived directory from the Django replay below and the matching installed delegate version.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
root="${ADAPTIVE_ROOT:?}"
python3 -B benchmarks/harness/adaptive_memory.py "$root/selection"
python3 -B benchmarks/harness/adaptive_features.py "$root/feature-cal-final"
python3 -B benchmarks/harness/adaptive_run.py "$root" features --smoke --live --jobs 1
python3 -B benchmarks/harness/adaptive_run.py "$root" features --live --jobs 2
python3 -B benchmarks/harness/adaptive_run.py "$root" features --grade --jobs 2
python3 -B benchmarks/harness/adaptive_export.py "$root" features "$root/public/adaptive-features.csv"
python3 -SB benchmarks/harness/adaptive_report.py features --data "$root/public"
BASH
```

## Django screening and reproduction

[Candidate controls](harness-samples/adaptive-screen.csv) · [Paired submissions and revisions](harness-samples/adaptive-repairs.csv) · [Run manifest](harness-samples/adaptive-repairs.json)

Of the 183 candidates with runnable test selections and nonempty dataset groups, 143 were needed to find 100 eligible issues. Screening stopped in seeded order. Three additional controls already in flight finished outside that prefix. No workers ran on them. Of the 43 ineligible issues within the prefix, 24 failed the original-code control, five failed the upstream-fix control and 14 failed the public-check comparison. Some Django 5 revisions required Python features missing from the pinned guest.

The 31 targeted checks use the first failing method in execution order from a separate guest with the upstream test patch installed. The probe runs just that method by name. Both workers see a checkout without the upstream tests. The reviser starts with the low patch applied. The revision feedback identifies the method, says it failed and requests a passing result. There is no traceback, input example or expected value beyond that status. This simulates a narrow failure report. It also assumes a pre-existing, validated regression test. The cost of authoring such a test is outside this calculation.

The other 69 public checks run original tests from the relevant modules with no upstream test patch. The full evaluation installs the upstream tests in a fresh guest and requires all passing identities observed on the upstream fix. This includes the public regression method when applicable and 122 additional failing methods held back across the panel. The suite also has checks for behavior that already worked. This scoring uses actual test identities from the paired controls. It differs from scoring by the dataset's sometimes abbreviated test labels.

The client used offline Bash, no documentation tools, standard DeepSeek 1214 pricing and the usual compact-both prompt. The Django runner follows the historical container setup with compaction off. The Go and TypeScript workers used the installed native launcher. No completed run compacted. A run with incomplete usage is ineligible for a complete cost comparison. During export, the audit checked each model, effort, prompt, memory selection, token total and Bash count against the private transcript. The public replay verifies the exported table and manifest.

We used one smoke submission per panel. The first 16 Django submissions ran with up to two workers, then up to four. After the first 24, each freed slot could take the next scheduled job without waiting for earlier jobs to finish. The comparisons use summed measured durations. Other agents also used the shared VM, so wall time can vary substantially. After 189 submissions a change to the shared launcher stopped dispatch. An isolated archive with the original fingerprints reproduced all 189 receipts and completed the run.

For a replay of the archived experiment, use the code snapshot below. The private root must contain the selected notes, control receipts, submitted patches and grades. The request transcripts must also be present. The commands verify the existing frozen panel and export the original grades without launching a model. Run this block from the current repository root.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
root="${ADAPTIVE_ROOT:?}"
work=$(mktemp -d)
git archive 70798074 benchmarks/harness skills/delegate docs/harness-samples | tar -xf - -C "$work"
exporter="$PWD/benchmarks/harness/adaptive_screen.py"
(
  cd "$work"
  python3 -B benchmarks/harness/adaptive_run.py "$root" repairs
  python3 -B benchmarks/harness/adaptive_export.py "$root" repairs "$root/public/adaptive-repairs.csv"
  PYTHONPATH=benchmarks/harness python3 -BP "$exporter" "$root" "$root/public/adaptive-screen.csv"
)
python3 -SB benchmarks/harness/adaptive_report.py repairs --data "$root/public"
BASH
```

For a new experiment use an empty private root and the same archived working directory. Prepare the shortlist directory once. Do not rerun selection into a previously used root because the selection timings are part of the inputs. The following commands launch up to **200 paid initial workers and 100 paid revisions**. The first smoke worker is reused. To overlap screening and worker launches, start the stream after the first complete block qualifies and monitor both processes. For the sequential version below, wait for calibration to finish first.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
root="${ADAPTIVE_ROOT:?}"
python3 -B benchmarks/harness/adaptive_memory.py "$root/selection"
python3 -B benchmarks/harness/adaptive_controls.py "$root/control" --jobs 3
python3 -B benchmarks/harness/adaptive_stream.py "$root" --live --jobs 1 --smoke
python3 -B benchmarks/harness/adaptive_stream.py "$root" --live --jobs 4
python3 -B benchmarks/harness/adaptive_run.py "$root" repairs --grade --jobs 4
python3 -B benchmarks/harness/adaptive_export.py "$root" repairs "$root/public/adaptive-repairs.csv"
BASH
```

### Audit results

All 203 Django submissions had evaluable grades and complete metering. The nine submissions on the three revision issues also ran against the original Django command without the test-ID recorder. The exit codes agreed in all nine cases. No implementation was repeated because of a grade. The controller drained after 16 and 24 completed submissions to change scheduling, and restarted from the pinned snapshot after 189. These stops preserved all completed submissions.

A clean checkout passed all 367 harness tests, including 15 focused tests. The focused tests took 0.091 seconds in the suite runner. They reject missing or duplicated identities, incorrect status codes, overlapping public and held-out regressions, implausible counts, incomplete billing and stale controls. The original implementation of the report crashed on the feature panel when bootstrapping was disabled. The published replay now exercises that path. Reconstructing the screening table took 0.85 seconds. Re-exporting the Django panel from private records took 5.7 seconds, and recomputing the public estimates took 0.85 seconds. Both exported panels and the chart reproduced byte for byte.
