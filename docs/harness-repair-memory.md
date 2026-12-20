# Project memory on historical Python repairs

17 December 2026 · [Delegate settings](harness-delegation.md) · [Earlier selection experiment](harness-memory-selection.md)

## Worker results

**All three rounds are complete.** The [delegation default](harness-delegation.md#choosing-claude-project-memory) is local shortlist selection by the existing parent. It can pass zero to two relevant excerpts. The experiment used a separate Pi agent to measure selection costs. It found no clear cost or success advantage for any method.

![Verified fixes and estimated costs by memory strategy](harness-samples/repair-memory.png)

Across 216 drafts, no memory and full-index selection each passed 52/72 at $0.0529 and $0.0554 per verified fix respectively. Shortlist selection passed 50/72 at $0.0577. Relative to no memory, cost changed by +4.7% for the full index (95% interval −9.7% to +23.2%) and +9.0% for the shortlist (−4.0% to +25.0%). These intervals allow savings as well as added cost. There are 24 independent issue groups at most.

The [round tables and data](harness-samples/repair-memory-results.md) show how the price changes. Both memory arms used less total input than the no-memory worker but more **uncached** input. Excluding selection, shortlist workers cost $0.0558 per fix. At the observed pass counts, the full-index worker's small savings would cover $0.00017 of selection per assignment. The separate full-index Pi selector averaged $0.00198. The existing parent's actual marginal cost remains unknown.

### Where verification could help

Each method fixed the same 19 issues at least once. Twelve issues passed all nine drafts. On `gutter`, both selectors passed identical text and the full-index workers succeeded three times while the shortlist workers succeeded once. Outcomes can vary even when the worker sees the same text.

Five issues failed all nine drafts. Together they account for **45 of 62 failed attempts** and $2.22 of the modeled $8.52 total. Every draft on each of these issues missed at least one common regression. This exploratory breakdown suggests testing more specific feedback before spending additional tokens on general project history.

| Issue | Repeated failure to target |
|---|---|
| `charge-origin` | Resolve a pixel-quantized trace within tolerance or withhold the value |
| `fused-grid` | Recover a curve sliding onto a rule without serving incorrect points |
| `plateau` | Skip a speck inside a gap |
| `slope-noise` | Match the locally resolved curve at the returned knots |
| `spec-rows` | Keep placeholder dashes and value labels out of test conditions |

An independent Pi reviewer recalculated all 72 first-round charges, verified the pass counts and reproduced the reported intervals and adjusted p-values. Final grading reran all 144 earlier drafts with unchanged results. A separate calculation reproduced all 216 charges from token counts and selector fees. A clean checkout regenerated the analysis, tables and plot byte for byte.

## What the selectors did

A fresh minimal Pi reviewer on Fireworks DeepSeek 1214 Standard high acted as a parent for each decision. Both selectors received the same issue and could select zero, one or two reviewed excerpts. The full-index selector saw all 27 notes. The hybrid selector saw the five highest-ranked notes from the local search. Both could read the bodies. Neither saw the reference patch, the hidden tests, the worker draft or the other selector's answer.

| Across 24 issues | Full index | Shortlist |
|---|---:|---:|
| Notes selected | 36 | 29 |
| Empty decisions | 2 | 2 |
| Input tokens | 155,051 | 93,373 |
| Cached subset | 25,190 | 19,826 |
| Output tokens | 46,499 | 32,731 |
| Bash calls | 47 | 43 |
| Summed selector seconds | 350.7 | 268.1 |
| Estimated selector USD | 0.04745 | 0.03073 |

The shortlist used fewer input tokens on 20 of 24 issues and cost less on 19. Its total selection cost was 35.2% lower, saving about $0.00070 per assignment. Both selectors abstained on the OCR memo and slope-noise tasks. They supplied identical excerpts on 12 of 24 issues, including those two. Differences between worker results on those issues measure ordinary variation under the same text.

Both selectors chose 24 of the same issue–note pairs. Of the full-index parent's other 12 picks, seven fell outside the top five and the shortlist model saw and skipped five. It added five different picks of its own. For example, on `minor-grid` it kept advice on validating ticks but dropped a caution about extending a grid to the deepest endpoint. The full-index parent can also make mistakes. These counts measure agreement, and the repair tests measure whether the resulting patches worked.

## A separate retry check

One full-index draft on `paper-grid` dropped a valid grid rule. A fresh worker received the previous patch and learned that a hidden regression had failed. Its revision retained the same mistake. Both implementations required both endpoints to be inside the panel. That excluded a rule crossing the panel and extending beyond its edge.

For the next attempt the parent described this specific failure and asked the worker to check both orientations. The worker received no test source or expected values. Its revision passed the three public checks and the hidden regression. This was an accounting check on one failure, with no randomized comparison between feedback styles.

| Attempt | Verified | Worker seconds | Bash calls | Estimated worker USD |
|---|---|---:|---:|---:|
| Original | No | 74.9 | 15 | 0.01516 |
| Retry with failure notice | No | 377.6 | 24 | 0.03073 |
| Retry with diagnosis | Yes | 185.8 | 18 | 0.02008 |
| One linked task | Yes | 638.3 | 57 | 0.06597 |

The new task report correctly counted one verified task and two retries. It excluded parent effort and selector cost. Only the original failure belongs in the first-draft benchmark.

## Experimental design

- The workload comprises [20 historical issues](../benchmarks/harness/history_cases.py) and [four more](../benchmarks/harness/loop_cases.py) from the datasheet chart digitizer. All use real Python package snapshots. The benchmarks have used these problems before. Some briefs specify implementation details and evidence thresholds. This is a narrow workload.
- Each starter comes from the parent of the historical fix. Every one of the 24 unmodified starters failed at least one hidden regression. The original fixes passed all 101 selected hidden test cases. The three public axis smoke tests passed before and after each fix. Hidden tests are held out during generation and derived from the historical fixes. They cannot establish correctness outside their coverage.
- We found 63 note files with identical Git contents in every pre-fix snapshot. The [27 reviewed summaries](../benchmarks/harness/repair_memory_notes.json) cover technical guidance, constraints and common errors. A parent paraphrased the original notes for this experiment, with knowledge of the issue topics. We excluded private operational details. Full source object IDs establish that the source notes already existed. They cannot prove that a later paraphrase is unbiased. The selection task uses this fixed collection and the issue text without privileged file hints.
- One pair of independent selections was frozen per issue and reused across repetitions. The user-facing treatment varies only the reviewed excerpt. All drafts used compact FreeHand with both decision rules, Fireworks DeepSeek 1214 Standard high, offline Bash, the same source, a fresh Python dependency clone without the editable project import, an identical issue brief and public runner. The no-memory arm omitted the excerpt entirely. Each launch began with a fresh client. No total worker deadline was imposed.
- The [registered schedule](../benchmarks/harness/repair_memory_run.py) has three rounds, each containing all 24 issues and three arms. The order of issues is shuffled. Each arm rotates through all three positions for a given issue. The first three launches were a counted pilot, followed by up to 21 concurrent workers. Queue order cannot equalize provider load, prefix cache state or the time individual tasks spend waiting.
- The primary quantity is estimated USD per verified first repair. Divide the total worker and selector cost, including failed repairs, by verified repairs in that arm. Each draft is charged one full selector decision even if the decision was empty. This models a fresh handoff. The actual experiment paid each selector only once per issue. Reported seconds sum worker and selector times. They exclude fixture setup, local retrieval, grading and queue wait. The elapsed time for concurrent jobs is shorter than their summed seconds.
- Prices use the [historical Standard estimate](harness-costs.md) per million reported tokens, $0.15 uncached input, $0.003 cached input and $0.60 output including reasoning. These estimates are independent of provider invoices. Production telemetry sees launcher runs only. A parent doing the same selection in its existing session could incur a different cost.
- The [statistics](../benchmarks/harness/repair_memory_stats.py) use 10,000 paired whole-issue bootstrap draws for percentile intervals and 10,000 whole-issue label swaps for two-sided tests of equal cost per pass. The test statistic is the absolute difference in cross-products of cost and pass count. Holm adjustment covers the three planned comparisons. All repeats of an issue stay together. The intervals are unadjusted. Subgroups and interim checkpoints are descriptive. No early stopping rule depends on results.

## Verification and guard review

The benchmark uses a frozen launcher copy. A direct sandbox probe could read the starter and its check script, and could not read the original repository's public test file or memory index, either experiment manifest or a sibling trial's selected excerpt. The launcher passes the reviewed text to the worker. Hidden checks run outside its workspace.

1. Unreadable records, incomplete rounds, changed sources, unexpected selectors and broken price reconciliation stop export. Unknown costs stay null. When any price is missing the sensitivity table retains only whole issues with complete prices in every arm and repetition.
2. All costs remain in scope when a patch fails. A syntax error, invalid file or broken import cannot count as success. The grader retests the starter before trying a broken candidate a second time. Repeated candidate errors with a calibrated control count as invalid drafts. A broken control or intermittent evaluation stops grading.
3. Before launch, a live FreeHand smoke test checked all three public tests and confirmed the local package import. Before accepting a pass, the grader reconstructs the submitted Python changes in a fresh sandbox and requires the exact calibrated public and hidden test sets.
4. The launch manifest records source and test fingerprints, selectors, prompts, schedule, launcher hashes and benchmark code. The local export adds a CSV digest and the grading and analysis code hashes. Export-time hashes describe the code used for reporting. They were recorded later than the launch manifest.
5. The grader reruns each selected patch. It never credits a cached verdict. A partial checkpoint identifies how many complete rounds it covers. Each worker ID occurs once. The $0.00 cost of omitting selection never stands in for missing usage.
6. The grader can reconcile local event records with model, tool, pricing, timing, memory labels and exact labeled byte counts. The CSV counts excerpt bytes alone. Assessment events update only the verdict. The exported data omit worker answers, source trees, private note bodies and machine paths.
7. Negative controls rejected a missing round, repeated worker ID, changed memory, false pass, tampered patch and incorrect charge. With the starter already loaded, the grader rejected a one-byte discrepancy in the logged excerpt size in 78 ms. On the paper-grid fixture an unchanged starter failed, the reference passed and an injected syntax error was marked invalid.
8. The repair comparison retains failures and separates additional revisions. The three separate paper-grid control checks took 1.35, 1.26 and 1.62 seconds respectively on this Mac under load.

## Reproduction on this Mac

The [runner](../benchmarks/harness/repair_memory_run.py) uses the installed delegate clients, Bash, APFS clones, macOS sandboxing, the local dsdig Git history and its Python environment. Run from the vibe repository root. The following two commands are offline.

```bash
/bin/bash -c 'python3 -B benchmarks/harness/repair_memory_report.py'
/bin/bash -c 'cd benchmarks/harness && python3 -B -m unittest test_repair_memory test_repair_memory_stats'
```

A fresh live experiment makes 48 billable selector calls at the agent level and 216 billable worker launches. Each agent can make many provider requests. Run it from a Codex parent with the ordinary Standard route, using a fresh private directory. The script below writes the export into that directory. It leaves the repository's recorded results alone.

```bash
/bin/bash <<'BASH'
set -eu
d=$(mktemp -d /private/tmp/repair-memory.XXXXXXXX)
echo "$d"
cd benchmarks/harness
python3 -B repair_memory_select.py "$d/select" --live --jobs 8
python3 -B repair_memory_run.py "$d" --live --through 3
python3 -B repair_memory_run.py "$d" --live
python3 -B repair_memory_grade.py "$d" --telemetry --record
python3 -B repair_memory_report.py --export "$d" --data "$d/export"
python3 -B repair_memory_plot.py --data "$d/export"
python3 -B repair_memory_table.py --data "$d/export"
BASH
```

The runner skips already submitted trials on resume, rejects design drift and leaves incomplete directories for inspection. Use `--partial` on the grader and `--checkpoint-rounds 1` or `2` on export only for explicitly labeled checkpoints. A missing arm in a declared round blocks export.
