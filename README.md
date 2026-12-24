# Coding Agent Harness Benchmarks

These experiments measure how the harness around a coding model changes solve rate and cost. A harness is the program between the model and the task: it sends the system prompt, defines the tools and runs the model's tool calls. The local experiments summarized on this page used one model, DeepSeek V4.1 Flash 1214 served by Fireworks.

## Abstract

Lower reasoning effort consistently reduced cost per solve, but the effect on solve rate varied by task. In our analysis of 29,250 public leaderboard attempts with DeepSeek V4.1 Flash across 25 harnesses, low effort cost 18% less per solve on DeepSWE and 26.5% less on Terminal-Bench. Solve rate fell by 2.0 percentage points on DeepSWE and changed little on Terminal-Bench.

In our local FreeHand experiments, asking the agent to check an additional case yielded 369 verified fixes versus 370 without that instruction across 249 issues and three rounds. Independent review added one fix across 73 issues at the cost of 1,378 extra model requests.

In a four-harness comparison on 36 Python issues, Bash-only Pi, FreeHand and OpenHands each passed 86 of 108 attempts. Pi cost 18.9% less per solve than FreeHand and 25.4% less than OpenHands. FreeHand was cheaper per solve on a separate eight-issue sample.

A larger run on 500 issues repeated the comparison on Fireworks' faster Ultrafast route. On the 497 fully observed issues, all five setups passed between 55.0% and 55.9% of attempts. Bash-only Pi cost about 12% less per solve than FreeHand, OpenHands and DeepSeek Harness.

## Experiment overview

