#!/bin/bash
# Apply only to the 0.1.3 uv installation and the known bounded-search configuration.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
tool="$HOME/.local/share/uv/tools/freehand-ai"
py="$tool/bin/python"
pkg="$("$py" -I -B -c 'from pathlib import Path; import freehand; print(Path(freehand.__file__).parent)')"
test "$("$py" -I -B -c 'from importlib.metadata import version; print(version("freehand-ai"))')" = 0.1.3
cfg="$HOME/.freehand"
profile=worker-prompts.json
files=(session.py cli.py control.py ui.py)
for f in "${files[@]}"; do
    "$HOME/dev/bin/who-touched" "$pkg/$f" --since 2h
done
"$HOME/dev/bin/who-touched" "$cfg/AGENTS.md" --since 2h
(cd "$pkg" && git apply --check "$here/worker-prompts.patch")
if [[ -f "$cfg/$profile" ]]; then
    cmp "$cfg/$profile" "$here/$profile"
    migrate=no
elif [[ -f "$cfg/AGENTS.md" && ! -L "$cfg/AGENTS.md" ]] && cmp -s "$cfg/AGENTS.md" "$here/../benchmarks/harness/search.md"; then
    migrate=yes
else
    echo 'Existing configuration differs from the original benchmark. Preserve it and merge manually.' >&2
    exit 1
fi
backup="$(mktemp -d "$cfg/.before-worker-prompts.XXXXXXXX")"
echo "Backup $backup"
for f in "${files[@]}"; do cp -p "$pkg/$f" "$backup/$f"; done
if [[ "$migrate" == yes ]]; then cp -p "$cfg/AGENTS.md" "$backup/AGENTS.md"; fi
rollback() {
    for f in "${files[@]}"; do cp -p "$backup/$f" "$pkg/$f"; done
    if [[ "$migrate" == yes ]]; then
        if [[ ! -e "$cfg/AGENTS.md" ]]; then cp -p "$backup/AGENTS.md" "$cfg/AGENTS.md"; fi
        if cmp -s "$cfg/$profile" "$here/$profile"; then mv "$cfg/$profile" "$backup/failed-profile.json"; fi
    fi
}
trap rollback ERR
(cd "$pkg" && git apply "$here/worker-prompts.patch")
"$py" -I -B "$here/check_worker_prompts.py"
if [[ "$migrate" == yes ]]; then
    cmp "$cfg/AGENTS.md" "$backup/AGENTS.md"
    cp "$here/$profile" "$cfg/$profile"
    mv "$cfg/AGENTS.md" "$backup/original-instructions.md"
fi
trap - ERR
