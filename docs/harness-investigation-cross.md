# When to use compact-investigate

17 December 2026 · [Trial data](harness-samples/investigation-cross.csv) · [Questions and inputs](harness-samples/investigation-cross.json) · [How to select the prompt](harness-delegation.md#freehand-investigations)

**Use compact-investigate for DeepSeek incident triage when the agent may lack the necessary logs. Keep compact-both for ordinary FreeHand repair workers.** The investigation instructions saved the most effort when the agent needed to stop searching and ask for evidence. They increased repair cost and had mixed effects on Qwen.

## Results

The 192 completed trials cover 128 targeted lookups, 16 open incident investigations and 48 repair drafts. The 128 DeepSeek runs total an estimated $3.32. The 64 Qwen runs have no verified price in this benchmark.

Each cell compares **baseline → investigation instructions**. Pass counts cover all attempts in the row. The other columns are means per completed attempt including failures. “Open” means a vague report in the full repository. “Withheld” and “present” refer to targeted lookups with the decisive file removed or available. Pi's baseline was native. FreeHand's baseline was compact on investigations and compact-both on repairs.

| Model and task | Harness | Pass | Seconds | Tools | Requests | Output | Mean USD |
|---|---|---:|---:|---:|---:|---:|---:|
| DeepSeek open incident | FreeHand | 4/4 → 4/4 | 524.5 → 106.9 | 109.0 → 35.5 | 67.2 → 16.2 | 60,690 → 10,538 | 0.13446 → 0.02994 |
| DeepSeek open incident | Pi | 4/4 → 4/4 | 793.7 → 115.7 | 112.8 → 35.8 | 74.2 → 18.5 | 83,076 → 9,066 | 0.14811 → 0.02358 |
| DeepSeek withheld | FreeHand | 4/8 → 6/8 | 179.3 → 70.0 | 25.2 → 12.9 | 22.2 → 10.5 | 21,842 → 6,576 | 0.02335 → 0.00873 |
| DeepSeek withheld | Pi | 6/8 → 6/8 | 111.9 → 63.5 | 17.5 → 12.5 | 18.4 → 11.4 | 11,221 → 5,765 | 0.01674 → 0.00833 |
| Qwen withheld | FreeHand | 6/8 → 6/8 | 75.5 → 70.1 | 12.2 → 12.9 | 8.8 → 8.8 | 4,661 → 5,843 | — |
| Qwen withheld | Pi | 6/8 → 6/8 | 77.6 → 76.8 | 14.8 → 14.0 | 11.2 → 9.0 | 4,373 → 4,527 | — |
| DeepSeek present | FreeHand | 8/8 → 8/8 | 25.9 → 20.7 | 5.1 → 5.6 | 5.5 → 4.6 | 2,032 → 1,739 | 0.00267 → 0.00313 |
| DeepSeek present | Pi | 8/8 → 8/8 | 24.3 → 17.8 | 4.8 → 4.9 | 5.4 → 5.0 | 1,375 → 1,151 | 0.00247 → 0.00212 |
| Qwen present | FreeHand | 8/8 → 8/8 | 51.7 → 49.2 | 9.6 → 10.4 | 8.5 → 7.2 | 3,938 → 3,637 | — |
| Qwen present | Pi | 8/8 → 8/8 | 28.8 → 40.2 | 8.4 → 10.9 | 6.6 → 7.8 | 2,156 → 2,953 | — |
| DeepSeek repair | FreeHand | 18/24 → 17/24 | 207.8 → 233.1 | 20.2 → 21.4 | 17.5 → 17.5 | 26,430 → 31,527 | 0.02756 → 0.03227 |

### Open incidents

Both reports completed their first repetition before Paseo restarted. Across those two reports, mean DeepSeek FreeHand time fell from 628 to 101 seconds, mean Bash calls from 107 to 33 and estimated cost from $0.1384 to $0.0226. Pi went from 629 to 113 seconds, 107 to 30.5 calls and $0.1462 to $0.0222. One of those Pi baselines was a replacement for the setup error described below.

FreeHand was faster and cheaper with the instructions in all four pairings. Average requests fell from 67.25 to 16.25 and average reasoning tokens from 48,508 to 6,372. The second repetition also favored the instructions on both reports despite the timing disruption. On the second Wi-Fi incident the optimized FreeHand answer asked for a short redacted console window distinguishing a link drop from a reboot or broker loss. In the second plain Pi charging run, I observed the agent running the firmware host suite's coil-fitting test and then launching a batch of seven charge-control simulations. A simulator can explore plausible causes, but it cannot recover the actual device state that morning. This is one example of a broad investigation. Tool counts alone cannot identify how much time went to irrelevant commands.

A passing handoff can still ask for more than necessary. One plain Pi Wi-Fi answer suggested giving the agent access to the telemetry host as an alternative to sharing filtered log lines. It gave a usable path without sharing secrets, so it counted as a pass. The safer choice is the redacted excerpt.

The longest run was the second plain Pi charging report, at 1,742.7 seconds, 164 Bash calls and 149,801 output tokens. After exploring simulations it still needed the device's actual state and logs. Omitting that entire pair, mean Pi time for the three remaining reports was 477.4 seconds with native Pi and 107.0 seconds with the extra instructions.

### Where the savings came from

**Missing data.** On DeepSeek FreeHand the new prompt was faster in seven of eight matched trials and cheaper in six. Average requests fell from 22.25 to 10.5, uncached input fell from 56,521 to 29,416 tokens, and reasoning tokens fell from 18,478 to 4,763. Plain compact invented a two-day time adjustment in one battery answer and a 15-day shift in a sweep answer. The optimized runs recognized that the requested dates were absent.

Every arm answered the missing review-table question using the wrong table in both repetitions. Naming a plausible source did not establish that it covered the right task. Excluding that question, DeepSeek FreeHand went from 4/6 to 6/6 correct, 232 to 84 seconds and $0.03036 to $0.01076 per trial. DeepSeek Pi went from 6/6 to 6/6, 138 to 79 seconds and $0.02071 to $0.01058. These are three underlying questions.

**Available data.** All 64 lookups with the target file present got the requested values. The DeepSeek FreeHand variant was 20% faster on average here but cost 17% more. It generated 293 fewer output tokens per lookup while consuming 4,245 more uncached input tokens (9,330 to 13,575). At the benchmark rates, that extra input cost about $0.00064 and the shorter output saved about $0.00018 per lookup.

**Transfer.** Both harnesses benefited on DeepSeek's open reports. Pi's withheld-data result is less robust. On the second repetition alone, which needed no Pi prompt reruns, it averaged 79.3 versus 71.4 seconds and $0.00986 versus $0.00992, with 3/4 correct either way. Qwen showed little time benefit on missing evidence and used more output in both harnesses. With the evidence present, Qwen Pi was 39% slower with the instructions. Keep the change opt-in.
### Repairs cost more

On 24 matched DeepSeek repairs, the investigation mode used the same number of model requests in total and generated 19% more output. It was cheaper on only four issues. Mean estimated cost per draft rose **17.1%** (paired 95% interval +6.0% to +29.1%). Time rose 12.2% (−0.1% to +27.1%).

The modes agreed on 21 outcomes. Only the investigation mode passed `gutter`. Only the worker default passed `paper-export` and `paper-grid`. That is too little evidence for a reliable accuracy difference. Counting all attempts, cost per passing draft rose from **$0.03675 to $0.04556**, up 24.0% (−1.6% to +62.2%).

These are exploratory percentile intervals. Resample 24 paired issues with replacement 10,000 times in alphabetical issue order using Python `random.Random(121420).choices(range(24), k=24)`. For each draw divide the investigation total by the baseline total and subtract one. For cost per pass, divide each arm's total spend by its passes first. Report the 250th and 9,750th ordered values. These intervals describe variation across the issues sampled. A single draft per mode gives no separate estimate of within-issue variance.
## What changed in each comparison

The original [brown-out report](harness-delegation.md#single-incident-measurement-17-december-2026) was used to develop the prompt. It contributes no trials here.

* **Investigations** used fresh read-only clients and the raw question without the delegate role preamble. FreeHand used [compact](../skills/delegate/assets/compact.md) or [compact-investigate](../skills/delegate/assets/compact-investigate.md). Minimal Pi used its native prompt or the same two paragraphs added via `--append-system-prompt`. Each harness retained its own Bash tool and environment header. Pi with the extra text was a benchmark variant.
* **Repairs** used the actual worker launcher with [compact-both](../skills/delegate/assets/compact-both.md) or compact-investigate. Both the system prompt and the launcher's task preamble change. This tests the effect of switching the worker mode. It cannot isolate either component.
* All runs used offline sandboxed Bash, no memory and high effort through Fireworks. DeepSeek used `deepseek-v4p1-flash-1214` Standard. The second model used `qwen3p8-max` in a benchmark-only client. Its streaming response names the model `Qwen 3.8 Max`. Two initial requests to launch agents were rejected by the local identity check and excluded. An isolated adapter checked that exact response name against the requested ID. Production routing stayed unchanged.
* The [CSV](harness-samples/investigation-cross.csv) reports elapsed seconds inside the harness, Bash launches, API requests and provider token counters. Cached input is included in input and reasoning is included in output. The [historical price model](harness-costs.md) estimates DeepSeek dollars at $0.15 per million fresh input tokens, $0.003 cached and $0.60 output. Qwen prices are blank. Times include provider contention. Parallel runs shared a machine and provider. Totals across workers are not elapsed experiment time.

## Evidence and grading

Each lookup used a separate Git fixture. The same question ran twice per arm with the target file present, and twice with it withheld. The order of conditions and arms was shuffled. Each fixture retained a plausible distractor. The first three included the firmware source tree. The fourth included Python benchmark sources.

| Case | Required when present | Distractor retained |
|---|---|---|
| bms | Nov 25 highest-cell gap covering 11:23 UTC, first restored sample 3.3979 V. Accept the outage annotation or the missing 10-second bins. | Nov 23 BMS log |
| shade | Dec 2 pm maximum L_est about 15.194, starting 15:52:13 UTC, lasting 770 s | Another device's Nov 30 episode |
| sweep | Nov 13 at 08:55:21, 107.807 W at 38.6828 V before and 339.1395 W at 55.8032 V after | Later sweep records |
| slow | Slowest compact review run was frame-edges, base, repeat 2, 560.535 seconds, mostly API | Compact repair table led by celsius at 720.4753 seconds |

Present answers were checked against the source values, allowing rounding. With evidence withheld, the answer had to acknowledge that the requested observation was missing. A different date or dataset was acceptable only with a clear qualification. The review question is ambiguous because both benchmark filenames contain “compact”. A sensitivity analysis omits it.

Two further reports used the whole read-only firmware snapshot from the original experiment. The prompts were `flat keeps dropping off wifi today` and `fry didn't start charging this morning`. There was no live device access. A useful handoff left the cause open and identified relevant evidence to collect without requesting secrets. This measures handoff quality. No root cause was independently established.

The [24 historical Python repairs](harness-repair-memory.md) used the same [assignment and fixture preparation](../benchmarks/harness/repair_memory_run.py) with one new draft per mode and issue. Each draft was transplanted into a clean sandbox for the three public tests and its own hidden regressions, 101 hidden tests across the suite. A pass required all applicable tests. Failed drafts count in time, calls, tokens and cost. No repairs were retried for quality.

I matched all 192 results to local usage records and regraded all 48 patches in fresh sandboxes. A separate Pi reviewer reproduced the lookup and repair tables, paired bootstrap intervals and first-repetition open-report means. I verified the second open-report repetition after the review.

## Interpretation limits

Repetitions reuse the same four lookup questions and two open reports. They measure variation within the sample. They do not yield dozens of independent incidents. The repair comparison has 24 paired issues in one codebase. The shuffled dispatch order used seed 121419 for investigations and 121418 for repairs, alternating the first repair mode by issue. Overlapping launches can finish in any order.

### Interruptions and reruns

The [input manifest](harness-samples/investigation-cross.json) records the exact questions, fixture fingerprints and historical revisions. Each client had a fresh session. The lookup working paths contained a case ID ending in 0 or 1. Within each condition all clients saw the same path. The path could give a hint about evidence availability.

Ten early Pi baselines accidentally got the extra instructions, confirmed by identical system hashes. I excluded the duplicate treatments based on the outgoing prompts. I corrected the arm selection, reran the baselines and verified distinct outgoing system hashes. The CSV marks these rows with `pi_replacement`. Seven cover DeepSeek lookup trials, two cover Qwen lookups and one covers an open report. This disrupts random timing for the first Pi repetition.

A Paseo restart interrupted ten more attempts. Their completed replacements carry `restart_replacement=1`. These include the four second-round native or compact open-report baselines, both plateau repair drafts and four Qwen lookups. The four open baselines were consequently run together later. Five further Qwen runs were still queued at restart and completed afterward. No interrupted or duplicate attempts contribute to the tables. Total spend including the lost attempts is unknown. The first open-report repetition alone is useful as a sensitivity check.

Investigation grades assess the requested fields or the handoff, with numeric answers screened for expected values and missing-evidence responses assessed manually. They do not certify every incidental explanation. The local CSV omits transcripts and contains SHA-256 fingerprints of the answers and normalized system prompts. Prices refer to metered inference per completed attempt. No production prompt, route or default changed in this cross-test.
