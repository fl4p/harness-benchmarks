# Which DeepSeek savings transfer across harnesses?

20 December 2026 · [Original cost ranking](harness-leaderboard-cost.md) · [Paired effort results](harness-samples/deepseek-effort.csv) · [Usage versus Pi](harness-samples/deepseek-usage.csv) · [Provider and transfer checks](harness-samples/deepseek-transfer.json)

**Use low effort for minimal Pi on routine repairs with reliable independent tests. Keep high as the general default.** The savings transferred to our provider. The local sample cannot establish quality parity, and the larger public repair sample shows a measurable quality loss. A blanket change or automatic escalation would need separate evidence.

## New local test on Fireworks

[120 submissions](harness-samples/pi-effort.csv) · [Paired results and sensitivity](harness-samples/pi-effort.json) · [Study hashes](harness-samples/deepseek-effort-provenance.json)

Minimal Pi 1.10.0 ran one low and one high attempt on 60 non-Django issues, using Bash only and Fireworks DeepSeek Flash 1214 Standard. Both passed **33/60**, with 31 shared successes. Low alone passed pytest 11044 and Sphinx 9829. High alone passed Seaborn 2813 and Xarray 3364. The paired pass difference was zero with a 95% bootstrap interval from −6.7 to +6.7 percentage points. The exact two-sided paired sign test gave p = 1.00. Four disagreements leave considerable uncertainty.

| On the 59 fully metered pairs | Low | High |
|---|---:|---:|
| Verified repairs | 33 | 33 |
| Model requests | 1,125 | 1,335 |
| Bash calls | 1,459 | 1,714 |
| Output tokens | 788,901 | 1,037,509 |
| Of which reasoning | 581,883 | 789,109 |
| Estimated spend | $0.9393 | $1.2209 |
| USD per verified repair | $0.02846 | $0.03700 |

**Low saved 23.1% per verified repair** on those pairs (95% paired bootstrap interval 4.2–38.0%). Reasoning accounted for 207,226 of the 248,608 fewer output tokens, or 83.4% of that token reduction. All complete cost records matched the local rates of $0.15 uncached input, $0.003 cached input and $0.60 output per million tokens.

Two high attempts timed out at 900 seconds and count as failures. Pytest 5980 had complete usage. Sphinx 9997 was missing three request meters. Both corresponding low attempts also failed. On all 60 pairs the recorded spend was $0.99735 low and at least $1.28317 high. Thus the point saving on the full sample was at least 22.3%, assuming the missing usage is nonnegative. The exact full-sample price and its interval are unknown.

Five attempts across four issues had connection errors or incomplete metering and were retried from clean checkouts. I preserved their original results. Their recorded partial costs were at least $0.0361 low and $0.0607 high outside the table. Removing all four affected issues from the fully metered sample left 55 pairs with a 22.3% saving (1.6–38.7%). Also excluding the remaining timeout left 54 pairs with a 24.1% saving (3.8–40.0%). Two smoke checks cost $0.00075 combined. Including smoke and interruptions, local benchmark model usage was at least $2.378. This excludes development, grading and analysis.

### Design and verification

I sampled 60 issues without replacement from 249 calibrated historical repairs with seed 20261221. These issues were used in earlier FreeHand research. The sample covers eight projects, including 21 Sphinx issues. This tests a different harness on known tasks. It is not a fresh out-of-sample estimate.

The runner submitted pairs in alternating order with four concurrent slots, fresh offline checkouts and identical task text within each pair. The native Pi system prompt digests varied between launches in temporary working directories. The local relay checked the requested model and effort. The two smoke checks exercised both effort routes. I kept all failures, including the two timeouts. No test edits were detected. A second clean grade for each of the 111 distinct nonempty issue and patch combinations matched the 118 completed submissions. The grader rejected both empty timeout patches.

The comparison uses total model spend divided by the number of verified repairs, so failed attempts cost money. I resampled entire issue pairs 20,000 times with seed 20261220. Single attempts per effort leave uncertainty about repeatability. The public data motivated this particular experiment. I did not change production settings.

## Public DeepSeek-V4.1-Flash results

