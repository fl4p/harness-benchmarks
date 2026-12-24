#!/bin/bash
set -euo pipefail
umask 077
r=/private/tmp/ultra500-1221
cd "$r/snapshot/benchmarks/harness/ultra500"
export PYTHONPATH="$PWD"
exec caffeinate -i python3 -B "$r/reserve.py" >> "$r/reserve.log" 2>&1
