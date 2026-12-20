# What the harness sends on the first turn

Measured on 16 December 2026 in the shared `vibe` checkout, after the Bash cleanup. The global instructions are now shorter on the Mac, Havan and RPi. Only the Mac was benchmarked.

**Keep the shorter guides.** Across eight small Python tasks, estimated model cost fell 31.9% in a controlled replay. The speed estimate was less reliable. The main direct benefit is for parent agents. Isolated workers and reviewers already skip the global files.

## What changed

Claude now reads web and browser guidance from `~/.claude/web-search.md` before using the web. Pi and Claude load their own `subagents.md` and `offload.md` for background work, delegation details and heavy workloads. Each harness has a separate `guard-review.md` for the written checklist before landing checks, validators or caches. The brief instructions still say when to read each file. The delegation defaults, Bash rule, KB stanza, project files and memory settings stayed in place. The Claude private include still loads locally. A credential literal was removed from the guidance.

The backup and peer sync lists include all eight new files in agent-config commit `047688b8`. Checksums matched for the eight references and three parent files on both peers. This verifies file delivery. Other existing peer dependency gaps remain.

## Measured client payloads

| Client | Global file, before → after | Prefix, before → after | Separate schemas, after | After user text | Full overhead, before → after |
|---|---:|---:|---:|---:|---:|
| Claude Code | 5,695 → 1,728 | 18,825 → 14,858 | 7,069 | 5,349 | 24,174 → 20,207 |
| Pi | 4,378 → 2,807 | 16,640 → 15,069 | 7,525 | 0 | 16,640 → 15,069 |
| Codex CLI | 1,383 → 1,148 | 16,523 → 16,237 | embedded | 0 | 16,523 → 16,237 |
| Stock FreeHand | — | 720 → 720 | 360 | 1 | 721 → 721 |
| Compact FreeHand worker, docs | — | 694 → 694 | 462 | 1 | 695 → 695 |
| Minimal Pi reviewer, offline | — | 558 → 558 | 117 | 0 | 558 → 558 |

These are **normalized token counts of captured request content** using tiktoken 0.14.0 `o200k_base`. No provider billing or inferred server-side chat template is included. Prefix counts text before a unique user marker, plus the compact JSON of separate tool schemas in client order. Text blocks are joined with newlines. Role wrappers, cache controls and other transport metadata are excluded. Full overhead adds text after the marker. The probe does not keep bodies, credentials or message text. [Before counts](harness-samples/startup/before.jsonl) and [after counts](harness-samples/startup/after.jsonl) include the component sizes.

* The normal CLI profiles include tools, skill listings, instructions and any memory the client inserted in this checkout. `memory_marker` and `skills` detect labels, not proof of recall. Disk guide sizes are independent reference counts. Claude expands its private include so the source file is not a verbatim substring. Its trailing block includes a skills listing. Counting only the prefix would miss 5,349 tokens.
* Codex supplied tool descriptions inline, including command execution and patching. The probe used the local model catalog and a loopback Responses provider. Small dynamic differences are real. Its intermediate follow-up measured 16,285 tokens, so attribute about 235 saved tokens to the file. Stock FreeHand varied by a few tokens with generated paths.
* Capture used Codex CLI 0.177.4, Claude Code 2.1.329 default profile, Pi 1.10.0 and FreeHand 0.1.3. Pi was sampled at its provider request hook. All other clients sent requests to a local sink. macOS restricted outbound connections to the sink. The Claude probe isolated its message inbox because the sandbox prevents the background watcher from detecting print mode via `ps`. FreeHand used fresh session storage with the installed Sonnet model. The two delegation rows use the actual launcher client setup before any assignment or selected memory. No live provider saw these captures.

## Tool definitions by client

[All 37 Pi tools and 17 other client definitions](harness-samples/startup/tools.csv) were counted individually from fresh local requests on 16 December. Each definition includes the name, description, parameter schema and any wrapper. Nested descriptions are included in the schema. Individual counts can differ from the array total by a few tokens due to JSON separators and token boundaries.

