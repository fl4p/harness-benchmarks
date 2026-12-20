# Short worker instructions worth testing

16 December 2026 · [Harness tuning](harness-tuning.md) · [Trial results](harness-samples/paired-results.csv) · [Shell observations](harness-samples/instruction-observations.csv)

**My first experiment would be a direct read when the task names a file.** The current [search guidance](../benchmarks/harness/search.md) focuses on large searches. The most common wasted operation on these tiny tasks happened before search began. The [subsequent interleaved experiment](freehand-search.md) tested the first prompt. The other prompts remain proposals.

## 1. Read the named file first

> When source and test paths are known, read the relevant parts together. Skip the directory listing. If paths are unknown, start with one scoped file listing.

**Try first on DeepSeek 1214 Ultrafast in FreeHand.** In 21 of 30 baseline attempts across the ten localized fixes and feature additions, a failing `ls -la` prevented an intended `cat` from running. All 21 issued a new tool call to read the files. Trial 015 attempted to list the directory and then read the interval utility and test. Trial 027 did the same for the template renderer. These reads needed no discovery.

The [offline sandbox](../benchmarks/harness/run.py) allows access to the working directory but restricts its parent. Listing with `-a` triggered `ls: ..: Operation not permitted` on the first tool call in 89/90 DeepSeek and 45/90 Astra baseline FreeHand attempts. The command could list the useful files and still exit nonzero. When followed by `&&`, that exit prevented the read. Trial 002 printed the same warning but still read the test because its commands ran independently. No Pi baseline tool result contained that warning.

**The bounded-search comparison also reflects shell behavior.** With the search text, 11/30 named-file DeepSeek attempts still lost the read, plus one other attempt on a debugging task. Across the 90 attempts per condition, interrupted reads fell from 21 to 12 and total tool calls fell from 326 to 309. Both conditions recorded 94 parent-directory warnings across all calls. Astra's first-call warnings fell from 45 to zero while total calls rose from 234 to 245. The blocks ran at different times. These counts cannot isolate how much of the change came from search quality.

The follow-up verified that allowing metadata access to the immediate parent eliminates the failure while sibling reads stay denied. It retested both instruction variants under the revised policy. Keep errors visible and preserve test exit status.

**Measure** first-call failures, model requests and verified cost on tasks with named files. Check that the same prompt preserves bug localization when filenames are absent. Pi can batch several tool calls into one request, so fewer tools may have little effect on latency.

## 2. Run focused checks from the project root

> For small Python checks, run the supplied test and a focused regression probe from the project root. Use Python on stdin for the probe. Expand coverage when behavior is uncertain or a check fails.

Five baseline DeepSeek FreeHand workers ran a Python file from `.tmp/` that failed to import the module under test. Orders 036, 105, 162, 361 and 416 show the failure. Trial 361 recovered with `PYTHONPATH=.`. Python on stdin from the working directory avoids this particular script-path problem. Apply this suggestion to flat Python projects. Follow the documented test runner for installed packages and projects using a source directory.

**Measure** import failures and tokens spent on self-written tests. The 15 feature attempts accounted for 88,897 of 193,147 DeepSeek FreeHand output tokens, including 60,664 reasoning tokens. That concentration identifies a place to investigate. The traces cannot attribute those reasoning tokens to the import failures or establish that less testing is safe. Require the supplied checks and independently graded boundary cases.

## 3. Shorten routine completion messages

> On success, report the change and verification in one line. Include any unresolved issue or unrun check. Follow the requested output format.

**Try on Astra first.** Across 90 baseline FreeHand runs, the last response used 6,747 non-reasoning output tokens out of 40,120 total output tokens on Astra (16.8%). DeepSeek used 8,463 out of 193,147 (4.4%). These shares are upper bounds on what changing only the final message could save. The common instructions already ask for a brief summary. A longer standing prompt can cost more than it saves, especially when [repeated instructions remain uncached](harness-cache-audit.md).

**Measure** total cost including instruction tokens and the fraction of reports that correctly name the verification and disclose failures. Keep diagnosis and user-requested explanations out of this trial.

## How to decide

Start with the first prompt alone. Use a fresh matched control alongside each candidate. Keep model, effort, sandbox, search policy and tool list fixed. Randomize order within each task and repeat three times. Include named-file tasks and a separate group requiring discovery in a real codebase. Retain every failed attempt in total cost and elapsed time. Report paired per-task changes in requests, tools, fresh input, reads and output, plus total spend divided by verified passes.

A candidate that saves calls but increases verified cost needs a separate latency benefit to justify it. Inspect any new hidden-test failure before adoption. Treat ten named-file tasks as a pilot and confirm positive results on fresh tasks before making a global change. Avoid hard caps on tool calls or tests. They can reward early termination.

## Evidence

The [observation table](harness-samples/instruction-observations.csv) contains counts without prompts or tool output. Join by `order` to the corresponding benchmark CSV. Baseline orders are 1–450 and the later FreeHand search orders are 451–630. Only FreeHand appears in this table.

For each stored session, I matched tool calls to journal results and their saved output, excluding the echoed command. The first-call columns flag the literal parent-directory warning, a nonzero exit, and a failed listing chained to a Python file read. I inspected the retries for all 33 interrupted reads. A nonzero exit alone can be useful, for example when reproducing a failing test. The import column counts output containing both `ModuleNotFoundError` and a traceback through `/work/.tmp/`. The final response count subtracts reported reasoning from the final request's output. The original totals already include that reasoning.
