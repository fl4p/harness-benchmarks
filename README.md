# How much does Bash-only Pi cost per fix?

**2.07 US cents per verified fix** on 36 historical Python bugs, including the cost of failed attempts. Pi, FreeHand and OpenHands each passed 86 of 108 attempts. Pi spent the least in all three rounds.

![Cost per verified fix in US cents. Pi 2.07, DeepSeek Harness 2.50, FreeHand 2.55, OpenHands 2.77.](plots/cost.svg)

All four used **DeepSeek V4.1 Flash 1214** on Fireworks Standard at high effort, with 900 seconds per attempt. Each harness saw each issue three times. The numbers below come from [432 local attempts](data/local.csv) with all 9,122 model requests metered.

| Harness | Verified | Pass rate (95% interval) | Model requests | Estimated spend | Cost per solve |
|---|---:|---:|---:|---:|---:|
| Pi, Bash only | 86/108 | 79.6% (66.7–91.7%) | 2,018 | $1.777 | **2.07¢** |
| DeepSeek Harness | 83/108 | 76.9% (63.9–88.9%) | 2,227 | $2.076 | 2.50¢ |
| FreeHand, compact-both | 86/108 | 79.6% (66.7–90.7%) | 2,475 | $2.192 | 2.55¢ |
| OpenHands SDK | 86/108 | 79.6% (66.7–91.7%) | 2,402 | $2.381 | 2.77¢ |

Pi cost **18.9% less per solve than FreeHand** and **25.4% less than OpenHands**. It used fewer requests, fewer uncached input tokens and fewer output tokens than any of the other three. The success counts give little reason to pick a winner on correctness. Five issues defeated every harness in every round.

These are selected, locally graded SWE-bench Verified issues. The intervals resample whole issues with their repetitions and all four harnesses together. [Methods and configuration](METHODS.md) · [All tables and paired cost intervals](RESULTS.md) · [Data](data/) · [Analysis](report.py)

## What “minimal Pi” means here

Pi kept its native system prompt. The model had one tool, Bash, inside an isolated offline checkout. It could read, edit and test using shell commands. Each attempt started fresh, with no skills, extensions, project instructions, MCP servers or subagents. [The exact Pi options](METHODS.md#pi-configuration) are included for anyone setting up a second baseline alongside stock Pi.

**We didn't run stock Pi against minimal Pi on those 36 issues.** We did run two smaller comparisons.

- On six SWE-bench issues run three times, Bash-only Pi passed **9/18** and four-tool Pi passed **6/18**. Seven of the Pi attempts timed out and six lack cost records, so we left out the cost comparison.
- On six standalone Python tasks run twice, both Pi configurations passed 12/12. Enabling read, edit and write alongside Bash raised estimated spend from $0.0441 to $0.0562 (+27%). Those tasks were too easy to measure any benefit to correctness.

## How much does the prompt matter?

We swapped Pi's prompt and FreeHand's compact-both prompt across both runtimes, keeping the Bash tool definition and task text fixed. On the same 36 issues, with new model calls, **Pi's prompt reduced requests in both runtimes**.

| Runtime | Pi prompt | FreeHand prompt |
|---|---:|---:|
| Pi | 2,058 requests · 85/108 passed | 2,358 requests · 82/108 passed |
| FreeHand | 2,043 requests · 86/108 passed | 2,348 requests · 84/108 passed |

That's 12.9% fewer requests overall. In FreeHand, the Pi prompt cut cost per solve by 8.9%. The first comparison also varied tool definitions and runtime settings, so the prompt alone can't explain the entire gap.

## How easily can a small benchmark flip?

![FreeHand led Pi 8 to 6 in round one, then Pi led FreeHand 7 to 5 in round two.](plots/rounds.svg)

On these eight Terminal-Bench 2.1 tasks, Pi cost **0.91¢** per solve versus **1.34¢** for FreeHand. Two long FreeHand runs accounted for much of the difference. On six harder terminal tasks the gap nearly disappeared, with costs between 3.51¢ and 3.69¢ per solve across three configurations.

**A counterexample** came from a separate eight-issue SWE-bench sample with in-container testing. Pi cost less per attempt but solved 5/16 versus FreeHand's 7/16. That made FreeHand cheaper per solve, **9.22¢ vs 11.22¢**. Task selection matters even when the model stays fixed.

For a ten-task challenge, I'd keep both stock and Bash-only Pi, run the same tasks repeatedly in varying order, and publish per-task outcomes. Five repeats give a better view of run-to-run variation. They still cover only ten distinct tasks. Charge failed runs to the total and show an interval for the paired cost difference as well as pass rates.

## What else changed the economics?

| Experiment | What happened |
|---|---|
| Lower reasoning effort | Minimal Pi passed 33/60 at both efforts. Low cost 23.1% less per solve on the 59 fully priced pairs. On a different FreeHand sample, low saved 32.1% but passed 264/306 versus 273/306. |
| Shorter instructions | Replaying three sets of global instructions in Pi on eight small tasks saved 31.9% overall. Both versions passed 48/48. The Pi-specific guide alone saved 16.7%. |
| Extra behavioral check | Across 249 issues and three rounds, asking FreeHand to check one more related case added 954 requests. It passed 369/747 versus 370/747. |
| Evidence before writing tests | A prompt change went from 10/37 to 17/37 on a deliberately difficult pilot. On 36 fresh issues both prompts solved exactly the same 15. |
| Independent review | A second worker allowed to edit the patch added one verified fix across those 73 issues for 1,378 extra requests. This measures the effect of automatic review on repair success. |

### Across 25 public harnesses

Separately, we reanalyzed **29,250 scored attempts** from two releases of the public Harness Leaderboard. Low effort cost less per solve in all 50 harness–suite comparisons. It also lost 165 passes on DeepSWE and gained seven on Terminal-Bench. Provider differences and excluded runs complicate comparisons between harnesses. [Sources, exclusions and scope](METHODS.md#public-leaderboard) · [Per-harness data](data/leaderboard.csv)

## Reproduce the numbers

From the repository root, run `python3 report.py` with Python 3.10 or later. It prints [the tables](RESULTS.md) and regenerates both SVG plots using only the standard library. No API key or network access is required.

This release contains measurements and the analysis. It omits the original execution environment, patches, transcripts and private task content. You can recompute the comparisons from the recorded outcomes. Rerunning the agents or independently grading their patches requires additional materials.
