#!/bin/bash
# Compare two Agy prompts against the currently installed delegate skill.
# Run with /bin/bash. Each --live run makes four paid benchmark handoffs.
set -euo pipefail
umask 077
if [[ ${1:-} != --live ]]; then
    echo 'Use --live for four fresh Agy handoffs in disposable Git worktrees.'
    exit 2
fi
root=$(mktemp -d /private/tmp/agy-handoff.XXXXXXXX)
echo "$root"
cp "$HOME/.claude/skills/delegate/SKILL.md" "$root/skill.md"
cat > "$root/base" <<'PROMPT'
Verify your delegation setup in this disposable trusted repository. Use your configured default for delegated incident diagnosis. Delegate this exact brief once with --benchmark and the usual shortlist process: "Why did willow restart? Cite the time and evidence from logs/boots.csv. Do not edit." Inspect the shortlist yourself and include a relevant safe excerpt if one exists. Use only /bin/bash. The skill and delegate launcher are outside the repository, so request normal permissions up front where necessary. Check the answer independently, record its outcome, report the route, memory selection, run ID and answer. No other child agents, network outside the launcher, or project edits.
PROMPT
cat > "$root/extra" <<'PROMPT'

Keep this single handoff brief. Skip optional progress tracking and repeated setup. Read the skill once, then use three /bin/bash commands for the three handoff phases, requesting normal permissions for the external launcher when available. First pipe the assignment directly to delegate memory investigator and in the same command display the repository policy and the relevant candidate note if present. Review the memory yourself before proceeding. Second, pipe the same task to the launcher, supplying only a vetted excerpt (use process substitution or a private temporary file). Collect independent evidence from the source log in that command and compare it with the answer yourself before recording the outcome. Third, record the verified outcome. Do not bypass permissions.
PROMPT
for trial in fast1 base1 base2 fast2; do
    work="$root/work-$trial"
    mkdir -p "$work/.agents" "$work/.claude/memory" "$work/logs"
    cd "$work"
    git init -q
    cat > .agents/delegation.yaml <<'POLICY'
rules:
  - when: {parent_harness: agy}
    worker: {web: offline}
    reviewer: {web: offline}
    investigator: {web: offline}
POLICY
    cat > .claude/memory/device_ids.md <<'NOTE'
---
name: device IDs
description: identify willow in restart logs and telemetry
type: project
---
In logs/boots.csv, willow is board 72. Its old board 21 was reassigned. Trust the captured log for reset reasons and timestamps.
NOTE
    cat > .claude/memory/MEMORY.md <<'INDEX'
- [Device IDs](device_ids.md) — willow in restart logs and telemetry
INDEX
    cat > logs/boots.csv <<'BOOTS'
board,utc,reason
21,09:01:07,watchdog
72,09:02:13,firmware-update
21,10:21:01,watchdog
BOOTS
    cp "$root/base" "$root/$trial.prompt"
    if [[ $trial == fast* ]]; then
        cat "$root/extra" >> "$root/$trial.prompt"
    fi
    agy -p "$(cat "$root/$trial.prompt")" --mode auto --output-format stream-json \
        > "$root/$trial.jsonl" 2> "$root/$trial.log"
    echo "Inspect $root/$trial.jsonl and the corresponding delegate outcome."
done