We ran paired experiments on the same tasks to compare complete harnesses, then varied individual settings to see which effects carried across runtimes and workloads. We also analyzed two releases of the public [Harness Leaderboard](https://huggingface.co/spaces/harness-hub/harness-leaderboard) separately.

**Pass rate** is the fraction of attempts that passed the independent grader. **Cost per solve** divides estimated model spend on all scored attempts, including failures, by the number of passes. Several studies reuse issues, so compare configurations within each experiment.

| Experiment | What we compared | Sample | Conclusion |
|---|---|---|---|
| [Harness comparison](#harness-comparison) | Pi, FreeHand, DeepSeek Harness and OpenHands SDK under the same model and time budget | 36 SWE-bench Verified issues × 3 rounds × 4 harnesses | Bash-only Pi had the lowest cost per solve (2.07¢) and tied FreeHand and OpenHands at 86/108 passes. |
| [Five harnesses on 500 issues](#five-harnesses-on-500-issues) | The same four harnesses plus Pi with its default tools, on the Ultrafast route | 497 issues from 11 repositories × 3 rounds × 5 setups | Pass rates were within one point of each other. Bash-only Pi cost about 12% less per solve than the three other harnesses. |
| [Prompts and tools](#prompts-and-tools) | Swapping system prompts between runtimes, adding file tools and shortening global instructions | 432 prompt trials plus smaller tool and instruction studies | Pi's prompt reduced requests by 12.9% across both runtimes. Extra file tools raised costs on the small Python tasks. |
| [Reasoning effort](#reasoning-effort) | Low vs high effort with Pi and FreeHand | 60 paired trials in Pi and 306 in FreeHand | Low effort cut cost per solve in both harnesses. Pi tied on passes, while FreeHand solved 9 fewer cases in 306 attempts. |
| [Verification and review](#verification-and-review) | Extra behavioral checks, evidence for expected behavior and independent patch review | 249 issues for extra checks, then a 37-issue pilot and 36 fresh issues | Extra checks yielded no net gain. Independent review added one fix in 73 cases for 1,378 extra requests. |
| [Variation across tasks and rounds](#variation-across-tasks-and-rounds) | Repeating runs and changing the task sample | 14 Terminal-Bench 2.1 tasks and 8 additional SWE-bench issues | Pi and FreeHand traded the lead across two rounds on eight terminal tasks. Both finished at 13/16. |
| [Public leaderboard analysis](#public-leaderboard-analysis) | Whether effort savings transfer across harnesses | 25 harnesses, 2 suites, 29,250 scored attempts | Low effort cost less per solve in all 50 comparisons. The overall pass rate fell only on DeepSWE. |

[Methods and configurations](METHODS.md) · [Glossary and arm names](GLOSSARY.md) · [Results and intervals](RESULTS.md) · [Data and columns](data/README.md) · [Analysis script](report.py)

## Harness comparison

Each harness attempted the same 36 Python issues from Django, pytest, Sphinx and SymPy three times. We used DeepSeek V4.1 Flash 1214 on [Fireworks Standard](GLOSSARY.md#model-and-provider) at high effort with a 900-second limit per attempt. Token usage was recorded for all 9,122 model requests. Bash-only Pi had the lowest cost per solve in each round.

The [glossary](GLOSSARY.md#harnesses) describes the four setups in full.

- Bash-only Pi is [Pi](https://github.com/earendil-works/pi) in our [minimal configuration](METHODS.md#pi-configuration). It kept the native system prompt and exposed only Bash in an isolated offline checkout. The model could read, edit and test using shell commands. Each attempt started without skills, extensions, project instructions, MCP servers or subagents. The comparison did not include stock Pi.
- FreeHand compact-both is [FreeHand](https://github.com/microsoft/FreeHand) with our short Bash-only system prompt plus two added rules, one on when to start editing and one on grouping related edits. The glossary prints the [full compact-both prompt](GLOSSARY.md#compact-both).
- [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) and [OpenHands SDK](https://github.com/OpenHands/software-agent-sdk) ran with their own prompts and tools.

![Cost per verified fix in US cents. Pi 2.07, DeepSeek Harness 2.50, FreeHand 2.55, OpenHands 2.77.](plots/cost.svg)

| Harness | Verified | Pass rate (95% interval) | Model requests | Estimated spend | Cost per solve |
|---|---:|---:|---:|---:|---:|
| Pi, Bash only | 86/108 | 79.6% (66.7–91.7%) | 2,018 | $1.777 | **2.07¢** |
| DeepSeek Harness | 83/108 | 76.9% (63.9–88.9%) | 2,227 | $2.076 | 2.50¢ |
| FreeHand, compact-both | 86/108 | 79.6% (66.7–90.7%) | 2,475 | $2.192 | 2.55¢ |
| OpenHands SDK | 86/108 | 79.6% (66.7–91.7%) | 2,402 | $2.381 | 2.77¢ |

Pi used fewer model requests, fewer uncached input tokens and fewer output tokens than the other three harnesses. The difference in pass rates was small. Five issues defeated every harness in every round.

We graded selected SWE-bench Verified issues locally. The 95% bootstrap intervals reflect variation across issues. Each resampled issue keeps all three attempts and all four harnesses together. [Grading and uncertainty](METHODS.md#grades-and-uncertainty)

## Five harnesses on 500 issues

We repeated the comparison on a larger and broader sample: 500 issues from 11 Python repositories, three rounds each, with DeepSeek V4.1 Flash 1214 on Fireworks' [Ultrafast route](GLOSSARY.md#model-and-provider) at high effort and a 900-second limit. A fifth setup, Pi with its default tools, ran alongside the four harnesses. The [study write-up](docs/harness-deepseek-500.md) has the full analysis.

These results are interim. Two of the 7,500 attempts still await a grade. The table covers the 497 issues with a grade and complete usage for all 15 attempts, and it uses the original grades.

| Setup | Verified | Pass rate (95% interval) | Model requests | Estimated spend | Cost per solve | Saving with Bash-only Pi (95% interval) |
|---|---:|---:|---:|---:|---:|---:|
| Pi, Bash only | 833/1,491 | 55.9% (51.9–59.8%) | 26,620 | $77.29 | **9.28¢** | — |
| Pi, default tools | 822/1,491 | 55.1% (51.1–59.2%) | 26,295 | $76.54 | 9.31¢ | 0.4% (−4.2 to 4.7%) |
| DeepSeek Harness | 821/1,491 | 55.1% (51.1–59.1%) | 28,791 | $86.13 | 10.49¢ | 11.6% (7.9 to 15.1%) |
| OpenHands SDK | 827/1,491 | 55.5% (51.5–59.5%) | 31,700 | $87.41 | 10.57¢ | 12.2% (8.0 to 16.5%) |
| FreeHand, compact-both | 820/1,491 | 55.0% (51.0–59.0%) | 31,190 | $87.08 | 10.62¢ | 12.6% (8.7 to 16.4%) |

- **Pass rates.** No setup passed more often than Bash-only Pi. Each paired interval for the difference includes zero, so the run does not establish a quality winner.
- **Cost.** Bash-only Pi cost less per solve than each of the three other harnesses, and those intervals exclude zero. The point estimates are smaller than the 17–25% measured on 36 issues, whose intervals were wide.
- **Pi's file tools.** Pi with its default read, Bash, edit and write tools showed no detectable difference from Bash-only Pi in cost per solve or in passes.
- **Repository mix.** Half of the issues had appeared in our earlier studies and half were new. The new half holds all 229 Django issues, and 63.9% of Django attempts passed against 41.3% on the other new issues and 48.6% on the earlier ones. The difference between the two halves reflects repositories as much as novelty.

**Audit of the grades.** After the run, a check of the grading logs found 141 attempts on 24 issues that were scored as failures because the test environment failed to start. Replaying those unchanged patches twice gave the same verdicts both times and added 10 to 15 passes per setup, for example 845/1,500 for Bash-only Pi. With the replayed verdicts Bash-only Pi cost 12.3% less per solve than FreeHand (95% interval 8.4–16.1%) and the ordering stayed the same. The write-up describes the [audit](docs/harness-deepseek-500.md#audit-of-test-startup-failures). The table above and [the data file](data/ultra500.csv) hold the original grades.

Dollar figures are not comparable with the other sections, because the Ultrafast route costs 2.5 times the Standard rates. [Design and limits](METHODS.md#five-harnesses-on-500-issues) · [Intervals and cohorts](RESULTS.md#five-harnesses-on-500-issues--deepseek-ultrafast) · [Per-attempt data](data/ultra500.csv)

## Prompts and tools

### System prompt crossover

We ran the same 36 issues again with two system prompts, Pi's native prompt and our compact-both prompt, each in both runtimes. We held the Bash tool definition and task text fixed. **Pi's prompt reduced model requests in both runtimes**, by 12.9% overall.

| Runtime | Pi prompt | compact-both prompt |
|---|---:|---:|
| Pi | 2,058 requests · 85/108 passed | 2,358 requests · 82/108 passed |
| FreeHand | 2,043 requests · 86/108 passed | 2,348 requests · 84/108 passed |

In FreeHand, switching to Pi's prompt cut cost per solve by 8.9%. The four-harness comparison also varied tool definitions and runtime settings, so we cannot attribute the original cost gap to the prompt alone.

### File tools

We compared Bash-only Pi with Pi given four tools: Bash, read, edit and write.

| Tasks | Bash only | Four tools |
|---|---:|---:|
| Six SWE-bench issues run three times | 9/18 passed | 6/18 passed |
| Six standalone Python tasks run twice | 12/12 passed | 12/12 passed |

On the standalone tasks, the extra tools raised estimated spend from $0.0441 to $0.0562 (+27%). On the SWE-bench issues, seven Pi attempts timed out and six lack cost records.

The [500-issue run](#five-harnesses-on-500-issues) repeated this comparison with Pi's default tools and found no detectable difference in passes or cost.

### Global instructions

We moved specialized guidance out of three global instruction sets, written for Claude Code, Codex CLI and Pi, and replayed each version in Pi. Both versions passed 48/48 on eight small tasks. The shorter instructions cut estimated model cost by 31.9% overall and by 16.7% for the Pi-specific guide. None of these tasks required the omitted guidance.

## Reasoning effort

Lower effort reduced cost per solve in both local studies. The effect on correctness differed across samples.

| Harness | Low effort | High effort | Saving per solve at low effort |
|---|---:|---:|---:|
| Bash-only Pi | 33/60 | 33/60 | 23.1% on 59 fully priced pairs |
| FreeHand compact-both | 264/306 | 273/306 | 32.1% |

Pi solved 31 issues at both settings and two more at each setting that the other missed. The FreeHand study covered 102 issues across 11 repositories with three attempts per setting. Low effort cost less but lost nine solves, a drop of 2.9 percentage points. [Missing prices and grading correction](METHODS.md#local-data)

## Verification and review

We tested whether asking FreeHand to do more verification improved the final patch, using held-out tests to judge the result.

| Intervention | Observed outcome |
|---|---|
| Check one closely related case | Across 249 issues and three rounds, the extra instruction added 954 requests. It passed 369/747 versus 370/747 for the baseline. |
| Establish expected behavior from project evidence before writing a test | On 37 issues selected for mixed earlier outcomes, passes rose from 10 to 17. On 36 fresh issues both prompts solved exactly the same 15. |
| Give an independent reviewer a fresh session and permission to revise the patch | Across the pilot and replication, review added one verified fix for 1,378 extra model requests. The reviewer had no access to the hidden grade. |

The pilot gain did not replicate. The review experiment measured whether a second worker improved repair success. It did not measure other benefits of review, such as explaining risks to a maintainer.

## Variation across tasks and rounds

On eight Terminal-Bench 2.1 tasks, the winner changed between rounds. Bash-only Pi and FreeHand compact-both each finished at 13/16.

![FreeHand led Pi 8 to 6 in round one, then Pi led FreeHand 7 to 5 in round two.](plots/rounds.svg)

Pi cost **0.91¢** per solve versus **1.34¢** for FreeHand. Two long FreeHand runs accounted for much of the difference. On six harder terminal tasks the gap nearly disappeared, with costs between 3.51¢ and 3.69¢ per solve across three configurations: Bash-only Pi, FreeHand compact-both and stock FreeHand.

On a separate eight-issue SWE-bench sample with in-container testing, Pi cost less per attempt but solved 5/16 versus FreeHand's 7/16. That made **FreeHand cheaper per solve, 9.22¢ vs 11.22¢**. Repeating a task helps measure run-to-run variation. Testing more distinct tasks helps estimate how well a finding transfers.

## Public leaderboard analysis

We reanalyzed DeepSeek V4.1 Flash results from 21 harnesses, then tested the cost finding on four additional harnesses using the same tasks. The board runs two task suites, DeepSWE and Terminal-Bench 2.1. **Low effort cost less per solve in all 50 harness-suite comparisons.** The effect on pass rate depended on the suite.

| Suite | Low effort | High effort | Saving per solve at low effort |
|---|---:|---:|---:|
| DeepSWE | 4,826/8,100 | 4,991/8,100 | 18.0% |
| Terminal-Bench 2.1 | 4,832/6,525 | 4,825/6,525 | 26.5% |

Low effort lost 165 passes on DeepSWE and gained seven on Terminal-Bench. The harnesses shared tasks and sometimes used different providers across effort settings. The public prices and configurations also differ from our local setup. [Sources and exclusions](METHODS.md#public-leaderboard) · [Per-harness data](data/leaderboard.csv)

## Reproduce the numbers

From the repository root, run `python3 report.py` with Python 3.10 or later. It prints [the tables](RESULTS.md) and regenerates both SVG plots using only the standard library. No API key or network access is required.

The [data dictionary](data/README.md) explains every column. You can recompute the comparisons from the recorded outcomes.

## Full record

This page summarizes a selection of the work. The repository also holds the working record behind it.

| Path | Contents |
|---|---|
| [docs/](docs) | 87 study write-ups named `harness-*.md`, including studies this summary leaves out. The [tuning overview](docs/harness-tuning.md) links 26 of them. |
| [docs/harness-samples/](docs/harness-samples) | Per-study tables, manifests and plots cited by the write-ups |
| [benchmarks/harness/](benchmarks/harness) | Runners, graders, report scripts and their tests, with [reproduction notes](benchmarks/harness/README.md) |
| [freehand/](freehand/README.md) | Local FreeHand worker settings and patches |

Each study in this summary has a longer write-up.

| Study in this summary | Write-up |
|---|---|
| Harness comparison | [Four harnesses on historical repairs](docs/harness-four.md) |
| Five harnesses on 500 issues | [Five coding harnesses on 500 historical Python issues](docs/harness-deepseek-500.md), with its [plan](benchmarks/harness/ultra500/PLAN.md) |
| System prompt crossover | [Pi and FreeHand prompt crossover](docs/harness-prompt-crossover.md) |
| File tools | [SWE-bench slice](docs/harness-swebench-bench.md) and [standalone tasks](docs/harness-dsdig-review-bench.md) |
| Global instructions | [Startup context](docs/harness-startup.md) |
| Reasoning effort | [Pi and the public board](docs/harness-deepseek-effort.md), [FreeHand on 102 issues](docs/harness-repair-effort-transfer.md) |
| Extra neighboring check | [Neighbor instruction](docs/harness-neighbor.md) |
| Evidence and review | [Independent checks](docs/harness-evidence.md) |
| Terminal tasks | [Terminal-Bench 2.1](docs/harness-tbench-bench.md) |
| Eight-issue SWE-bench sample | [SWE-bench slice](docs/harness-swebench-bench.md) |
| Public leaderboard | [Effort savings across harnesses](docs/harness-deepseek-effort.md), [what four harnesses send the model](docs/harness-leaderboard-source.md) |

The write-ups and runners are working notes from a larger private workspace and are published as they were written. About 60 of their 1,500 relative links point to files outside this repository and do not resolve here. Most of those lead to the launcher in `skills/delegate`, which the runners import. The runners also need local container images, datasets and a provider key, so they do not run from a fresh clone. Raw transcripts and patches are not published.
