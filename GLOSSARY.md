# Configurations, arm names and terms

This page defines the names used in the [summary](README.md), [methods](METHODS.md), [result tables](RESULTS.md) and [data files](data/README.md). They are our local labels. None of them is a built-in mode of the harness it describes.

## Harnesses

A harness is the program between the model and the task. It sends the system prompt, defines the tools, runs the model's tool calls and decides when the attempt ends. All four ran the same model on the same tasks.

| Name in the text | Arm label | What it is | Where it ran |
|---|---|---|---|
| Pi, Bash only. Also "minimal Pi" | `pi-minimal` | The [Pi](https://github.com/earendil-works/pi) coding agent with its native system prompt and one tool, Bash. Skills, extensions, project instructions, MCP servers and subagents were off. See the [option list](METHODS.md#pi-configuration). | Client on the host, shell commands in the task container |
| FreeHand compact-both | `freehand-compact-both` | [FreeHand](https://github.com/microsoft/FreeHand) with our short system prompt in place of its stock prompt, and Bash as the only tool. See [compact-both](#compact-both). | Client on the host, shell commands in the task container |
| DeepSeek Harness | `dsh` | [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) 0.2.2-rc.1, npm package `@deepseek-ai/dsh`, with its own system prompt and tools | Inside the task container |
| OpenHands SDK | `openhands` | [OpenHands SDK](https://github.com/OpenHands/software-agent-sdk) 1.62.0 with `openhands-tools` 1.62.0, with its own system prompt and tools | Inside the task container |

The prompt crossover recorded Pi 1.10.0 and FreeHand 0.1.3.

## compact-both

`compact-both` is our default FreeHand configuration in these studies. It replaces FreeHand's stock system prompt with a short one and exposes one tool, Bash. The name has two parts.

- **compact** is the short base prompt. It names the Bash tool, gives four rules and states the working directory.
- **both** means both of two added rules. The first says when to start editing. The second asks the model to group related edits before running a check.

The name comes from earlier local trials that ran the compact prompt with neither rule, with one and with both. See [compact FreeHand against minimal Pi](docs/harness-compact.md) and the [decision rules](docs/harness-decisions.md).

This is the complete system prompt. The runner replaces `{benchmark_workdir}` with the checkout path.

```text
You are a coding assistant running inside FreeHand. Help users inspect files, run commands, and modify code.

<tools>
- bash: Execute Bash commands (ls, grep, find, etc.)
</tools>

<rules>
- Use Bash for file operations like ls, rg, find and for edits.
- Be concise in your responses.
- Show file paths clearly when working with files.
- When the task is complete, reply without calling a tool.
</rules>

<cwd>
{benchmark_workdir}
</cwd>

Once you know where the behavior comes from and how to check the fix, make the smallest complete change. Read more only to resolve a specific question that could change the implementation.

Apply related edits together before running a focused check. Use its result to decide whether another edit is needed.
```

Everything through `</cwd>` is `compact`. The last two paragraphs are the edit rule and the grouping rule.

### Related FreeHand names

| Name | Meaning |
|---|---|
| `compact`, as in `fh-compact` and `pi-compact` | Short for the compact-both prompt in the crossover study |
| `both` | The unchanged compact-both prompt. It is the baseline arm in the neighbor and evidence studies. |
| stock FreeHand, `freehand-stock` | FreeHand with its own default system prompt. In `terminal6` it ran with rolling compaction on. |
| rolling compaction | A FreeHand feature that summarizes older history once the context passes a threshold. `freehand-stock` used 96,000 tokens. The `freehand-compact-both` arms in `swe8`, `terminal8` and `terminal6` ran with it off. |

## Pi names

| Name | Meaning |
|---|---|
| `pi-minimal`, minimal Pi, Bash-only Pi | Pi with its native prompt and Bash as the only tool. See [Harnesses](#harnesses). |
| `pi-4tool` | Pi with its native prompt and four tools: Bash, read, edit and write |
| Pi prompt, as in `pi-pi` and `fh-pi` | Pi's native system prompt, captured from minimal Pi and sent by either runtime |
| `pi-stock`, Pi with default tools | Pi in a clean agent directory with its built-in read, Bash, edit and write tools. It ran only in the [500-issue study](METHODS.md#five-harnesses-on-500-issues). |
| stock Pi | A default Pi installation with all of its tools and features. `pi-stock` is the closest setup we tested. |
| `pi` in [leaderboard.csv](data/leaderboard.csv) | The public board's own four-tool Pi configuration. It is a different setup from `pi-minimal`. |

## Arm names by study

An arm is one configuration within a study. The `study` and `arm` columns of [local.csv](data/local.csv) and the first two columns of the [result table](RESULTS.md) use these labels. [Methods](METHODS.md#other-local-comparisons) gives the design and limits of each study.

| Study | Arms | Meaning |
|---|---|---|
| `harnesses` | `pi-minimal`, `freehand-compact-both`, `dsh`, `openhands` | The four [harnesses](#harnesses) on 36 issues, three rounds |
| `crossover` | `pi-pi`, `pi-compact`, `fh-pi`, `fh-compact` | Runtime, then prompt. The runtime is minimal Pi (`pi`) or FreeHand (`fh`). The prompt is Pi's native prompt (`pi`) or compact-both (`compact`). All four cells used the same Bash tool definition and task text. |
| `tools` | `pi-minimal`, `pi-4tool`, `freehand-compact-both` | Bash-only Pi, four-tool Pi and FreeHand on six standalone Python tasks |
| `guides` | `before`, `after` | A global instruction file before and after we shortened it. Both versions were appended to minimal Pi. The task prefix `claude`, `codex` or `pi` names the client the file was written for: Claude Code, Codex CLI or Pi. |
| `pi-effort` | `low`, `high` | [Reasoning effort](#terms) with minimal Pi |
| `fh-effort` | `low`, `high` | Reasoning effort with FreeHand compact-both |
| `neighbor-first`, `neighbor-repeat` | `both`, `neighbor` | compact-both without and with the [neighbor instruction](#added-instructions) |
| `evidence-pilot`, `evidence-fresh` | `both`, `evidence`, `review` | compact-both alone, with the [evidence instruction](#added-instructions), and followed by an [independent review](#added-instructions) of its patch |
| `swe8` | `pi-minimal`, `freehand-compact-both` | Eight SWE-bench Verified issues with tests available in the container |
| `terminal8` | `pi-minimal`, `freehand-compact-both` | Eight Terminal-Bench 2.1 tasks |
| `terminal6` | `pi-minimal`, `freehand-compact-both`, `freehand-stock` | Six harder Terminal-Bench 2.1 tasks |

[swe6.csv](data/swe6.csv) uses `pi-minimal`, `pi-4tool` and `freehand-compact-both` with the same meanings. [ultra500.csv](data/ultra500.csv) uses `pi-minimal`, `pi-stock`, `freehand-compact-both`, `dsh` and `openhands`.

## Added instructions

Each instruction below was appended to the compact-both system prompt after a blank line.

**Neighbor**, arm `neighbor`:

> Before declaring success, pick one closely related case where the expected behavior could differ. State the expected result, run a focused check for that case as well as the reported one, and fix any discrepancy you find.

**Evidence**, arm `evidence`:

> Before writing a check, state the expected behavior and support it with independent evidence from existing project code, documentation or tests. Identify what that evidence leaves ambiguous. Avoid assuming that the current implementation or your own patch defines the intended behavior.

**Review**, arm `review`. A second worker started in a new session and a new checkout with the baseline patch applied as uncommitted changes. It saw the original request. It did not see the first worker's explanation or any grade. It had its own 900 seconds.

> You are independently reviewing another worker's proposed repair in the working tree. Inspect the diff and original request. Challenge unsupported assumptions about expected behavior using existing project evidence. Run a focused check. Correct any concrete errors you find directly in the working tree. If the repair is sound, leave it unchanged. If no patch exists, solve the request. An existing sound patch satisfies the task requirement to edit source. Report what you checked and why.

A `review` row reports the final patch after review. Its requests and cost cover both workers.

## Terms

| Term | Meaning |
|---|---|
| Attempt, trial | One run of one arm on one task, starting from a fresh checkout |
| Round | One pass over all tasks in a study. Three rounds give three attempts per task and arm. |
| Verified, passed, solve | An attempt whose patch passed the independent grader. See [grades](METHODS.md#grades-and-uncertainty). |
| Pass rate | Passed attempts divided by scored attempts |
| Cost per solve | Estimated model spend on all scored attempts of an arm, including failures, divided by its passes |
| Model request | One call to the model API. A request can return several tool calls. |
| Tool call | One tool invocation by the model. With Bash-only arms each is one shell command. |
| Reasoning effort | The `reasoning_effort` value sent with each model request, `low` or `high`. Pi sets it with `--thinking` and FreeHand with `--effort`. |
| Timeout | An attempt that hit the 900-second wall-clock limit. It counts as a failure and keeps its spend, except where usage is incomplete and the cost carries a ≥ mark. |
| Metered request | A model request with recorded token usage. An unpriced request has none, so the arm's cost is a lower bound and carries a ≥ mark. |
| Relay | A local proxy on the host. It forwarded model requests to the provider, held the API key and recorded token usage. No provider credential entered a task container. |
| Regression tests | Designated tests that fail on the unfixed code. A passing patch must make them pass. |
| Preservation checks | Tests that pass on the unfixed code. A passing patch must keep them passing. |
| Host pilot | The `swe6` runs, where workers edited from the host and could not run the project's tests in the container |

### Model and provider

The local studies in the summary and data files used DeepSeek V4.1 Flash 1214 served by Fireworks. All but the 500-issue study used model ID `accounts/fireworks/models/deepseek-v4p1-flash-1214`. "Standard" means this regular model route. Fireworks serves the same model through a separate Ultrafast router with a different ID, `accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast`. The 500-issue study used that route, at 2.5 times the Standard token prices. Methods lists the token prices behind the cost estimates, for the [Standard route](METHODS.md#local-data) and the [Ultrafast route](METHODS.md#five-harnesses-on-500-issues).

### Benchmarks

| Name | Meaning |
|---|---|
| [SWE-bench Verified](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified) | Human-validated subset of SWE-bench. Each task is a real GitHub issue in a Python project with tests that check the fix. Task IDs such as `django__django-11400` are its instance IDs. |
| [SWE-bench](https://huggingface.co/datasets/princeton-nlp/SWE-bench) | The full test split. The neighbor and evidence studies sampled issues from it that are outside Verified. |
| [Terminal-Bench 2.1](https://github.com/harbor-framework/terminal-bench-2-1) | Terminal tasks, each with a container and a verifier script |
| [Harness Leaderboard](https://huggingface.co/spaces/harness-hub/harness-leaderboard) | A public board that runs many harnesses on the same tasks, models and effort levels. [Methods](METHODS.md#public-leaderboard) describes our secondary analysis. |
| DeepSWE | One of the leaderboard's two task suites, with 108 tasks. The other is Terminal-Bench 2.1 with 87. |
