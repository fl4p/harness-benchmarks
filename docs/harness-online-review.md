# When a smaller coding harness helps

16 December 2026 · External evidence review for the [local harness benchmark](harness-tuning.md)

**Keep FreeHand and a four-tool Pi profile in the worker pool.** FreeHand has credible evidence for lower execution cost on several demanding tasks. The choice for a new worker still depends on the model, task and verification required. For this workspace, the clearest reasons to use a small harness are low starting context and control of the shell environment. The evidence for a general speed or correctness advantage is weaker.

## What the direct comparison found

The [FreeHand authors’ revised preprint, version 2, 9 December](https://arxiv.org/abs/2612.02442v2) reports an average gain of 5.1 percentage points and 45% lower modeled cost per task against first-party harnesses across 11 high-effort settings. The five benchmark families include GUI and enterprise automation. Only one setting used Gemini. The OpenAI model was GPT-6-astra, whereas the local study used GPT-6.3-astra at medium effort. The paper’s prices are normalized API estimates. They do not predict a subscription bill.

Here is the most relevant terminal comparison. The authors ran 63 Terminal-Bench 4 tasks five times per condition. Scores are mean percentages. The final column shows the authors’ 95% confidence interval for the score difference, in percentage points. [Tables 2, 8 and 12](https://arxiv.org/html/2612.02442v2)

| Model | Comparator | FreeHand score | Comparator score | FreeHand advantage, 95% interval |
|---|---|---:|---:|---:|
| GPT-6-astra | Codex | 57.1 | 54.6 | −3.8 to +8.9 |
| GPT-6-astra | Pi | 57.1 | 51.1 | −1.6 to +14.0 |
| Opus 5.5 | Claude Code | 61.9 | 54.9 | −1.0 to +14.9 |
| Opus 5.5 | Pi | 61.9 | 57.1 | −1.9 to +11.7 |
| DeepSeek V4.1 Flash | DeepSeek Harness | 23.8 | 28.9 | Outside Table 12 |

All four reported intervals include zero. The same four cost-ratio intervals fall below one, giving clearer evidence of a cost difference on these tasks. The DeepSeek result used a self-hosted model. It leaves the local Fireworks 1214 routes and their comparison with Pi unresolved. The [project description](https://microsoft.github.io/FreeHand/) and paper report the same study.

**Time depends on the task mix.** The paper adjusts runtime for host and API differences and excludes some retry waits. A separate concurrent rerun retained 44 tasks that finished normally across all combinations. FreeHand had the lowest average across ten model–benchmark groups. On the four retained Terminal-Bench 4 tasks, Pi and the first-party harness were faster for both models. Four tasks are too few to settle a ranking. [Appendices C and H, especially Table 16](https://arxiv.org/html/2612.02442v2)

## What transfers to this workspace

| Local observation | External check | Practical implication |
|---|---|---|
| Configured Pi has a large first request. | [Pi extensions](https://pi.dev/) can inject context. [Databricks](https://www.databricks.com/blog/benchmarking-coding-agents-databricks-multi-million-line-codebase) found that Pi sent roughly one third as much context per turn as the first-party alternatives in its matched comparisons. | Report configured and minimal Pi separately. Compare the first request and later turns independently. |
| Bounded search reduced tool volume on the proxy question. | In [SWE-agent, Table 3](https://arxiv.org/html/2405.15793v2), summarized search resolved 18% of SWE-bench Lite cases versus 12% with sequential browsing. These were GPT-4 interface changes. | List files before expanding broad matches. For a known file, go directly to the code. This study did not test the local prompt. |
| Tool counts and prompt size can diverge. | [Claude Code](https://code.claude.com/docs/en/costs) defers MCP definitions by default. [Codex](https://developers.openai.com/codex/agent-configuration/agents-md) layers global and project guidance. | Measure the sent request. Record model-facing tools and any translation adapter. Astra through a Claude Code adapter is a separate condition from native Claude. |
| Shell startup and test environment changed the measured result. | [Bash startup rules](https://www.gnu.org/software/bash/manual/html_node/Bash-Startup-Files.html) explain login profile loading. Non-interactive shells can also read `BASH_ENV`. [Anthropic’s infrastructure experiment](https://www.anthropic.com/research/infrastructure-noise) found a six-point score spread across resource settings on Terminal-Bench 2.0. | Pin the executable, PATH, compiler, fixtures and resource limits. Report a tool’s empty-call time separately from task time. |

The [local traces](freehand-bounded-search.csv) record a transcript edit in only one of 16 selected runs. FreeHand also lets models choose command timeouts and manage memory. These local runs give little evidence about the benefit of memory editing on long jobs.

## How to choose a default

The independent [HarnessTax study](https://arena.ai/blog/coding-agents-harness-tax) ran seven models across Claude Code, Codex and Pi, with three attempts on each of 30 sampled tasks per benchmark. Claude Code’s geometric mean cost ratio to Pi was about 2.0 on SWE-bench Lite and 1.5 on Terminal-Bench 2.0. FreeHand was outside that comparison.

For the [local coding samples](harness-coding-samples.md), split results by tasks with and without a named file. Preserve failed attempts in the numerator of **total spend divided by verified successes**. Report timeouts, median latency and verified jobs per elapsed batch hour at fixed concurrency. If every submission passes, the task distinguishes resource use only. Add harder cases before deciding which harness to trust with unattended changes.
