# Choosing Pi reviewer effort

17 December 2026 · [Runner](../benchmarks/harness/reviewer_instructions.py) · [Effort data](harness-samples/reviewer-effort.csv) · [Fresh reviews](harness-samples/reviewer-fresh.csv) · [Manifest](harness-samples/reviewer-effort.json) · [Agy handoff timing](harness-delegation.md#agy-handoff-timing)

**Use native low for inexpensive first passes when another check follows. Keep native high for ordinary and final reviews.** The investigation paragraphs found 7 of 10 fresh defects versus 4 for native high at similar cost. In [60 harder reviews](harness-hard-reviews.md), the advantage narrowed to one additional historical defect and reversed on open-ended research reviews. A switch to medium has no measured advantage.

After the normal shortlist step, add `--first-pass` to the usual `delegate reviewer` command when an independent check will follow. For the extra instructions, use `--prompt native-investigate` on a Pi reviewer. This uses the configured effort, normally high. The [routing guide](harness-delegation.md#choosing-review-effort) explains how overrides work. The manifest records the original benchmark code at commit `e4386b09`. The current runner shares the production prompt implementation.

## Six settings on the original reviews

I compared three requested effort levels on Pi 1.10.0, with its native minimal prompt and with two extra [investigation paragraphs](../skills/delegate/assets/compact-investigate.md) about batching reads and stopping unproductive searches. All used Fireworks DeepSeek 1214 Standard, Bash only, offline with no project memory. Each setting reviewed six buggy Python patches and six corrections. The ten hidden defects are concentrated in six families. Four are in one patch.

| Pi setting | Hits / 10 | Target alarms / 10 | Median s | Sum s | Bash | Requests | Output | Reasoning | Estimated USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Native high | 3 | 0 | 154.8 | 1,848 | 225 | 145 | 362,569 | 341,247 | 0.357 |
| Native medium | 3 | 0 | 165.9 | 1,947 | 264 | 163 | 401,246 | 376,259 | 0.403 |
| Native low | 3 | 0 | 107.5 | 1,299 | 205 | 148 | 259,309 | 241,096 | 0.267 |
| Extra high | 5 | 0 | 131.1 | 1,587 | 191 | 140 | 317,932 | 295,869 | 0.341 |
| Extra medium | 3 | 0 | 132.0 | 1,699 | 212 | 158 | 350,785 | 326,974 | 0.373 |
| Extra low | 2 | 0 | 104.7 | 1,250 | 200 | 140 | 242,849 | 223,400 | 0.270 |

**Low reduced reasoning.** With the native prompt it used 29% fewer reasoning tokens, cost 25% less and took 30% less total time than high. It was faster on 11 of 12 inputs and cheaper on 11 of 12. All three native settings caught exactly the same sparse ticks, missing decimal and ambiguous branch. Low made three more model requests than high. Reasoning accounted for 100,151 of the 103,260 output tokens saved.

**Medium offered no consistent savings.** Native medium cost 13% more than native high. The [earlier effort study](harness-effort.md) flagged possible aliasing of medium to high. The relay checked the requested effort on every call. We cannot observe Fireworks' internal mapping. Medium was tested through the benchmark only. The production selector still accepts low, high and max.

**Extra high again got five hits**, including a conflicting tick at an occupied row and a missing charge offset. Those were also the extra hits in the [earlier comparison](harness-reviewer-instructions.md). Repeating the same inputs does not broaden the sample. Extra high cut Bash launches by 15%, but its model request count fell only 3% this time. The prompt's 12-command instruction was soft. Sixty of 72 reviews exceeded 12 Bash launches, including every native high review.

The exploratory 95% intervals for native low versus native high were −40% to −16% for summed time and −35% to −13% for cost. For extra high versus native high they were −32% to +9% and −23% to +16%. I resampled six paired families with replacement 10,000 times, preserving both versions and recomputing the ratio of sums each time. These intervals describe variation across the selected families. They omit provider drift and repeat-run uncertainty. Equal hit counts do not establish equivalent quality.

## Fresh reviews

The new set contains **ten defects and ten matched corrections**, giving 20 file reviews per configuration. Three targets came from dsdig Python, four from Paseo TypeScript and three from Fugu firmware. Each review was static. The hidden probes ran separately. The same grader read the answers with the family visible and the arm and revision concealed. Identical texts received the same grade. For each family, a match on the earlier version is a hit and a match on its correction is a target false alarm.

| Pi setting | Hits / 10 | Target alarms / 10 | Median s | Sum s | Bash | Requests | Output | Reasoning | Estimated USD | USD per hit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Native high | 4 | 0 | 89.9 | 1,975 | 125 | 142 | 523,177 | 509,456 | 0.424 | 0.106 |
| Extra high | 7 | 0 | 81.0 | 1,836 | 112 | 129 | 491,177 | 477,817 | 0.408 | 0.058 |
| Native low, later supplement | 4 | 0 | 49.5 | 1,215 | 105 | 116 | 306,098 | 293,688 | 0.273 | 0.068 |

| Known defect | Native high | Extra high | Native low |
|---|:---:|:---:|:---:|
| Python · joined separate vector curves | — | ✓ | — |
| Python · rejected a tick spanning the frame | — | — | — |
| Python · interpreted mA as A | ✓ | ✓ | — |
| TypeScript · lost an answer with a repeated header | ✓ | ✓ | ✓ |
| TypeScript · missed a legacy GitLab URL | — | — | — |
| TypeScript · classified an absolute folder link as a file | — | ✓ | ✓ |
| TypeScript · split a multiline math block | — | — | — |
| Firmware · exited slow mode using stale voltage | ✓ | ✓ | ✓ |
| Firmware · corrected a large load drop too slowly | — | ✓ | — |
| Firmware · lost the restored charge reference | ✓ | ✓ | ✓ |

**Extra high caught everything native high caught, plus three more defects.** Three discordant pairs all in one direction give a two-sided exact McNemar p-value of 0.25. It was faster on 15/20 files and cheaper on 13/20. Its summed time fell 7% and cost fell 4%. Resampling ten paired families gives exploratory intervals of −20% to +8% and −16% to +10% respectively. Only the load-drop hit came from a review with more than 12 Bash calls. Giving no credit to over-budget reviews would leave six extra-high hits versus four native-high hits. One other judgment matters. The extra-high answer described two near-coincident ends producing a non-single-valued curve. Requiring explicit mention of the frame boundary would remove this hit. Three-way greedy junctions alone did not earn credit.

**Native low matched the count with a different miss.** It caught the folder case and missed the mA conversion. The later supplement used 42% fewer reasoning tokens, cost 36% less and took 38% less time than native high. Order and load were uncontrolled in this comparison. The first experiment provides the stronger evidence about effort savings.

The results cover 132 Pi reviews and $3.116 of estimated inference. The total excludes connectivity checks, development, Agy and independent review. Dollars per hit includes spending on the corrections and all misses. The fresh high, extra-high and low reviews contained 59, 55 and 51 additional findings respectively. These have not been independently classified. Zero target alarms does not imply perfect precision.

A [separate 42-run study](harness-dsdig-review-bench.md#part-4-review-prompt-ab--pi-minimal-vs-pi-bounded-n3-42-trials) tested a different three-bullet bounded-reading prompt and recorded 46 versus 50 hits in 72 opportunities, with 12% higher cost. Keep those data separate. I would next repeat both high settings on different repos with independent grading of all findings, especially the true cost of reviewing extra claims.

## Method and reproduction

The study ran on 17 December 2026 on macOS with separate Pi clients, offline read-only Bash, no memory and no session deadline. Time is summed child wall time unless labeled median. Concurrent jobs shared provider and machine capacity. Input includes cached tokens. [Historical estimated charges](harness-costs.md) use $0.15 per million fresh input tokens, $0.003 cached and $0.60 output. Reasoning is included in output and charged once. These are modeled costs, not invoices.

For the first 72 runs, I shuffled the 12 fixtures with seed 121422. I rotated six configurations through two randomized Latin squares so that each had the same mean submission position. I first ran one block of six, then the remaining 66 with ten clients. All ten hidden regression tests failed on the earlier revisions and passed on their corrections. Scores follow the [original rubric](../benchmarks/harness/patch-grading.md). For example, an offset caused by subtracting an initial charge is separate from the hidden test for an incorrect integral between knots. A report of a fitted polynomial bias alone does not capture an underestimated bound on the true slope.

I selected the alternative with fewest target alarms, then most hits, then lowest cost. For the fresh comparison, I shuffled 20 fixtures, kept both high-effort configurations adjacent and balanced which went first (seed 121423, ten clients). After seeing low's savings in the first experiment, I separately shuffled the same 20 inputs for native low (seed 121425, five clients). That later run partially overlapped the high comparison. The supplemental order starts at 1 in the CSV. Absolute times between the two batches can differ for reasons unrelated to effort.

The [new cases](../benchmarks/harness/fresh_cases.py) use ten distinct regression targets in three local Git histories. Each has a buggy version and a corrected control. Reviews see a single source file, a diff and a short focus area. Two TypeScript functions predate the available history, so forms and GitLab use whole-file additions. The other eight use the same historical base for both versions. These are reconstructed reviews of known defects. They do not sample the prevalence of defects in ordinary pull requests.

The [probes](../benchmarks/harness/fresh_probes.py) execute TypeScript functions using Node 26 with isolated dependencies and Python functions from the historical dsdig package. The Python probes check a pair of converging paths, a tick spanning a plot edge with an outside control, and mA versus A. The archived full-page tick test never found the panel on either revision. The archived unit test required a later metadata field. Neither failure counts as evidence. The replacements test the relevant functions directly. Firmware verification builds the corrected host regression tests against both historical source trees with Apple Clang. A build error cannot count as detecting the defect.

Use a Mac with the local Paseo, Fugu and dsdig histories, dsdig's virtual environment, the Pi registry, and the delegate installation. The setup runs local tests before live review. The live commands incur inference charges.

```bash
/bin/bash <<'BASH'
set -euo pipefail
umask 077
ulimit -c 0
d=$(mktemp -d /private/tmp/reviewer-effort.XXXXXXXX)
echo "$d"
runner=benchmarks/harness/reviewer_instructions.py
python3 -B "$runner" "$d/effort" --efforts --live --workers 6 --limit 6
python3 -B "$runner" "$d/effort" --efforts --live --workers 10
python3 -B "$runner" "$d/fresh" --fresh pi-extra-high --live --workers 10
python3 -B "$runner" "$d/low" --fresh low-only --live --workers 5
BASH
```

This replays the chosen settings sequentially across batches. Grade each directory's `blind.json` before opening `key.json`. Use the [new rubric](../benchmarks/harness/fresh-grading.md) for fresh and low. Save the resulting ID mapping in `grades.json` and run `python3 -B benchmarks/harness/reviewer_instructions.py DIR --grades DIR/grades.json` in Bash. The [manifest](harness-samples/reviewer-effort.json) records source hashes at export, fixture hashes and CSV digests. The individual texts, assignment keys, raw logs and credentials stay out of Git.

### Checks and limits

1. Missing readings, failed probes, incomplete grades or inconsistent verdicts stop the export. An unrelated finding remains unadjudicated.
2. Missing effort, a different level and a numeric outlier all fail for the new experiments. Only historical four-arm plans without effort recording accept an absent effort.
3. I verified model, route, prompt, offline access, empty memory, effort, completed status and usage against the launch log. The relay checks every outgoing model and effort. The CSV alone cannot attest to the provider's internal reasoning level.
4. The runner checks fixture fingerprints, prompts and assignment order. I compared the two independent preparations of the new fixtures byte for byte by hash.
5. The runner uses fresh clients and no verdict cache. It refuses to resume over unfinished answer directories.
6. The initial local probe preparation inherited the shell environment. After review I isolated the test processes with the delegate sandbox, a minimal environment and a private home, then confirmed identical fixture hashes. The compiler runs separately with a minimal environment. Live reviewers were sandboxed throughout.
7. I checked that a probe could read its own file but could not read the plan or inherit a test secret. All 20 fresh probe outcomes reproduced. Across ten small probes the median startup and check took 212 ms. Validating one metric set averaged 4 µs over 10,000 calls.
8. The replay now loads both historical firmware source trees directly. The original preparation swapped only the changed header. For all three fix commits that header was the sole changed production file. I verified the same failures and fixes with the full historical sources.
