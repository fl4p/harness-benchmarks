# Do shorter FreeHand investigations reduce cost per solve?

22 December 2026 · DeepSeek V4.1 Flash 1214 Ultrafast on Fireworks · 20 issues · 100 scored attempts

**Keep compact-both unchanged for now.** Three prompt additions lowered mean spend per attempt by 10–12%, but each solved seven issues against the control's nine. The differences in solves came from just two issues. Both also failed in a previous run of the unchanged prompt, so this pilot cannot distinguish a prompt effect from run-to-run variation.

## Paired results

All five prompts ran once per issue. The cost of failed attempts is included. All 100 attempts had complete metering and grades. Total estimated spend was $6.82.

| Addition to compact-both | Solved | Requests per issue | Spend | Per attempt | Per solve | Change in mean spend per attempt, 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| None, fresh control | 9/20 | 24.75 | $1.4595 | $0.0730 | $0.1622 | Reference |
| Batch reads | 8/20 | 22.95 | $1.4776 | $0.0739 | $0.1847 | +1.2% [−24.9%, +31.8%] |
| Edit early | 7/20 | 22.60 | $1.2773 | $0.0639 | $0.1825 | −12.5% [−29.5%, +9.8%] |
| Check progress | 7/20 | 22.05 | $1.2998 | $0.0650 | $0.1857 | −10.9% [−28.5%, +7.2%] |
| Keep searches local | 7/20 | 20.15 | $1.3067 | $0.0653 | $0.1867 | −10.5% [−33.0%, +16.7%] |

Each interval includes no change. These exploratory intervals use 20,000 paired bootstrap resamples of issues within the four sampling groups, keeping all prompts together. They describe issue sampling and omit uncertainty from rerunning a given issue. There is no adjustment for multiple comparisons.

## What changed in the transcripts?

- **Batch reads.** Multiple Bash calls appeared in 142 of 439 tool-using turns (32%), up from 116 of 475 (24%). Total requests fell from 495 to 459. Fresh input and generated tokens both increased slightly. The larger calls offset the reduction in turns.
- **Edit early.** The median first apparent write moved from request 14.5 to 11. This is a command-pattern estimate, which can include scratch scripts.
- **Check progress.** Seven runs called Bash after turn 20. None used the requested checkpoint prefix. This measures a prompt reminder. An enforced runtime checkpoint remains untested.
- **Keep searches local.** Turns matching selected filesystem searches, package caches or Git history fell from 84 to 23. The classifier includes ordinary history lookups. It cannot determine whether a lookup was necessary.

All prompts solved the same seven issues and failed the same eleven. Only the fresh control passed Sphinx 8058. All four alternatives missed the regression test while retaining the five previously passing checks. On Django 13030, the control and batching variant changed the lookup implementation and passed all three regression checks. The other three changed the related descriptor implementation and missed all three checks.

The original first-pass compact-both run solved 8/20 on this subset. It missed both of the above issues and solved Matplotlib 25052, which all five fresh runs missed. This historical comparison is a check on repeatability. The table uses only the fresh control.

## Design

Sort the existing 500 issues by first-pass compact-both request count, breaking ties by issue ID. Use Python random seed 20261222 to sample five issues per quartile. Interleave quartiles, shuffle the selected issues, then permute prompt order independently within each issue. Run the five prompts in separate offline workspaces on the same historical commit. Keep the high effort setting, Bash tool, 900-second worker deadline, test restrictions and [grading protocol](../benchmarks/harness/ultra500/PLAN.md) unchanged. Use $0.375 per million uncached input tokens, $0.0075 per million cached tokens and $1.50 per million output tokens. Rates are study estimates.

The pilot ran alongside the larger benchmark, so elapsed times are unsuitable for comparing harnesses. Each attempt was checked against the expected prompt digest, route, task and grade. Archived transcripts reconciled to all request, tool and token totals. The pilot contributes no attempts to the larger study.

## Exact additions

Each variant appends only the indicated paragraph to the original compact-both template, whose SHA-256 digest is `8ac6b86f7951a2584682d5e9f04642b28bb426cb79befda7e165ecf436bede5c`.

### Batch reads

> Group independent file reads and searches in the same model turn using multiple Bash calls. Wait for results only when the next command depends on them.

### Edit early

> As soon as you have a plausible cause and a focused way to test it, try a small reversible source edit. Let the check guide your next step.

