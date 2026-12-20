# Does an initial source search help FreeHand workers?

19 December 2026 · [Attempts](harness-samples/location.csv) · [Manifest and file matches](harness-samples/location.json) · [Prior tool-output study](harness-repair-output.md) · [Reproduction](#reproduction)

**Keep the stock handoff.** The top three lexical matches included a file from the upstream fix on 35 of 52 issues. Even without those hints, high-effort workers already named such a file in their first three Bash calls on 44 issues. Supplying paths raised estimated cost per verified repair by 17.1% at high effort, with a paired 95% interval from 4.8% cheaper to 45.9% more expensive. Adding source excerpts produced no clear saving either. This tests automated guesses. A parent who knows the exact location can still give it to the worker.

![Paired changes in estimated spend and search-inclusive seconds per verified repair across 52 issues](harness-samples/location.png)

## What workers achieved

| Effort | Handoff | Verified | Recovered / lost vs stock | Est. spend | Cost per verified | Client seconds per verified | With search | With separate guest |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| High | Stock | 44/52 | — | $0.9232 | 2.098¢ | 131.2 | 131.2 | 131.2 |
| High | Paths | 41/52 | 0 / 3 | $1.0072 | 2.457¢ | 138.8 | 139.7 | 156.5 |
| High | Lines | 42/52 | 1 / 3 | $0.9059 | 2.157¢ | 125.6 | 126.5 | 142.9 |
| Low | Stock | 44/52 | — | $0.5930 | 1.348¢ | 76.8 | 76.8 | 76.8 |
| Low | Paths | 42/52 | 1 / 3 | $0.6698 | 1.595¢ | 95.5 | 96.3 | 112.7 |
| Low | Lines | 40/52 | 1 / 5 | $0.6419 | 1.605¢ | 97.3 | 98.2 | 115.4 |

Spend and time include failed repairs. Each of the last two columns adds one measured search per treated attempt. Across the 52 issues the searches took 35.25 seconds in existing checkouts (median 0.65 s) or 723.74 seconds including setup and teardown in dedicated guests (median 12.66 s). These are alternative deployment costs. The dedicated guest already includes search time.

High-effort Paths was cheaper on 24 issues, faster with search on 29, and both on 22. High-effort Lines was cheaper and faster on 26, with two fewer verified repairs overall. At low effort those joint counts fell to 16 for Paths and 14 for Lines. The low-effort cost increases were 18.3% for Paths and 19.1% for Lines. Both low comparisons were exploratory.

Removing any single issue left a high-effort Paths cost increase of 8.9% to 20.8%. Removing Sphinx changed the estimate to a 4.9% saving. Removing each of the other three repositories yielded increases of 17.4% to 30.4%. Stock alone verified Django 11400, Django 15957 and Sphinx 8638 in the primary comparison. The exact paired test for that difference gives p = 0.25. We cannot infer a general quality penalty.

## Did hints save the first few reads?

The first suggestion hit an upstream file on 25 issues. Across all three positions the search recovered 38 of the 71 upstream paths and covered every changed file on 25 issues. The 35 issues with at least one match included 13/16 Django, 4/4 pytest, 8/15 Sphinx and 10/17 SymPy. On these 35 issues high-effort Paths still cost 17.4% more per verified repair. On the other 17 the increase was 19.8%.

| Effort / handoff | Target named early | Target edited | Bash calls | Requests | Tool bytes | Uncached input | Cached input | Output | Reasoning¹ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| High / Stock | 44 | 51 | 1,359 | 1,113 | 3,892,719 | 2,561,953 | 29,189,118 | 752,205 | 527,468 |
| High / Paths | 45 | 51 | 1,432 | 1,114 | 4,758,210 | 2,902,138 | 35,510,272 | 775,620 | 550,266 |
| High / Lines | 42 | 52 | 1,356 | 1,087 | 3,946,018 | 2,489,748 | 31,188,868 | 731,524 | 516,982 |
| Low / Stock | 45 | 50 | 957 | 853 | 2,832,319 | 1,791,872 | 15,796,804 | 461,408 | 303,529 |
| Low / Paths | 45 | 49 | 1,024 | 932 | 3,094,815 | 1,943,995 | 18,974,228 | 535,487 | 367,971 |
| Low / Lines | 46 | 51 | 1,022 | 889 | 2,837,084 | 1,818,977 | 16,593,058 | 532,158 | 358,686 |

¹ Reasoning tokens are part of output. The first two columns count issues. A target is a path modified by the upstream patch. An early mention requires a literal path substring anywhere in the first three Bash commands. This can miss a relative path after changing directories and can count a path in a comment. A correct alternative repair may touch different files. The strongest evidence against making suggestions automatic is the lack of verified savings.

## Interruptions and replay

Two Paths clients recovered after a 300-second timeout, produced patches and finished with incomplete metering. The launcher reported a provider 504 on SymPy 21379 high and a connection reset on SymPy 21930 low. We kept both [partial receipts](harness-samples/location-interruptions.json) and replaced just those attempts. Independent grading of the original patches reproduced both replacement verdicts, a pass on 21379 and a failure on 21930. The treatment order relative to stock remained balanced 26/26 for Paths and Lines at both efforts.

The 312 complete submissions cost an estimated $4.7411. Including the 39 metered responses from the excluded runs brings recorded usage to $4.7633. Two requests have unknown costs. Charging those known retry costs and the original client time to Paths raises its cost difference versus stock to +17.7% at high and +21.4% at low. With search the corresponding time differences become +18.1% and +39.7%. The host and provider were shared.

Stock verified 44 repairs at both efforts. Low cost 35.8% less per verified repair in this panel. The [additional effort comparison](harness-repair-effort-transfer.md) tests whether that observation carries over to other issues.

## Protocol fixed before the first launch

The [selective replay](harness-repair-output.md#can-we-trim-just-test-progress-and-repeated-warnings) found very little repetitive test output. This experiment moves the intervention earlier. Can a cheap search during handoff save the worker a few rounds of finding the implementation?

**Primary comparison** — Paths versus stock at high effort, measured by estimated model dollars per verified repair. Include spend from unsuccessful attempts. Look for savings without a drop in verified repairs or a rise in time per verified repair. Treat other comparisons and subgroups as exploratory. A single attempt per issue and condition cannot demonstrate equivalent quality.

All six conditions use the same 52 calibrated historical issues, FreeHand compact-both, Fireworks DeepSeek 1214 Standard, offline Bash and no memory. Each issue gets three fresh attempts at high effort and three at low.

- **Stock** gets the standard [issue brief](../benchmarks/harness/boundary_route.py).
- **Paths** appends up to three `path:line` suggestions with a note that lexical matches can be wrong.
- **Lines** appends the same suggestions, each with up to four lines on either side of the match. Each displayed source line is limited to 180 characters.

The [search](../benchmarks/harness/location_search.py) reads the issue description from standard input. It runs in a separate offline checkout of the exact pre-fix tree with the donor history removed. It reads tracked Python source, skipping test, documentation, example and migration directories, symlinks, unusual paths and files over 1 MiB. It uses term frequency and rarity, with bonuses for symbol names and declarations. It ranks up to three files and selects the strongest matching line per file. It can miss relevant files. Search results are frozen across both efforts and both treatments before any worker runs. An empty search keeps the stock prompt and still counts against retrieval time. The evaluator alone uses upstream patch paths to score whether any suggested file matched.

### Pairing and measurement

The [schedule](../benchmarks/harness/location_design.py) uses six sweeps. Each issue appears once per sweep and once with each condition. Within blocks of six, randomized assignments include reversed pairs. The last four issues use two reversed pairs. Each condition appears eight or nine times per sweep. Each condition precedes each other condition on 26 of 52 issues. There are at least eight intervening scheduled launches before repeating an issue. Record actual client start times because containers start concurrently and other users share the provider.

Freeze all 312 worker submissions before executing held-out checks. A verified repair applies, leaves tests unchanged, fixes all previously failing checks and preserves all required passing checks. Keep timeouts or invalid runs visible. For a confirmed infrastructure interruption preserve the partial receipts, replace only the interrupted launch, report metered spend separately and disclose missing usage. Never replace a completed repair based on its verdict.

Estimate model cost from provider token counters at the [same rates](harness-repair-focus.md#what-the-measurements-include). Use summed client time, then add the full measured one-off search for every treated worker even though the experiment reuses it. Report both a search in an available checkout and the cost in seconds of preparing and tearing down a dedicated guest as well. These timings exclude the normal worker checkout and grading. Compare requests, calls, tool bytes, cached and uncached input, output and reasoning. Resample whole issues 5,000 times for paired 95% intervals. Check discordant grades, faster and cheaper counts, and the range from leaving out each repository.

### Audit requirements

1. A failed checkout, missing query, changed receipt, incomplete pairing or inconsistent grade stops the analysis. Keep a valid search with zero hits.
2. Reject a duplicated issue and larger repetitions. Cover empty queries, top-three limits, symlink files and directories, oversized files and files outside the search scope.
3. Exercise search in a real historical guest. Check the first live request and actual tool definitions against the archived prompt and route before launching the rest.
4. Bind the pre-fix revision, query, search code, ordered receipt and rendered prompt to each schedule. Freeze the worker, patch, event and request evidence before grading.
5. Existing grade files must match the frozen submissions and grader. Never treat a failed or missing check as a successful repair.
6. Keep the public counts separate from private transcript and checkout authentication. Estimates use the provider's recorded usage. A zero-pass denominator leaves cost per verified repair undefined.
7. Test a known alteration and measure runtime before accepting the export.
8. Check the actual messages reaching workers and charge the extra input. Search quality is only a diagnostic. The hidden tests decide verification.

## Reproduction

The first block uses the public exports and Python. Matplotlib is required for the figure. The default analysis includes the separate retry receipts.

```bash
/bin/bash -e -o pipefail <<'BASH'
python3 -SB benchmarks/harness/location_report.py
python3 -B benchmarks/harness/location_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_location*.py'
BASH
```

The next block uses the [same two private calibration directories and local Podman images](harness-repair-output.md#reproduction). Set `PREVIOUS` and `REPAIRS` accordingly. Set `LOCATION_ROOT` to a directory containing `search` and `paid`. Replaying an existing panel also needs its private transcript archive. Only set `NEW_LOCATION_RUN=yes` with a fresh directory to launch **312 paid workers**. The first client check is retained. The receipt and replay code use the pinned project snapshots.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
work=$(mktemp -d)
echo "$work"
mkdir "$work/pin"
git archive a6d2e3c7 benchmarks/harness docs/harness-samples | tar -xf - -C "$work"
git archive 5eb3f7cf benchmarks/harness/{historical_suite.py,historical_repairs.json,swebench_bench.py} | tar -xf - -C "$work/pin"
git archive 208da386 skills/delegate benchmarks/harness/swebench_container_runtime.py | tar -xf - -C "$work/pin"
export PYTHONPATH="$work/pin/benchmarks/harness:$work/benchmarks/harness"
args=("${PREVIOUS:?}" "${REPAIRS:?}" "${LOCATION_ROOT:?}/search" "$LOCATION_ROOT/paid")
grade=()
if [[ "${NEW_LOCATION_RUN:-}" == yes ]]; then
  python3 -B -P -m location_prepare "${args[@]:0:3}"
  python3 -B -P -m location_run "${args[@]}" --smoke --live --jobs 1
  python3 -B -P -m location_run "${args[@]}" --live --jobs 3
  grade=(--grade)
fi
python3 -B -P -m location_grade "${args[@]}" "$work/location.csv" --jobs 3 "${grade[@]}" >&2
python3 -SB benchmarks/harness/location_report.py "$work/location.csv"
BASH
```

The [public replay](../benchmarks/harness/location_report.py) took about 1.2 seconds. It rejects a one-call overrun, a billionth call, missing rows, a changed prompt or one altered prefix even with a recomputed table digest. The user wrapper changed by one date field relative to the prior grouping study after normalizing the scratch path. All 312 current wrappers matched each other. The private export reproduced the CSV and manifest byte for byte in about 14 seconds. The public data contains digests, path labels and aggregate measurements. Repeating the original message and patch audit requires private records.
