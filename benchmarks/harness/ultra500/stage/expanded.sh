#!/bin/bash
set -euo pipefail
umask 077
r=/private/tmp/ultra500-1221
cd "$r/snapshot/benchmarks/harness/ultra500"
exec >> "$r/expanded/controller.log" 2>&1
echo $$ > "$r/expanded/controller.pid"
trap 'echo "controller exit $? $(date -u)"' EXIT
python3 -B stage/extend.py report500
python3 -B stage/extend.py launch500 --first
python3 -B stage/extend.py monitor500 --wait
grep -qx 'finished 25' "$r/first.log"
python3 -B stage/extend.py launch500 --jobs 8
python3 -B stage/extend.py launch500 --jobs 8 --live >> "$r/expanded/full.log" 2>&1
python3 -B stage/extend.py report500 --final
