#!/bin/bash
set -euo pipefail
umask 077
r=/private/tmp/ultra500-1221
cd "$r/snapshot/benchmarks/harness/ultra500"
resume_queue() {
    local pid="$1" job="$2" log="$3"
    shift 3
    while kill -0 "$pid" 2>/dev/null; do sleep 60; done
    if [[ -f "$r/HOLD" || -f "$r/expanded/roster.json" ]]; then return; fi
    echo "checking $job queue for remaining controls $(date -u)" >> "$r/queues.log"
    python3 -B "$job" "$@" >> "$r/$log" 2>&1
    echo "completed $job queue $(date -u)" >> "$r/queues.log"
}
resume_queue 26300 pool.py controls.log go &
p=$!
resume_queue 59645 extras.py extras.log &
q=$!
wait "$p"
wait "$q"