| Pi tool | Definition tokens | Calls | Sessions using it (of 143) |
|---|---:|---:|---:|
| intercom | 1,001 | 13 | 8 |
| subagent | 738 | 643 | 45 |
| mcp | 647 | 68 | 9 |
| memory_save | 341 | 52 | 16 |
| fetch_content | 337 | 72 | 21 |
| plan_question | 336 | 27 | 11 |
| web_search | 275 | 11 | 9 |
| mcpScript | 271 | 0 | 0 |
| bash, read, edit and write combined | 660 | 17,747 | 140 |

Of 379 top-level Mac Pi logs named for November or December through 16 December, 143 had tool calls, no parent session and no calls from the faux provider. Counted 19,483 assistant tool call blocks, including failures and 30 historical google_search calls absent from this profile. Child artifacts were excluded. Calls measure attempted use. Older sessions may have had different tools available. One session contributed 1,846 calls, so also consider session reach. The four core tools covered 91.1% of calls, but only 69 sessions used them exclusively.

**Try shortening the examples in pi-intercom and pi-mcp-adapter first.** In an offline copy, removing just the two Usage blocks while retaining MCP mode precedence, all argument schemas and every tool reduced 7,525 to 6,963 tokens. That saves 562 tokens before any calls. Verify target selection, handover, MCP search and invocation before adopting. Keep the subagent authorization and failure rules.

**Temporary Pi probes** used the existing hide-tools and prompt-compact extensions. The default profile already excluded ten memory maintenance tools and six LSP tools. Adding the eight names with zero calls (lsp_symbols, ast_search, code_rewrite, mcpScript, agy_memory_status, agy_memory_search, agy_memory_read and generate_image) reduced tool schemas to 6,449 and the total prefix from 15,069 to 13,918. These tools became unavailable. Setting only PI_PROMPT_COMPACT=1 saved 181 text tokens and left all schemas intact. Combining both yielded 13,737 tokens. No persistent settings changed. These probes measure context size only.

**Stale tool references** already exist. The memory_save guidelines mention hidden memory_list and code_rewrite suggests hidden lsp_rename. Hiding mcpScript also leaves mcp pointing to it. Prefer fixing references and testing on-demand discovery over globally disabling more tools. Built-in tool search is excluded in this Pi configuration.

Claude’s largest definitions were Workflow (1,263), Agent (1,137), ScheduleWakeup (1,125) and Bash (980). The compact FreeHand worker spent 357 tokens on Bash, 58 on web_fetch and 48 on web_search. The required Bash label was previously tested in [72 paired repairs](harness-bash-schema.md). Minimal Pi spent 116 tokens on Bash. Codex exposes inline tool instructions in this capture, so the CSV does not assign individual costs to its tools.

## Matched repairs

The paid comparison ran **one client and one model** to isolate the instruction text. Each sanitized global guide was appended to minimal Pi with Bash only, using Fireworks DeepSeek 1214 Standard high. The guide snapshots excluded Claude’s private include and the embedded credential. No actual user memory, tool catalogs or private prompt captures were replayed. Each case got a fresh repository and a network-disabled Bash tool. The eight Python repairs covered intervals, URL queries, sliding maxima, deduplication, durations, ranking, binary search and recursive merging. Each had one public example. No task required any of the extracted workflows.

Pairs ran consecutively in three concurrent queues. Each guide had four baseline-first pairs and four lean-first pairs, then the second pass reversed the task list and every pair. Time includes launcher setup, model requests and tools, excludes grading and is summed across trials. Price estimates use the existing Standard assumptions of $0.15 fresh input, $0.003 cached input and $0.60 output per million, including reasoning. These are estimates from provider usage. Cache state was uncontrolled.

| Guide replayed in Pi | Mean first input, before → after | Passed | Bash calls | Total seconds | Estimated USD | Cost change |
|---|---:|---:|---:|---:|---:|---:|
| Claude | 6,837 → 2,775 | 16 → 16 | 44 → 38 | 193.9 → 166.1 | 0.05433 → 0.02626 | −51.7% |
| Pi | 5,479 → 3,871 | 16 → 16 | 37 → 36 | 171.0 → 158.3 | 0.04100 → 0.03415 | −16.7% |
| Codex | 2,426 → 2,187 | 16 → 16 | 39 → 38 | 170.6 → 158.3 | 0.02757 → 0.02325 | −15.7% |
| All | 4,914 → 2,944 | 48 → 48 | 120 → 112 | 535.5 → 482.7 | 0.12290 → 0.08366 | −31.9% |