**Lower reasoning effort saved money per successful attempt across all 25 harnesses.** The quality tradeoff depended on the workload. On the original 21 harnesses, low effort cost 20.4% less per success overall but lost 174 passes in 12,285 attempts. DeepSWE accounts for 154 of those lost passes. For an unattended code fix, that tradeoff matters.

I used the [21-harness release](https://huggingface.co/buckets/harness-hub/harness-leaderboard/tree/releases/v0.1.18/20261217T171304Z) for discovery. Before computing the effort comparison on [the four additions](https://huggingface.co/buckets/harness-hub/harness-leaderboard/tree/releases/v0.1.20/20261220T075659Z), I recorded the prediction that low would save money per pass in each suite. Bionic, Crush, Goose and MiniMax Code use the same tasks as the original 21. Their aggregate board ranks were already public. The test addresses transfer across harnesses only.

| Harness group and benchmark | Low passes | High passes | Low / high USD per pass | Saving with low, 95% interval | Pass change in percentage points, 95% interval |
|---|---:|---:|---:|---:|---:|
| Original · DeepSWE | 4,072/6,804 | 4,226/6,804 | 0.1415 / 0.1725 | 17.9% [15.5, 20.3] | −2.26 [−3.84, −0.72] |
| Original · Terminal-Bench | 4,055/5,481 | 4,075/5,481 | 0.0329 / 0.0447 | 26.4% [21.9, 31.0] | −0.36 [−1.84, 1.08] |
| Original · Both | 8,127/12,285 | 8,301/12,285 | 0.0873 / 0.1097 | 20.4% [18.6, 22.3] | −1.42 [−2.49, −0.35] |
| Added · DeepSWE | 754/1,296 | 765/1,296 | 0.1270 / 0.1547 | 17.9% [13.1, 22.3] | −0.85 [−4.17, 2.39] |
| Added · Terminal-Bench | 777/1,044 | 750/1,044 | 0.0308 / 0.0421 | 27.0% [21.3, 32.4] | +2.59 [0.38, 4.89] |
| Added · Both | 1,531/2,340 | 1,515/2,340 | 0.0782 / 0.0989 | 21.0% [18.1, 23.9] | +0.68 [−1.37, 2.78] |

All 50 harness-by-suite point estimates favored low on cost per pass. Three individual DeepSWE intervals included zero (Codex, Copilot CLI and OpenHands SDK). Combined savings varied from 10.0% for Copilot CLI to 33.6% for fx. A cheaper pass does not imply a higher chance of solving any particular issue. For instance, Oppi high solved 428/585 and low solved 412/585, while low cost 27.2% less per pass.

### What changes the bill?

On the original 21 harnesses, the mean scored attempt fell from $0.07415 to $0.05776. I reconstructed costs from the published counters at $0.13 per million uncached input tokens, $0.002 cached and $0.59 output. Across all exported effort rows, the largest difference between the reconstructed and recorded mean saving was below $0.000001.

| Source | USD saved per attempt | Share |
|---|---:|---:|
| Output, down from 72,611 to 54,058 tokens | 0.01095 | 66.8% |
| Cached input, down from 8.60M to 6.50M | 0.00420 | 25.6% |
| Uncached input, down from 108,467 to 98,939 | 0.00124 | 7.6% |

Average calls fell from 80.3 to 72.6. Output includes reasoning and visible tokens. The aggregate records cannot separate those two. The share explained by output was 61% for DeepSWE, 84% for Terminal-Bench and 71% overall on the four added harnesses.

To check whether failures simply ended sooner, I kept the 1,496 original harness and task combinations that passed all three attempts at each effort. Low still cost $0.03998 per attempt versus $0.05142 for high, a 22.2% reduction. This conditions on success and emphasizes easier work. It does not estimate effects for the failed tasks.

### Do cheap harness characteristics transfer?

I compared the ranks of 21 harnesses across the two suites at each fixed effort. Lower cost per pass on DeepSWE predicted lower cost per pass on Terminal-Bench only weakly (Spearman 0.35 low, 0.38 high). Fewer DeepSWE calls gave correlations of −0.18 and −0.28 with Terminal-Bench cost per pass. Uncached input on Terminal-Bench was associated with DeepSWE cost per pass at high effort (0.82), but reversing the two suites gave 0.00. These are exploratory associations across 21 observations, with multiple metrics examined. I would not use them to justify a fixed tool-call cap.

On the 27 DeepSWE tasks where both Codex and Pi passed 3/3 at high effort, Codex made 13 more calls per attempt but used about 56,600 fewer uncached input tokens and 9,435 fewer output tokens. It cost $0.0123 less per attempt. On the 32 tasks where Oppi and Pi both passed 3/3, Oppi saved $0.0087 on uncached input but spent $0.0102 more on cached input and output combined. Harness settings, prompts, tool policies, versions and providers vary together. These examples cannot isolate a particular feature.

### Providers and exclusions

The [board's scoring method](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/README.md) removes infrastructure exclusions. I also charged every recorded excluded dollar to the corresponding group without adding any successes. Low retained its cost advantage in all 50 comparisons. The original pooled figures rose to $0.0948 versus $0.1214 per pass.

This changes some harness comparisons substantially. Pi high went from $0.0971 to $0.1757 per pass, while OpenHands high went from $0.1062 to $0.1067. Of Pi's 634 excluded attempts across efforts, 629 were on DeepInfra and 619 carried the broad invalid-rule label. The [run records](https://huggingface.co/buckets/harness-hub/harness-leaderboard/resolve/experiments/runs.csv) include several exclusion mechanisms. These amounts describe recorded spend in this release. They cannot establish a recurring Pi failure rate.

Some harnesses used entirely different providers across effort levels. Restricting the original data to 1,400 harness and task combinations with the same provider on all six scored attempts retained 16 harnesses. Low cost $0.07205 per pass (2,974/4,200), high $0.09187 (3,008/4,200), a 21.6% saving. This restriction also changes the task mix.

### Method

There are 29,250 scored attempts, three per effort, harness and task. Cost per pass divides total spend on scored attempts, including failures, by total passes. I pooled actual attempts across 108 DeepSWE and 87 Terminal-Bench 2.1 tasks, so the two suites receive different weights here. For intervals I resampled tasks 20,000 times within suite, keeping all harnesses, efforts and repeats together, seed 20261220. Intervals describe sensitivity to task composition for fixed harnesses. They omit provider drift, repository clustering and multiplicity adjustments. Raw comparisons favoring low on every harness share the same tasks and cannot count as 25 independent replications.

## Reproduction and safeguards

Download [v0.1.18 trials](https://huggingface.co/buckets/harness-hub/harness-leaderboard/resolve/releases/v0.1.18/20261217T171304Z/trials.csv.gz) and [v0.1.20 trials](https://huggingface.co/buckets/harness-hub/harness-leaderboard/resolve/releases/v0.1.20/20261220T075659Z/trials.csv.gz) as `old.gz` and `trials.gz` in a temporary directory. From that directory, the following commands reproduce the tables with Python and NumPy.

```bash
/bin/bash -e -o pipefail <<'SH'
repo=/Users/fab/dev/vibe
src="$repo/benchmarks/harness"
python3 -B "$src/deepseek_effort.py" old.gz trials.gz > effort.csv
python3 -B "$src/deepseek_usage.py" old.gz > usage.csv
python3 -B "$src/deepseek_transfer.py" old.gz effort.csv > transfer.json
python3 -B "$src/pi_effort_report.py" "$repo/docs/harness-samples/pi-effort.csv" > local.json
SH
```

The [local runner](../benchmarks/harness/pi_effort_pairs.py) requires the calibrated six-wave workspace and original Podman images. I verified the public downloads against the release indexes. Their hashes are pinned in the analysis. It rejects the wrong release or incomplete triplets. Missing auxiliary token counts are treated as zero for usage summaries. All scored rows contained prices. The local analysis rejects incomplete pairs, invalid success states and mismatched task prompts. Missing usage keeps the pass comparison and suppresses the complete price estimate. There is no cached verdict.

The private archive at `~/.local/share/harness-research/deepseek-effort-20261220.zip` contains the pinned design, prompts, code, patches, grades and interruptions. From a fresh extraction, `/bin/bash -c 'python3 -B snapshot/benchmarks/harness/pi_effort_report.py output.csv live'` reproduced the local CSV and summary. The export took 0.38 seconds and the public effort analysis about two seconds. All 101 related tests passed, including damaged input, incomplete pairs, mismatched prompts and an unmetered timeout. The published CSVs and JSON reproduced byte for byte.
