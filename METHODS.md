# How to read the results

These are selected experiments from December 2026. Start with the [four-harness comparison](README.md), then use the [complete tables](RESULTS.md) to check where the pattern changed. We selected these studies for the questions they address, including tests where an initial gain disappeared. Some reuse the same issues. Pooling all rows into a single leaderboard would double count work and mix different task distributions.

## Pi configuration

The four-harness study used Fireworks Standard `accounts/fireworks/models/deepseek-v4p1-flash-1214`, high reasoning effort, a fresh checkout per attempt and a 900-second wall-clock budget. There was no fixed dollar cap. The Pi adapter used its native prompt and exposed Bash as the only model tool. Here is the option list from the isolated runner, with the local provider alias and model argument shown as placeholders.

```text
--provider <relay-provider> --model <model> --thinking high
--mode json --no-session --no-approve
-ne -ns -nc -np --no-mcp --no-themes --tools bash -p
```

The runner provided isolation outside Pi. It ran the model client on the host and routed shell commands into a disposable offline Linux container. The flags alone do not provide that isolation. The relay handled model access and token accounting. The model received the original issue statement and a common brief to change source only, run a focused check, leave tests untouched and report verification. It could run existing tests. The grading patch was withheld.

FreeHand used our compact text prompt plus two instructions about when to edit and grouping related edits, labeled [`compact-both`](GLOSSARY.md#compact-both). The glossary prints the full prompt. It also ran Bash in the container from a host client. DeepSeek Harness 0.2.2-rc.1 (`dsh`) and OpenHands SDK 1.62.0 ran inside the container with their own adapters. All four had the same task and model. Their tool definitions, system prompts, request options and execution overhead could differ. The measurements compare complete setups.

## Grades and uncertainty

The main sample came from [SWE-bench Verified](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified). Screening 93 issues for offline replay and task characteristics yielded 15 Django, 9 Sphinx, 9 SymPy and 3 pytest issues. We selected them before seeing model results. The historical fixes for 14 issues touched multiple Python source files. The grader used local ARM64 environments, selected test modules and SQLite for Django. Dependency versions can differ from official per-issue images. The results are local comparisons, with possible prior model exposure to public issues.

Across these 36 base checkouts, 75 designated regression tests failed or errored and 1,582 preservation checks passed. All passed with the reference repairs. A worker needed an applicable source patch and a passing grading run covering both groups. Editing tests, timing out and submitting an empty patch counted as failures. One Pi attempt timed out in the main comparison and its spend is included.

We shuffled the issue list and rotated harness order in each of three rounds. The main table estimates the chance that **one attempt** passes, averaged over this sample. A task solved once in three tries contributes one success and two failures. Cost per solve is the sum of estimated model costs across all scored attempts divided by the number of successes.

For the main comparison, [report.py](report.py) draws 36 issue IDs with replacement 20,000 times using seed 20261220. Each draw keeps all rounds and harnesses together and recomputes pass rates, cost per solve and the saving from using Pi relative to each other harness. The table gives the 2.5th and 97.5th percentiles. The intervals describe sensitivity to issue mix. They omit provider drift, repository-level clustering and multiple-comparison adjustments. With only three runs per issue, they provide limited information about variability on a fixed task.

## Local data

[local.csv](data/local.csv) has one row per study, task, round and configuration. The [data dictionary](data/README.md) lists every column of the four files, and the [glossary](GLOSSARY.md#arm-names-by-study) defines each arm label. The review strategy reuses the first patch and includes the cost and requests of both stages. Summing strategies would charge its baseline twice.

- `passed` is the binary outcome used in the report. `original_passed` retains the initial grade for the checkout correction below.
- `requests` counts model calls. `tools` counts tool calls. Their granularity varies across harnesses.
- `usd` estimates scored model usage at $0.15 per million uncached input tokens, $0.003 per million cached input tokens and $0.60 per million output tokens. Output includes reasoning. Recompute it as `((input - cached) * 0.15 + cached * 0.003 + output * 0.60) / 1e6`.
- `unpriced_requests` flags missing usage. The amount shown is then a lower bound. Token fields are blank for incomplete records and for the evidence strategy summaries, which carry costs directly.
- Costs exclude grading compute, setup, smoke tests and separate infrastructure retries. For example, five interrupted attempts were replaced in each effort study. The scored Pi study still has two high-effort timeouts, including three unpriced calls on Sphinx 9997. Removing that pair from both arms leaves 33 successes each and $0.93929 low versus $1.22085 high.
- Public Python issue IDs allow pairing across studies. Small task labels are local to each study. Private task content, session identifiers, transcripts and patches are omitted.

[swe6.csv](data/swe6.csv) records a separate six-issue pilot with three rounds. The workers edited from the host without access to the full in-container test environment. Nine of 54 attempts timed out, eight without recorded prices. We report only outcomes and missingness for this pilot. Five issues also appear in the later eight-issue sample.

### Other local comparisons

The [glossary](GLOSSARY.md#added-instructions) gives the exact text of the neighbor, evidence and review instructions.

| Study | Design and limits |
|---|---|
| `crossover` | Pi 1.10.0 and FreeHand 0.1.3, same 36 issues, three new rounds. Arm names give runtime then prompt. We standardized the task, Bash definition and request options across runtimes. One call on a Pi timeout with the compact prompt was unpriced. |
| `swe8` | Eight other Verified issues, two rounds, in-container tests available. Three tasks new to this small comparison drove FreeHand's lead. |
| `terminal8`, `terminal6` | Two selected [Terminal-Bench 2.1](https://github.com/harbor-framework/terminal-bench-2-1) sets, two rounds per task. The verifier was added after the agent exited. Each untouched environment scored zero and the supplied solution scored one. The six-task comparison also includes stock FreeHand. |
| `tools` | Six standalone Python modules, two rounds, public and hidden tests. Pi's four tools were Bash, read, edit and write. All three configurations passed every attempt. |
| `guides` | The same eight short tasks and three global instruction sets, all replayed in minimal Pi twice in opposite orders. We moved specialized guidance out of the default prompt. None of the tasks needed that guidance. The guide names identify the source of the text, not the client used. |
| `pi-effort` | One run per effort on 60 issues sampled from the 249 below. Both efforts solved 31 in common and two each that the other missed. |
| `fh-effort` | FreeHand compact-both, 102 issues across 11 repositories, three rounds. The initial patch extractor included pre-existing generated files on two scikit-learn issues. Regrading after removing only byte-identical generated additions changed all six grades on 14141 to passes and none on 25747. The original totals were 261 low and 270 high. |
| `neighbor-first`, `neighbor-repeat` | FreeHand compact-both with and without a request to check a related case. Three rounds each on 158 and 91 non-Django issues from [SWE-bench](https://huggingface.co/datasets/princeton-nlp/SWE-bench) outside Verified. The second sample reversed the direction of the small initial gain. |
| `evidence-pilot`, `evidence-fresh` | One round on 37 issues selected for mixed earlier outcomes, followed by 36 previously unseen issues from Sphinx and SymPy. The repository mix also changed. The evidence prompt asked for independent support for the expected behavior before writing a check. The review strategy gave a second worker a fresh session with the baseline patch, authority to correct it and its own 900 seconds. It had no access to the hidden grade. |

## Five harnesses on 500 issues

The [study write-up](docs/harness-deepseek-500.md) is the full account of this study. [ultra500.csv](data/ultra500.csv) records a five-arm comparison on 500 issues with three rounds per issue and arm, 7,500 attempts in total. It began on 21 December 2026. All arms used the Fireworks Ultrafast router `accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast` at high effort, the same issue brief, an offline workspace and a 900-second limit. The API reported DeepSeek V4.1 Flash 1214 as the underlying model.

- **Arms.** `pi-minimal`, `freehand-compact-both`, `dsh` and `openhands` are the setups of the four-harness study. `pi-stock` is Pi 1.10.0 in a clean agent directory with its built-in read, Bash, edit and write tools.
- **Issues.** We chose issues by eligibility and offline controls before seeing any model outcome. Each issue had to pass a clean checkout, fail its target tests on the unfixed code and pass them with the reference repair. 250 issues had appeared in our earlier studies (`archive`) and 250 had no earlier worker result (`new`). We preferred new issues outside Django to widen repository coverage, but only 21 eligible new issues were outside Django. The other 229 new issues are all of the sample's Django issues, and the `archive` cohort has none. The sample has 229 Django, 75 Sphinx, 67 SymPy, 54 pytest, 17 xarray, 17 Pylint, 15 seaborn, 12 Astropy, 8 Matplotlib, 5 scikit-learn issues and 1 Flask issue.
- **Scoring.** Rounds were shuffled and the arms interleaved. A wrong answer or a timeout was not retried. Twelve attempts timed out and count as failures. Five of them, all on SymPy 21271, lack usage for one request each. Their `usd` and token fields are blank. The report leaves that issue out for every arm.
- **Prices.** `usd` uses $0.375 per million uncached input tokens, $0.0075 per million cached input tokens and $1.50 per million output tokens, 2.5 times the Standard rates. Compare dollar figures within this study only.
- **Open items.** Two `pi-stock` attempts in round three, on Sphinx 9459 and Sphinx 7760, have a patch and no grade. Their rows have status `ungraded`. The report leaves out both issues for every arm, which keeps the comparison paired. Together with SymPy 21271 this leaves 497 issues.
- **Audit.** The data file holds the original grades. A later audit replayed 141 attempts whose tests failed to start and found 10 to 15 more passes per arm. Its verdicts are in the write-up and are not part of the data file.
- **Intervals.** [report.py](report.py) draws the 497 fully observed issues with replacement 20,000 times using seed 20261224 and keeps each issue's 15 attempts together. The intervals describe sensitivity to the issue mix. They carry no adjustment for multiple comparisons.
- **Limits.** Costs exclude smoke tests, interrupted attempts that were rerun and grading compute. The run moved from a Mac to a Linux host partway through, so `worker_seconds` is not comparable across the whole file. The export applied the study's validation rules to every graded attempt: the requested and reported model, the patch hash, agreement between result and grade, and a price that matches the token counts.

## Public leaderboard

This is a secondary analysis of the Harness Leaderboard's DeepSeek V4.1 Flash runs. We used the [original 21 harnesses](https://huggingface.co/buckets/harness-hub/harness-leaderboard/tree/releases/v0.1.18/20261217T171304Z) for discovery. Before computing the comparison for [four additional harnesses](https://huggingface.co/buckets/harness-hub/harness-leaderboard/tree/releases/v0.1.20/20261220T075659Z), we predicted lower cost per solve at low effort on each suite. Bionic, Crush, Goose and MiniMax Code used the same tasks and their overall board ranks were already public. The second comparison tests transfer to new harnesses on familiar tasks.

[leaderboard.csv](data/leaderboard.csv) contains derived totals per harness and suite. Each harness contributed three scored attempts per effort on 108 DeepSWE and 87 Terminal-Bench tasks. We pooled attempts, so DeepSWE contributes more weight. The 50 comparisons share tasks. Different providers sometimes served the two effort levels. Do not equate the board's Pi configuration with our local Bash-only setup.

The primary calculation uses the board's recorded prices and [exclusion rules](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/README.md). It covers 14,625 scored attempts per effort, including failures. Infrastructure exclusions totaled 1,198 at low and 1,456 at high. The `including_excluded_per_pass` columns charge recorded excluded spend without crediting any more solves. Low effort still cost less per pass in all 50 comparisons. The archived public prices differ from our local rates. The public data here support aggregate comparisons only.
