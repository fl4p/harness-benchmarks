# What work do parents delegate?

16 December 2026 · [Harness guide](harness-tuning.md) · [Coded sample](harness-samples/agent-roles.csv) · [Sampling and recount script](../benchmarks/harness/agent_roles.py)

**Independent review was the most common assignment.** Of 207 sampled launches outside the probe category, 142 (69%) asked for a review or audit and 34 (16%) called for implementation. This is a sample of local projects. It gives each parent session one observation, so it describes the role of a randomly chosen child within a session. A session can use several roles.

For harness tuning I would add a **read-only reviewer benchmark** alongside the [existing repair benchmark](harness-decisions.md). Use the same candidate patch and evidence for each reviewer. Include clean patches and patches with known defects. Score defects found, false alarms, evidence quality, latency, tool calls and estimated cost. Keep repair workers on fresh copies with hidden regression tests. An instruction to start editing quickly has little relevance when the requested deliverable is a list of defects.

## Roles in the sample

| Primary deliverable | Claude Code | Codex | Pi | Combined |
|---|---:|---:|---:|---:|
| Reviewer or auditor | 73 | 7 | 62 | 142 |
| Implementation worker | 23 | 2 | 9 | 34 |
| Verifier or experiment runner | 7 | 1 | 0 | 8 |
| Investigator or scout | 7 | 0 | 1 | 8 |
| External researcher | 6 | 0 | 2 | 8 |
| Planner or adviser | 1 | 0 | 1 | 2 |
| Unclear | 3 | 0 | 2 | 5 |
| **Included** | **120** | **10** | **77** | **207** |
| Probe-like assignments set aside | 6 | 29 | 8 | 43 |

**Codex has only ten substantive parent sessions in this sample.** Counting all 75 launches outside the probe category from those sessions instead gives 35 reviews, 20 implementation assignments, 16 verifications or experiments, and one each for investigation, research, planning and unclear work. One session contributed 40 of the 75 launches. The expanded sample overlaps the table above. It shows how much the mix can change with the unit of analysis.

The job title alone often misses the work. Of the 126 Claude selections before setting probes aside, 119 used the general-purpose profile or omitted the profile. Yet 71 descriptions included the word stem `review`. In Pi, 58 of 85 selected profile names included `review`, `audit` or `verifier`. A generic worker can be asked for an independent critique, and a verifier can be asked to implement a fix.

### How I assigned a primary role

Each launch received one label based on the main requested outcome. These are anonymous paraphrases of recurring assignments.

| Role | Example assignment | Boundary used for mixed requests |
|---|---|---|
| Reviewer or auditor | Inspect a pending diff for regressions and report specific failing cases. Check claims against source evidence. | Judging an existing artifact counts as review, even if the reviewer also runs tests. |
| Implementation worker | Fix the confirmed defect, add a test and report changed files. Update the documentation to match. | A requested change to the project takes priority over investigation and self-testing. |
| Verifier or experiment runner | Run a controlled comparison, record timings and report which cases passed. | The deliverable is a measurement or independent result. |
| Investigator or scout | Trace a failing workflow to its cause and identify where a fix belongs. | Explain the existing behavior without owning the fix. |
| External researcher | Compare technical options using primary sources and report supporting evidence. | The task requires gathering external evidence. Checking a specific existing claim is an audit. |
| Planner or adviser | Recommend an architecture and explain constraints and tradeoffs. | The requested output is a design or decision. |

I used the unclear category for insufficient evidence. Probe-like work included short acknowledgment checks and tests of launch or wait behavior. In 29 Codex sessions a child had the same task label and the same 14-character reply with zero tool calls. I set these aside together. Including all 43 probe-like selections lowers the combined review share to 142/250 (57%).

## Sample construction and limits

I scanned root JSONL transcripts in the three default local profiles for calls and matching results dated **1 September through 15 December 2026 UTC**. The first November–December pass found only five Codex parents, so I extended the window for all three harnesses. The current conversation was excluded by parent identifier. Historical inactive profiles, deleted files and sessions available only on other hosts are outside this sample.

| Direct launch evidence | Candidate calls | Unconfirmed or missing result | Duplicate IDs | Confirmed unique launches | Parent sessions sampled |
|---|---:|---:|---:|---:|---:|
| Claude `Agent` or `Task` with a child ID and launched or completed status | 1,136 | 11 | 24 | 1,101 | 126 |
| Codex `spawn_agent` with matching returned task path | 111 | 3 | 0 | 108 | 39 |
| Pi `subagent` with a named agent, task and successful single-run receipt | 501 | 50 | 27 | 424 | 85 |

Four confirmed Codex launches belonged to this conversation and were removed before sampling. The remaining 104 came from 39 parent sessions. Launch confirmation means dispatch was acknowledged. It does not establish a successful task outcome.

- I excluded nested child logs, Codex forked sessions, follow-ups, management actions and shell-based delegation. Pi workflow fanout was outside the direct-launch comparison. This can undercount orchestrators, parallel research and longer workflows.
- I deduplicated native call IDs within each harness. From each parent I selected the launch with the lowest SHA-256 digest of a fixed prefix, harness name and call ID. The selection was independent of the assignment wording. Probe-like selections were not replaced.
- I manually coded privacy-filtered role cues from task descriptions, assignment wording and profile names. Codex assignment bodies were opaque. For Codex I used task names and, where available, cues from the first child deliverable matched by parent and task path. Those labels have more uncertainty and may reflect the work delivered instead of the original request.
- These labels reflect one coding pass. Small categories and mixed tasks are especially uncertain. Project mix, transcript retention, local conventions and repeated benchmark sessions limit comparisons across harnesses. A zero is an absence in this sample. Frequency cannot establish the value or accuracy of a role.

## Reproduction and privacy

From the repository root, the first command recounts the anonymous labels. The second runs synthetic checks without reading local transcripts. The optional third command reconstructs the sample from local logs and checks the selected call keys against the CSV. It took about 24 seconds on this Mac.

```bash
python3 -B benchmarks/harness/agent_roles.py
python3 -B -m unittest discover -s benchmarks/harness -p 'test_agent_roles.py'
python3 -B benchmarks/harness/agent_roles.py --check-local
```

The CSV contains the harness, a truncated hash of the launch ID, sampling scope and role. It omits transcript text, names, project paths and original identifiers. Selection replay checks cohort membership. It cannot verify the manual interpretation or detect changes to text under an unchanged call ID. Missing confirmations stay excluded and counted. Unreadable candidate records, ambiguous matches and mismatched keys stop local verification. Synthetic tests cover failed launches, unrelated management calls, child histories, out-of-window calls, missing harnesses and duplicate rows up to a thousandfold. No verification result is cached.