### Check progress

> After 20 model turns, take a progress checkpoint. Before further exploration, state the specific unresolved question that could change the fix in your next Bash call description, prefixed with "Checkpoint". If none remains, complete the edit and verification.

### Keep searches local

> Keep searches inside the checked-out project. Avoid speculative searches through package caches, other installations and Git history. Consult those only if concrete evidence makes them necessary for the fix.

## Issue-level results

Each cell gives the grade and estimated cost in cents. A pass requires the regression and preservation checks.

| Sampling quartile | Issue | Control | Batch | Early | Checkpoint | Local |
|---:|---|---:|---:|---:|---:|---:|
| 1 | `matplotlib__matplotlib-25052` | Fail 2.47¢ | Fail 2.99¢ | Fail 4.97¢ | Fail 4.79¢ | Fail 4.70¢ |
| 1 | `sympy__sympy-24455` | Pass 1.96¢ | Pass 2.39¢ | Pass 1.66¢ | Pass 1.52¢ | Pass 2.15¢ |
| 1 | `pytest-dev__pytest-8641` | Pass 0.58¢ | Pass 1.94¢ | Pass 1.55¢ | Pass 1.05¢ | Pass 0.81¢ |
| 1 | `django__django-11011` | Fail 1.07¢ | Fail 0.92¢ | Fail 4.66¢ | Fail 1.13¢ | Fail 0.86¢ |
| 1 | `pydata__xarray-6394` | Pass 2.66¢ | Pass 1.46¢ | Pass 1.82¢ | Pass 1.23¢ | Pass 1.74¢ |
| 2 | `django__django-11039` | Pass 0.59¢ | Pass 1.02¢ | Pass 0.54¢ | Pass 0.49¢ | Pass 1.35¢ |
| 2 | `django__django-13066` | Pass 5.81¢ | Pass 6.02¢ | Pass 2.67¢ | Pass 2.77¢ | Pass 8.08¢ |
| 2 | `pydata__xarray-6889` | Pass 6.92¢ | Pass 8.47¢ | Pass 9.15¢ | Pass 10.64¢ | Pass 7.13¢ |
| 2 | `sphinx-doc__sphinx-8362` | Fail 6.35¢ | Fail 2.60¢ | Fail 3.68¢ | Fail 2.91¢ | Fail 4.70¢ |
| 2 | `sphinx-doc__sphinx-8058` | Pass 4.73¢ | Fail 1.71¢ | Fail 2.09¢ | Fail 2.78¢ | Fail 2.83¢ |
| 3 | `django__django-11539` | Fail 8.06¢ | Fail 7.84¢ | Fail 9.55¢ | Fail 2.32¢ | Fail 15.98¢ |
| 3 | `pytest-dev__pytest-5559` | Fail 2.82¢ | Fail 7.30¢ | Fail 1.77¢ | Fail 1.47¢ | Fail 2.70¢ |
| 3 | `django__django-13030` | Pass 8.85¢ | Pass 9.00¢ | Fail 8.11¢ | Fail 2.43¢ | Fail 7.61¢ |
| 3 | `astropy__astropy-14991` | Fail 6.76¢ | Fail 10.44¢ | Fail 5.75¢ | Fail 7.11¢ | Fail 10.34¢ |
| 3 | `django__django-13077` | Fail 15.66¢ | Fail 6.32¢ | Fail 5.11¢ | Fail 10.46¢ | Fail 3.43¢ |
| 4 | `django__django-8119` | Fail 18.61¢ | Fail 13.51¢ | Fail 14.90¢ | Fail 17.59¢ | Fail 12.40¢ |
| 4 | `mwaskom__seaborn-3217` | Pass 6.58¢ | Pass 4.98¢ | Pass 13.72¢ | Pass 12.71¢ | Pass 3.12¢ |
| 4 | `django__django-13218` | Fail 20.99¢ | Fail 28.55¢ | Fail 17.00¢ | Fail 26.06¢ | Fail 11.88¢ |
| 4 | `pytest-dev__pytest-6368` | Fail 10.30¢ | Fail 23.35¢ | Fail 11.38¢ | Fail 12.73¢ | Fail 16.87¢ |
| 4 | `pytest-dev__pytest-10343` | Fail 14.17¢ | Fail 6.95¢ | Fail 7.64¢ | Fail 7.79¢ | Fail 12.00¢ |