Fireworks counted the entire first request, including the task. Over all turns, total input fell from 913,863 to 533,881 tokens, cached input from 213,814 to 78,902 and output from 28,748 to 25,297. Uncached input fell from 700,049 to 454,979. The savings held even though cache reuse fell. There were no Pi retry events. Every submission passed the revised grader with one public and at least six hidden examples per case (62 hidden examples across eight cases).

Cost fell 35.6% in the first pass and 28.4% in reverse. Summed elapsed time fell 16.3% and 3.5%, respectively. Across both passes, median time per draft went from 9.94 to 9.38 seconds. The Claude guide accounted for about 72% of the total dollar reduction. This is a text comparison on one model. It does not predict the savings on native Opus or Astra or establish that a specific harness runs faster.

For each metric, sum the paired differences for each of the **eight distinct tasks**, then enumerate all 256 sign assignments to those eight totals. Pooled cost was lower on all eight tasks (two-sided p = 0.0078), elapsed time on six (−9.9% overall, p = 0.195). Estimated cost p-values for the individual guides were 0.016 for Claude, 0.133 for Pi and 0.313 for Codex. These are exploratory, unadjusted comparisons. Repetitions and three versions of the guidance do not create 48 independent tasks. With every solution passing, the test has little power to reveal a quality tradeoff.

## Verification and limitations

The grading review reproduced three issues. The initial checker rejected a valid in-place ranking implementation, lacked non-ASCII and object-identity checks, and workers resolving `python3` through the sandbox got Python 3.9.6 while grading used 3.14. The final grader enforces immutability only where requested, checks object identity and includes five more duration cases. Both rounds used the same original command environment. The runner now pins 3.14 in new briefs by default. These tasks use portable stdlib operations. Correctness is limited to this small test set and does not establish that agents will follow every on-demand rule.

The check fails on all eight starters, a Unicode-permissive duration parser and an event deduplicator returning input objects. It accepts known correct outputs and in-place ranking. Missing tests raise, malformed submissions fail and missing or inconsistent measurements stop the report. Bad or absent marker data stops capture. No grading cache is used. Raw solution hashes are checked on regrade. The report checks paired order, model, task and guide hashes, metering and estimates. Git records the grader and cases. Tests cover missing and duplicate trials, wrong models, unmetered usage, impossible cache counts and nonfinite durations. The median of three eight-case passes was 68.64 ms per grade before and 68.70 ms after. Grading occurs outside trial timing.

## Reproduce

From the repository root on the configured Mac, the first two commands are local measurements and reporting. The two runner commands make paid requests and require fresh output directories. They use the six reviewed snapshots retained privately under `~/.local/state/startup-guides-20261216/`. [SHA-256 digests](../benchmarks/harness/startup_guides.json) identify them. The repository alone cannot reconstruct private instructions.

```bash
uv run --no-project --with tiktoken==0.14.0 --with pyyaml python -B benchmarks/harness/startup_capture.py
python3 -B benchmarks/harness/startup_report.py docs/harness-samples/startup/{forward,reverse}.csv
python3 -B benchmarks/harness/startup_run.py --recorded-brief /private/tmp/startup-forward
python3 -B benchmarks/harness/startup_run.py --recorded-brief --reverse /private/tmp/startup-reverse
python3 -B benchmarks/harness/startup_report.py --regrade /private/tmp/startup-{forward,reverse}/runs.csv
```

[Capture code](../benchmarks/harness/startup_capture.py) · [Repair tasks](../benchmarks/harness/startup_cases.py) · [Runner](../benchmarks/harness/startup_run.py) · [First pass](harness-samples/startup/forward.csv) · [Reversed pass](harness-samples/startup/reverse.csv)
