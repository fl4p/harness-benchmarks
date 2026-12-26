# How often did Pi repeat its searches?

21 December 2026 · [Effort study](harness-deepseek-effort.md) · [Analysis](../benchmarks/harness/pi_navigation.py) · [Inspection turns](harness-samples/pi-navigation.csv) · [Replication counts](harness-samples/pi-navigation-replication.csv)

**Skip a paid navigation crossover for now.** Across 407 attempts on 276 issues, 1,116 inspection responses revisited a Python file. Only 30 returned mostly familiar text. A cached file read could easily hide the new lines Pi came back for.

## How much spend could a tool address?

The 59 complete issue pairs from the effort study contain 2,460 responses. Percentages below charge the whole model response that requested a batch of Bash commands, divided by all model spend at that effort. Categories overlap.

| Behavior | High turns | High spend share | Low turns | Low spend share |
|---|---:|---:|---:|---:|
| Inspection | 716 | 50.33% | 597 | 52.01% |
| Revisited a Python file | 212 | 15.55% | 170 | 16.58% |
| Search with mostly familiar text across the run | 16 | 1.53% | 13 | 1.95% |
| Empty, identical or mostly familiar result within an inspection sequence | 27 | 2.12% | 11 | 1.25% |
| Second or later such turn in a row | 3 | 0.40% | 0 | 0% |
| Read a Python path associated with the previous search | 139 | 7.59% | 119 | 8.14% |
| Same follow-up with one Bash call and no detected search | 51 | 2.43% | 40 | 2.11% |
| Outside-path or Git object search marker | 125 | 11.14% | 81 | 9.76% |

No entire inspection batch repeated command and result pairs from earlier in the same inspection sequence. Search-followed-by-read is much more frequent. Even crediting every such follow-up and every low-information batch in full covers 9.71% of high and 9.39% of low spend after deduplication. This falls short of a 15% target under unchanged outcomes and subsequent costs. A single Bash call can still contain several commands. The model may need the returned context and the reasoning it did before requesting it. This accounting excludes downstream changes in input cost, behavior and success, so it cannot establish a causal saving.

## Separate issues

| Cohort | Attempts | Inspection turns | Mostly familiar / Python revisits | Consecutive low-information turns | Search then read | Outside marker |
|---|---:|---:|---:|---:|---:|---:|
| Paired high | 59 | 716 | 8 / 212 | 3 | 139 | 125 |
| Paired low | 59 | 597 | 4 / 170 | 0 | 119 | 81 |
| [Earlier Pi baseline](harness-four.md), 36 issues × 3 | 108 | 1,058 | 10 / 320 | 2 | 261 | 114 |
| UltraFast snapshot, 181 issues × 1 | 181 | 1,628 | 8 / 414 | 0 | 357 | 257 |

I excluded all 60 original issues from replication and excluded the earlier baseline issues from UltraFast. At analysis time 207 minimal Pi attempts were available in the UltraFast run, 26 overlapping the original sample. This is a convenience sample from a larger study. The 5,113 replication responses matched the recorded request counts per attempt. Repeats share issues. All cohorts use Bash-only Pi on historical Python repairs.

## What to check next

Some long sequences looked for other package copies or repository history. For example, Sphinx 7234 included searches of package caches and Git objects. Pylint 4492 included searches for another copy of a reporter module. These observations warrant checking what information the environment exposed before interpreting the benchmark. A marker alone establishes neither access to a solution nor wasted work. Inspecting installed dependencies can be necessary. Excluding Sphinx 7234 still leaves 9.24% of high spend and 8.94% of low spend on marked turns.

## How to reproduce

Run `/bin/bash -c 'python3 benchmarks/harness/pi_navigation.py'` from the repository root for counts, distinct issues and spend shares. The paired export takes the original live directory as its argument. The replication export takes `replicate /private/tmp` and scans available trials. Use the saved CSV to identify the original subset if the directories grow. Both exports need private archived events. Neither CSV contains source text, commands or model messages.

The [phase rules](../benchmarks/harness/pi_phases.py) label batches heuristically. An uninterrupted sequence ends at any non-inspection turn. Each result is matched by tool call ID. The one absent result in the paired high timeout is left unknown. Pi's empty-output marker and exit status alone count as empty. For text overlap, strip common grep prefixes and whitespace, discard lines shorter than 12 characters, then count characters on lines seen in earlier inspection batches. Mostly familiar means at least 120 eligible characters and at least 80% repeated. The revisit and search overlap measures use the whole attempt, including across edits. A mixed batch can contain new output unrelated to a repeated read.

Path detection uses literal Python filenames in common shell reads. Search-followed-by-read matches a read against paths in the preceding search output or in a search command without an accompanying read and with nonempty results. This can miss aliases or match an unrelated path. Outside markers include root-level find, selected absolute package or home paths and Git fsck. They can match command arguments even when no file was opened. Low-information turns may still rule out a hypothesis. None of these labels measures intent.
