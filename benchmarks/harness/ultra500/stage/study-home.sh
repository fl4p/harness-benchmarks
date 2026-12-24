#!/bin/bash
set -euo pipefail
export PYTHONUSERBASE="$(python3 -m site --user-base)"
export HOME=/private/tmp/ultra500-1221/worker-home
exec /bin/bash /private/tmp/ultra500-1221/study.sh
