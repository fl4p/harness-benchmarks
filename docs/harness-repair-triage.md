# Which FreeHand repairs should move to high effort?

18 December 2026 · [234 matched low/high attempts](harness-samples/triage-pairs.csv) · [Manifest](harness-samples/triage-pairs.json) · [16 new high attempts](harness-samples/triage-high.json) · [Reproduction](#reproduce-the-analysis)

**Use a reproducible failure to trigger one targeted revision. Leave automatic retries based on token or tool counts off.** None of the fixed rules reduced estimated cost per verified repair relative to starting and stopping at low effort in any group where it could be evaluated. Several found high-risk patches, but a fresh high worker often failed on the same issue.

- **Routine repairs with reliable checks** — Start at low effort. If an independent check exposes a defect, give a high-effort worker the current patch, the failing input, the expected behavior and the observed result.
- **Weak verification** — Keep the existing general high-effort default. A clean worker summary or short run provides little assurance. A passing visible example can miss important behavior.
- **When checks are expensive** — Token use can inform which patches to inspect first in a calibrated workload. Keep short runs eligible. On the additional 16 issues the output rule missed both failures and selected two correct patches that high broke.

![Effect of replacing low-effort patches after 16,000 output tokens across seven task groups. Every group spent more per verified repair.](harness-samples/triage-pairs.png)

In a [follow-up on the initial worker brief](harness-repair-focus.md), 312 new attempts showed that narrower reads reduced early tool output. The combined reading and stopping guidance had little effect on estimated cost per verified repair at either effort.

## Predicting a failure versus fixing it

On the original 36 SWE-bench repairs, the 16,000-token rule selected 10 attempts and caught five of eight failures. Replacing the flagged patches added one verified repair. On the additional 16, both efforts passed 14. High alone solved SymPy 14976 and 18211. Low alone solved Django 15957 and Sphinx 9602. The same rule selected four passing patches, including both losses, and neither recovery.

Across all 52, high output flagged a group with a **36% failure rate** (5/14) compared with **13%** among the rest (5/38). Replacing those 14 patches reduced success by one and increased summed worker time from 72 to 107 minutes. The estimated cost per pass rose 59% (paired 95% interval +34% to +87%). The pass-rate change was −1.9 percentage points (−7.7 to +3.8). There is too little evidence to infer a reliable difference in success.

| Policy on the 52 repairs | Fresh high calls | Initial failures flagged | Gained / lost | Verified | Cost per pass |
|---|---:|---:|---:|---:|---:|
| Low alone | 0 | — | — | 42 | **1.75¢** |
| High from the start | 52 | — | 4 / 3 | 43 | 2.03¢ |
| Fewer than 10 tools | 8 | 1 | 1 / 0 | 43 | 1.85¢ |
| At least 25 tools | 18 | 5 | 1 / 2 | 41 | 3.07¢ |
| At least 16,000 output tokens | 14 | 5 | 1 / 2 | 41 | 2.79¢ |
| At least 64,000 uncached input tokens | 7 | 2 | 0 / 1 | 41 | 2.41¢ |
| Reasoning at least 75% of output | 13 | 4 | 2 / 2 | 42 | 2.55¢ |
| Changed multiple files | 8 | 1 | 0 / 0 | 42 | 2.29¢ |
| Answer mentions trouble or uncertainty | 28 | 6 | 2 / 0 | 44 | 2.82¢ |

Output includes reasoning. The answer rule is a broad keyword search. Even “0 errors” qualifies. Its 28 flags include 22 passing patches. The public reproduction available on the original 36 would have triggered two independent high attempts with zero net gain. Giving the worker the failed example and keeping the patch [recovered one](harness-repair-effort.md#what-the-public-check-caught).

**How much could better prediction save?** Even if failure detection were perfect and free, retrying all ten failures would give 46 passes at 1.98¢ each. Knowing exactly which four retries would succeed would yield 46 at 1.71¢. The lowest achievable cost per pass in these recorded pairs was 1.68¢, with hindsight selecting just the three cheapest recoveries. That leaves about 4% headroom for this particular strategy. A targeted revision changes the work and can have different economics.

## Checks on other workloads

- **dsdig Standard** — The output rule caught 10 of 13 failures and selected 17 passing patches too. It went from 47 to 50 verified out of 60 at 5.60¢ each. Starting at high reached 51 at 3.89¢. Low alone cost 2.98¢. A high reasoning share found six failures among 11 flags, but only one changed to a pass.
- **dsdig Ultrafast** — The output rule gained three and lost two. Using each of six global permutations of high repeat numbers gave 45–46 passes on Ultrafast and 49–50 on Standard. Neither route became cheaper than low under any pairing.
- **Production assignments** — In the recovery group, all eight attempts with at least 25 tools failed. High independently solved only one of those eight. In the earlier replay the same rule selected three and recovered none. These groups reuse assignments. They are separate observations of run-to-run variation.

## What worked after a confirmed failure

On the [same 16 failed lows](harness-worker-revision.md#1-high-revision-after-a-low-first-attempt), a separate blind high retry fixed three. A high revision given the saved patch and a short human-written symptom fixed six. Including the five initial successes, that is **8/21 at 17.25¢** versus **11/21 at 8.21¢** per verified completion. These retries were launched specifically after failures. They differ from the independently scheduled high baselines used above. The comparison combines feedback and patch reuse, and excludes the labor of preparing symptoms.

The output threshold would have missed three of those six recoveries. In the separate [17-task additional regression study](harness-worker-revision.md#3-additional-regression-after-the-first-handoff), five low patches triggered a revision, four recovered, and **all four recoveries were below 16,000 tokens**. A reliable check should run regardless of token count.

The [Pi second-review experiment](harness-repair-requirement.md) also illustrates why a failing example needs an agreed expectation. When the intended behavior is uncertain, surface the ambiguity for review before replacing a working patch.

## Design and limitations

The [pair table](harness-samples/triage-pairs.csv) contains 234 comparisons across seven groups. Each compares independent low and high first attempts at the same task. The cost of **high alone** includes only the high attempt. **Escalation** keeps the low patch unless the signal fires, pays for both calls when it does and always takes the high patch. This can lose a working repair. Prices include unsuccessful attempts at the rates recorded in each source. These are estimated model costs. They exclude test infrastructure, preparing feedback and human review.

- [Original 36 SWE-bench issues](harness-repair-effort.md) and [16 additional issues](harness-repair-boundary.md) used FreeHand compact-both on Fireworks DeepSeek 1214 Standard. I reused all 52 lows and the original 36 highs. For the other 16, I froze the candidate signals, ran a clean high worker on every issue and froze all submitted patches before grading. The low outcomes were already known. Prompt and system hashes match within each of the 16 pairs. Launch times differ.
- [dsdig Standard and Ultrafast](harness-samples/triage-dsdig.csv) used an earlier FreeHand prompt with a short direct-read instruction, 20 issues and three repetitions on each route. I matched by task, route and repetition. The data are fully metered for low and high. The incomplete record belongs to max effort, outside this study. The earlier 360-attempt CSV was untracked. The [exporter](../benchmarks/harness/triage_data.py) retains the 240 relevant rows and analysis columns with [both input and export digests](harness-samples/triage-dsdig.json).
- [Visible test](harness-worker-revision.md) uses 20 other dsdig repairs with an example available during implementation. Both efforts passed all visible examples. Success requires the full evaluation.
- [Production replay](harness-worker-replay.md) and [recovery](harness-worker-recovery.md) each use first attempts on the same 21 reduced coding assignments. I excluded the nine documentation assignments. Recovery’s independent high runs are distinct from the separate blind retries actually launched on failed lows. Some production tasks also occur in the historical dsdig study.

Each comparison is descriptive. Groups overlap and should stay separate. The [rules](../benchmarks/harness/triage_rules.py) use low-attempt data available before grading. The thresholds are exploratory, chosen before collecting the 16 new highs. The focus on output length followed inspection of the historical comparisons. A long response can reflect difficult work. This comparison cannot say whether reducing the response length would improve a repair. Confidence intervals use 5,000 paired bootstrap draws resampling whole issues within a group. They exclude draws with undefined ratios and cannot estimate unseen outcomes when all observed results agree.

## Verification and cost

The 16 new high attempts used 409 tool calls and 1,363 client seconds in aggregate. Estimated additional benchmark spend was $0.250. No defaults changed.

1. Missing pairs or invalid verdicts stop scoring. Missing file counts in production or visible-test data disable the file-count comparison there. Missing evidence never counts as success.
2. The rules only select attempts. A higher risk signal cannot turn an unknown grade into a pass. The final patch can introduce regressions. Tests cover boundary values and both kinds of outcome change.
3. Before launch I checked the earlier control pairs, prompts and low patches. Before reporting I verified the 16 new patch digests, independently compared changed paths with Git, checked for test edits and confirmed all 16 grades were free of infrastructure errors.
4. The manifest fingerprints the input tables, new records, rule definitions and exporter. The new high records bind the frozen plan to the attempt hashes. Answer wording and file counts on earlier repairs come from private saved records. The public export supports numerical replay without exposing those answers.
5. The runner checks the frozen submissions again before and after grading. A failed launch or incomplete grade stops export. Archived grading results for previous studies were reused.
6. Cost includes both workers if selected. Public reproduction timing on the original cohort includes 98.973 seconds across all 36 examples. The feedback comparisons exclude grading and feedback preparation. Undefined bootstrap ratios are counted in the report.
7. Disposable copies with a repeated attempt ID, a missing pair, an unknown label or a stale input digest all failed validation. Loading and validating the table took a median 2.33 ms over 20 runs.
8. An independent review caught omitted public-check time and incomplete input verification. I corrected both and verified the results. All 329 harness tests passed.

## Reproduce the analysis

From the repository root, the [report](../benchmarks/harness/triage_report.py) uses the Python standard library. The chart also needs Matplotlib.

```bash
/bin/bash -e <<'BASH'
python3 -SB benchmarks/harness/triage_report.py
python3 -B benchmarks/harness/triage_plot.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_triage*.py'
BASH
```

A new live run incurs charges for 16 workers and requires the [private historical environment](harness-repair-boundary.md#reproduction), including the exact earlier 36 repair records in `REPAIRS` and the calibrated additional cohort directory in `FRESH`. The earlier private runs supply the initial patch records. Published tables supply their grades. The runner uses Python 3.11 or newer and pins the same shared runtime as the earlier experiment.

```bash
/bin/bash -e -o pipefail <<'BASH'
umask 077
earlier=$(cd "${REPAIRS:?Set REPAIRS}" && pwd)
fresh=$(cd "${FRESH:?Set FRESH}" && pwd)
run=$(mktemp -d)
echo "$run"
mkdir -p "$run/pin/benchmarks/harness"
git archive 208da386 skills/delegate | tar -xf - -C "$run/pin"
git show 208da386:benchmarks/harness/swebench_container_runtime.py \
  > "$run/pin/benchmarks/harness/swebench_container_runtime.py"
export PYTHONPATH="$run/pin/benchmarks/harness:$PWD/benchmarks/harness"
cd benchmarks/harness
python3 -B -P -m triage_run "$fresh" "$run/high" --live --jobs 4
python3 -B -P -m triage_run "$fresh" "$run/high" --jobs 3 --export "$run/triage-high.json"
python3 -B -P -m triage_report --export "$earlier" "$run/triage-high.json" --csv "$run/pairs.csv"
BASH
```
