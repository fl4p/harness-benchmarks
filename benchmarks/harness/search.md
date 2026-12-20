## Keep searches small

- Start in likely source or docs paths. Exclude dependencies and generated files before traversal unless needed. Widen scope if the first search misses.
- For broad searches, list matching files or counts first (`rg -l`, `rg -c`). Then inspect selected files with `rg -n -m 5 -C 2` (limit per file). Follow up on omitted matches as needed.
- Use `jq` to select relevant JSON/JSONL fields. Show build and test summaries plus failures. Preserve exit status when filtering output.
