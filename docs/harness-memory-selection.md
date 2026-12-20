# Choosing memory for delegated tasks

17 December 2026 · [Launcher guide](harness-delegation.md#choosing-claude-project-memory) · [Shared skill](../skills/delegate/SKILL.md)

**Shortlist selection is the default for delegated workers and reviewers.** The current parent checks up to five local candidates and passes excerpts from zero to two notes. Blindly taking the first two hits added 14 irrelevant notes across 16 assignments. On one task the highest-ranked checklist applied only to a retired service. On another, the rounding rule needed for a tax review ranked third.

The [historical repair follow-up](harness-repair-memory.md) measures the cost of the downstream implementation and checks the resulting patches against hidden tests.

## What decides relevance

`delegate memory worker` and `delegate memory reviewer` take a brief via stdin or `--task FILE` and repeatable `--path` hints. They run before provider routing and return local JSON. The shared skill calls for this lookup before launch. The bare CLI leaves selection to its caller. After shortlist review, pass `--memory-mode hybrid` even if the parent chose no notes.

- Search direct Markdown notes in the checkout's `.claude/memory/` and the Claude profile's `projects/<project-key>/memory/`. The profile defaults to `~/.claude` and honors `CLAUDE_CONFIG_DIR`. Linked worktrees use the main project key for a standard checkout. With a separate Git directory, Git may only identify the common directory. Check the reported scope and consult the main index manually if necessary.
- Rebuild an in-memory SQLite FTS5 index from the current files. This port uses Pi's relative header weights, with BM25 weights of 4 for filename, 3 for name, 2 for description and 1 for body. It has no Pi runtime dependency and never updates recall statistics. Paths and module names are search terms. An exact hint term gets a 1.5× boost. Matching role vocabulary in the header adds a 1.2× factor for implementation or review topics. Role alone cannot make a note eligible.
- Return up to five filenames with title, description and origin. Ranking is lexical. Overlap can be accidental, short identifiers and synonyms can be missed, and a long task is limited to 96 terms with path hints first. Check the actual note for freshness, scope and applicability. Use the indexes directly if needed. Headers can also contain private text and appear in the parent session.
- Pass one private, reviewed excerpt via `--memory FILE` or leave it out. Prioritize constraints and workarounds for workers, prior defects and verification requirements for reviewers. The parent decides whether the selected material is suitable for the resolved provider. `--web offline` disables the child's web tools. Fireworks inference still sends the prompt to Fireworks.

## Selection experiment

A separate FreeHand worker wrote [20 synthetic notes and 16 labeled assignments](../benchmarks/harness/memory_cases.json), including nine worker tasks, seven reviews and two tasks needing no notes. The ranking was implemented before examining the cases. The three deterministic baselines use the same labels as the 32 model decisions.

| Selection | Expected notes found / 19 | Unwanted notes | Exact sets / 16 |
|---|---:|---:|---:|
| No memory | 0 | 0 | 2 |
| First two hits automatically | 18 | 14 | 4 |
| All five hits automatically | 19 | 61 | 0 |
| Parent with full index | 19 | 0 | 16 |
| Parent with shortlist | 19 | 0 | 16 |

Each model decision used a fresh minimal Pi reviewer as a proxy for the parent, Fireworks DeepSeek 1214 Standard high, offline tools and the same prompt. The model saw one assignment and either all 20 notes or just its five candidates, with titles and descriptions in an index and bodies in separate files. The expected answers were outside the scratch checkout. Each parent could choose zero to two notes. Execution order was shuffled with seed 1214 and up to three concurrent launches.

| Totals for 16 decisions | Input | Cached within input | Output | Bash calls | Sum of seconds | Estimated USD |
|---|---:|---:|---:|---:|---:|---:|
| Full index | 108,105 | 7,212 | 5,238 | 42 | 145.07 | 0.01830 |
| Shortlist | 84,476 | 4,880 | 5,351 | 40 | 129.79 | 0.01516 |

The shortlist cut input by 21.9% and estimated cost by 17.1%. It used fewer input tokens on 12 of 16 tasks, cost less on 10 and was faster on eight. Exploratory two-sided paired sign-flip p-values for input, estimated cost and time were 0.030, 0.064 and 0.429 respectively, before adjustment. Cost uses the launcher's Standard estimate. Timings exclude local retrieval and preparation. An earlier two-call pilot batched all 16 tasks with headers alone. Both selectors chose the obsolete checklist. Those calls are excluded from the per-task comparison.

**Limits.** One fictional project, one pair per assignment, one model family for generation and selection. Notes and labels share an author. Selection accuracy cannot establish the effect on completed fixes or reviews. The benchmark launches separate agents to isolate decisions. In normal use the existing parent makes the choice.

Regrade the [saved trials](harness-samples/memory-selection.jsonl) locally from the repository root. The optional second command launches 32 billable selections from a Codex parent on this Mac and requires a new output file.

```bash
/bin/bash -c 'python3 -B benchmarks/harness/memory_selection.py'
/bin/bash -c 'python3 -B benchmarks/harness/memory_selection.py --run --results new-memory-run.jsonl'
```

## Boundary checks and runtime

- Search excludes indexes, hidden files, linked checkout stores, linked note files and expired dates. Each store is limited to 200 notes of at most 40,000 bytes each. A missing store contributes no source. Skipped malformed or oversized files and access problems appear under `issues`. An FTS failure stops lookup. An empty list carries no assurance that useful knowledge is absent. No search result or clearance decision is cached.
- The budget covers the exact labeled excerpt read once for the launch. At most 1,000 UTF-8 bytes is a conservative upper bound for 1,000 o200k tokens. Longer excerpts require cached `tiktoken==0.14.0` via offline uv and its hash-checked local o200k table. This is a normalized comparison unit. Provider counts can differ. The launcher rejects missing counts and excessive text without truncating it. Only the explicit memory flag is budgeted. Existing task and context inputs remain available.
- Installed dry runs accepted 1,000 tokens and stopped at 1,001 and 5,000, on a missing tokenizer table and on a repeated flag. Tests also cover broken metadata, invalid backlinks and missing selection. An independent Pi reviewer identified the relative backlink and leading whitespace expiry bugs. Both reproduced and have regression tests. The separate Git directory case now reports ambiguous scope. Live compact FreeHand and minimal Pi each returned the synthetic marker supplied solely via the new flag without a tool call.
- On this Mac the median of nine installed CLI calls was 109 ms to search 55 project notes, 89 ms for a plain worker routing preview and 98 ms with a small excerpt. Five previews at 1,000 tokens had a 325 ms median. The larger cost comes from starting the offline tokenizer. These are local timings with warm dependencies.
