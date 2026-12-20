# What Vibe, OpenHands, fx and DeepSeek Harness put in front of the model

18 December 2026 · [Local harness research](harness-tuning.md) · [Leaderboard](https://huggingface.co/spaces/harness-hub/harness-leaderboard)

**Test OpenHands SDK and DeepSeek Harness on the same repairs.** On DeepSeek at high effort they scored within 0.13 percentage points overall, but DeepSeek Harness solved more DeepSWE attempts and OpenHands solved more Terminal-Bench attempts. Pi had the lowest cost per scored trial of these five.

## Which view the screenshot shows

Sorting the [board data](https://harness-hub-harness-leaderboard.hf.space/page-data/772141419226e8422ada.json) by cost per trial reproduced the screenshot's full 21-harness order with all models, all efforts and both benchmarks selected. The numbers below come from the data file. Each row covers 4,095 scored attempts overall and 585 in the DeepSeek column group.

| Board version | All USD/trial | All score | DeepSeek high USD/trial | DeepSeek high score (95% CI) | DeepSeek high USD/solve | Excluded infra trials on DeepSeek high |
|---|---:|---:|---:|---:|---:|---:|
| Mistral Vibe 3.1.2 | 0.08029 | 41.38% | 0.07001 | 65.30% (58.77–71.83) | 0.1084 | 34 |
| OpenHands SDK 1.62.0 | 0.08076 | 49.09% | 0.07512 | 71.41% (65.19–77.63) | 0.1062 | 5 |
| Vercel Labs fx 0.0.16 | 0.08087 | 42.96% | 0.07984 | 67.14% (60.72–73.56) | 0.1204 | 77 |
| Pi 1.2.0 | 0.10880 | 50.37% | 0.06592 | 68.38% (61.96–74.80) | 0.09713 | 344 |
| DeepSeek Harness 0.2.2-rc.1 | 0.12380 | 51.69% | 0.08268 | 71.54% (65.27–77.82) | 0.11600 | 53 |

### Where the two closest scores diverge

The [same snapshot](https://harness-hub-harness-leaderboard.hf.space/page-data/772141419226e8422ada.json) gives these results under DeepSeek-V4.1-Flash at high effort. Counts are successful attempts, with three attempts per task. The board places both harnesses in its leading score group. Its paired comparisons are against the group leader, so this alone does not establish a difference between them.

| Harness | DeepSWE passes | USD/solve | Terminal-Bench 2.1 passes | USD/solve |
|---|---:|---:|---:|---:|
| DeepSeek Harness | 224/324 | 0.1800 | 193/261 | 0.04167 |
| OpenHands SDK | 212/324 | 0.1701 | 202/261 | 0.03903 |
| Pi | 206/324 | 0.1608 | 191/261 | 0.02847 |

The [method](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/README.md#L39-L48) averages scores across DeepSWE and Terminal-Bench 2.1. The board weights models and efforts equally within their respective averages. Values above use its published cost fields. Infrastructure retries are excluded from scored comparisons, so budget separately for them. The intervals describe individual scores. A paired test would be needed to establish an advantage.

DeepSeek here is DeepSeek-V4.1-Flash. The board's provider mix, pricing and [four-tool Pi](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/docs/harness-settings.md#L324) differ from our [Fireworks 1214 and Bash-only Pi setup](harness-tbench-bench.md). Our local metric charges failed attempts against verified successes. Avoid comparing the dollar figures directly.

## Mistral Vibe

The [CLI prompt](https://github.com/mistralai/mistral-vibe/blob/b20313e01d6926d4191da89c32d5da11e3a0a060/harness/runtimes/python/python/mistralai_vibe_local_harness/vibe/_system_instructions.py#L77-L122) separates first read and edit into different turns. It asks for full reads of named files, callers, tests and repository instructions, plus examples of API use. It asks the model to verify execution and acceptance criteria. After two failed attempts in one region the model should change strategy or ask for help. The [runtime](https://github.com/mistralai/mistral-vibe/blob/b20313e01d6926d4191da89c32d5da11e3a0a060/vibe/app_server/_runtime.py#L363-L407) assembles the prompt with shell and project context.

The [headless board configuration](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/docs/harness-settings.md#L336) exposes ten tools. They are bash, read_file, write_file, edit, todo, run_typescript, search_tool_functions, wait, skill and unified_harness_scratchpad. TypeScript can orchestrate background processes and subagents through tool calls. Shell calls default to 120 seconds and cap at 300. The board allows up to 1,000 model calls per turn.

The [large-output policy](https://github.com/mistralai/mistral-vibe/blob/b20313e01d6926d4191da89c32d5da11e3a0a060/vibe/app_server/_runtime.py#L2089-L2093) uses [4,000 estimated tokens and a 2,000-token visible allowance](https://github.com/mistralai/mistral-vibe/blob/b20313e01d6926d4191da89c32d5da11e3a0a060/vibe/app_server/_runtime.py#L180-L181). This operates on individual results long before [history summarization](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/docs/harness-settings.md#L84) at 256,000 input tokens on DeepSeek. The tradeoff worth measuring is repeated input saved versus extra retrieval calls and missed evidence.

## OpenHands SDK

The [section builder](https://github.com/OpenHands/software-agent-sdk/blob/504a88cab0fb48ee5226238ad7b8f1d865fa84a8/openhands-sdk/openhands/sdk/context/prompts/presets.py#L84-L104) combines static instructions and conditional sections. The [efficiency guidance](https://github.com/OpenHands/software-agent-sdk/blob/504a88cab0fb48ee5226238ad7b8f1d865fa84a8/openhands-sdk/openhands/sdk/context/prompts/sections/static.py#L179-L190) favors batching shell operations and filtering searches. The [repair workflow](https://github.com/OpenHands/software-agent-sdk/blob/504a88cab0fb48ee5226238ad7b8f1d865fa84a8/openhands-sdk/openhands/sdk/context/prompts/sections/static.py#L246-L265) asks for a regression test before a bug fix, a focused implementation and edge-case verification.

The [board runner](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/hlb/data/openhands_run.py#L50-L88) uses raw settings and enables replay of previous reasoning. Its [five tools](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/docs/harness-settings.md#L341) are terminal, file_editor, task_tracker, finish and switch_llm. No alternate profile, browser, project skills, user memory or subagents are configured. Shell batching can coexist with sequential tool execution.

Default limits are [30,000 characters for command output](https://github.com/OpenHands/software-agent-sdk/blob/504a88cab0fb48ee5226238ad7b8f1d865fa84a8/openhands-tools/openhands/tools/terminal/constants.py#L18) and [16,000 for editor responses](https://github.com/OpenHands/software-agent-sdk/blob/504a88cab0fb48ee5226238ad7b8f1d865fa84a8/openhands-tools/openhands/tools/file_editor/utils/constants.py#L1). The [settings-built summarizer](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/docs/harness-settings.md#L89) keeps the first two events and triggers beyond 240 model-visible events or the input window. The loop allows 500 iterations. Reasoning replay and summary calls both matter when comparing cached and uncached input.

## Vercel Labs fx

The [base prompt](https://github.com/vercel-labs/fx/blob/481104fdbc247aab4e987e875402dc735e82642e/src/builtins/system_prompt.md#L11-L53) asks for local evidence, diagnosis before retrying and focused verification. It broadens verification for shared changes, failed checks or explicit requests. The [runtime](https://github.com/vercel-labs/fx/blob/481104fdbc247aab4e987e875402dc735e82642e/src/builtins/context.zig#L3501-L3536) adds project context and instructions for unattended operation.

The [14 initial tools](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/docs/harness-settings.md#L333) cover shell, read_file, write_file, edit_file, glob_files, grep_files, web_fetch, subagent, skill, install_skill, capability_search, mcp_select_tool, ask_user_question and read_tool_result. The custom connection omits gateway search. [Consecutive eligible reads](https://github.com/vercel-labs/fx/blob/481104fdbc247aab4e987e875402dc735e82642e/src/core/agent/runtime/parallel_execution.zig#L19-L42) can run together. Shell and edits fall outside this group.

[File reads](https://github.com/vercel-labs/fx/blob/481104fdbc247aab4e987e875402dc735e82642e/src/core/tooling/tool_dispatch.zig#L50-L53) default to 400 lines, 50 KiB and 2,000 bytes per line. [Tool results](https://github.com/vercel-labs/fx/blob/481104fdbc247aab4e987e875402dc735e82642e/src/core/tooling/tool_result_limits.zig#L7) default to 64 KiB. The [adapter](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/docs/harness-settings.md#L646-L657) leaves the step count uncapped. Compaction starts at 80% of the usable window.

## DeepSeek Harness 0.2.2-rc.1

**Prompt assembly.** The [headless profile](https://unpkg.com/@deepseek-ai/dsh-headless@0.2.2-rc.1/cordis.patch.yml) adds a one-line coding persona naming the active model. The [prompt registry](https://unpkg.com/@deepseek-ai/dsh-system-prompt@0.2.2-rc.1/lib/index.js) (lines 230–243 and 358–411) combines harness identity, ordered plugin instructions, current context and tool declarations. Some of the most specific guidance comes from the tools themselves. [Bash](https://unpkg.com/@deepseek-ai/dsh-tool-bash@0.2.2-rc.1/lib/index.js) (379) asks for exit-code checks. [File tools](https://unpkg.com/@deepseek-ai/dsh-tool-fs@0.2.2-rc.1/lib/index.js) (546, 1456) ask for a read before editing unless the agent just created or edited the file. The [base configuration](https://unpkg.com/@deepseek-ai/dsh-base@0.2.2-rc.1/cordis.patch.yml) (292–310) disables the separate file-observation enforcement plugin and apply_patch. Repository instructions have a 64 KiB budget.

**Tool surface.** The [board adapter](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/hlb/harbor_ext/agents.py#L741-L750) uses the pi-ai provider plugin with Chat Completions, sends system-role instructions and retains web fetching while disabling DeepSeek search. Its [23 tools](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/docs/harness-settings.md#L331) break down as follows.

| Function | Tools |
|---|---|
| Shell, files and retrieval | bash, read, write, edit, glob, grep, read_image, web_fetch, working_directory |
| Coordination | subagent, subagent_fork, send_message, list_agents, interrupt_agent, workflow |
| Jobs | job_list, job_output, job_kill |
| Task state and skills | todo_write, skill, create_goal, get_goal, update_goal |

**Loop and recovery.** The [agent loop](https://unpkg.com/@deepseek-ai/dsh-agent-loop@0.2.2-rc.1/lib/index.js) (920–976, 1309) allows up to ten parallel-safe calls per step. A reply with no tool calls completes the turn. The [repeat detector](https://unpkg.com/@deepseek-ai/dsh-repeat-tool-reminder@0.2.2-rc.1/lib/index.js) (2219–2263) tracks the tool name and normalized arguments per agent, including denied attempts. It adds advice after 3, 5 and 8 consecutive identical calls. Later reminders include the tool and arguments. These reminders leave the next action to the model. Repeated polling can legitimately produce different results with identical arguments, so measure that separately.

**Three stages of output handling.** The base configuration (411–430) sets two different budgets. The [spill policy](https://unpkg.com/@deepseek-ai/dsh-spill-policy@0.2.2-rc.1/lib/index.js) (178–230) saves eligible results beyond 12,500 estimated tokens and returns a preview with a retrieval location. Under [context pressure](https://unpkg.com/@deepseek-ai/dsh-compaction-basic@0.2.2-rc.1/lib/index.js) (125–133, 949–977), the agent first shortens tool results over 8,192 characters to the first 4,096 and last 1,024 plus a marker. It measures again and skips the model summary if the result fits. On this [DeepSeek route](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/docs/harness-settings.md#L79) the threshold is 589,824 estimated tokens, from a 1,048,576-token window less 393,216 reserved for the reply and 65,536 headroom.

**Cache reuse and delegation.** The [summarizer](https://unpkg.com/@deepseek-ai/dsh-compaction-basic@0.2.2-rc.1/lib/index.js) (245–319, 600–601) replays the original system prompt, tool definitions and leading messages, then appends the summary request as a final user message. This lets a provider reuse cached input. The harness rejects summaries that do not shrink the estimated context. The base configuration (387–395) also omits model selection on forks to preserve the shared prefix. Actual cache hits depend on the serving provider.

The [subagent prompt](https://unpkg.com/@deepseek-ai/dsh-tool-subagent@0.2.2-rc.1/lib/index.js) (503–518) asks the parent to launch independent tasks together, continue useful work, then yield. The next child result starts another turn, avoiding polling calls.

## A local experiment

Use the [36 calibrated repairs](harness-historical-repairs.md) with the same model, effort, test access, time limits and interleaved order. Compare OpenHands raw settings and DeepSeek headless against FreeHand compact-both and minimal Pi. Then isolate the large-output policy on FreeHand, retaining a way to retrieve omitted content. Count additional reads, missed regressions, cached and uncached tokens, elapsed time and total spend per verified repair. The [earlier prompt trial](harness-worker-brief.md) already found a 23.4% increase in cost per verified fix from broader verification guidance. A broad prompt transplant would obscure which change mattered.

## Evidence record

Inspected 18 December 2026. Starting points were the screenshot, local benchmark reports and the search terms “Reasonix Oppi Mistral Vibe harness benchmark”. The [board manifest](https://huggingface.co/spaces/harness-hub/harness-leaderboard/blob/7c507ffbe0700ee599ac9b8658baa696bcccca1e/hlb/data/harnesses.json) supplied release identities. Four independent source inspections covered the pinned releases above, including both OpenHands wheels against the board lock. The board's adapter settings take precedence over general product defaults. The board and its settings describe the same experiment.

The data snapshot was generated at 01:44:25 UTC. Read leaderboard → model → stages → full → efforts → effort → harnesses. Use _all for both selectors, then deepseek-ai/DeepSeek-V4.1-Flash and high. Fields were cost_per_trial, macro, ci, cost_per_pass, n_scored, n_infra, versions, group, vs_leader and per-benchmark n_pass and n_scored. Sort cost_per_trial ascending and multiply score and interval endpoints by 100. Source and numeric claims checked against these locations on 18 December. No local harness trials or per-request trace replay were performed. Mechanisms proposed for testing are hypotheses.
