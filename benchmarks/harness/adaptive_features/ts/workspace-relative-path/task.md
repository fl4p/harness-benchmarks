# Compute workspace-relative explorer paths

Add an exported `toRelativeExplorerPath({ workspaceRoot, targetPath })` function to `explorer-paths.ts`.

It returns a POSIX-style (`/`) path for `targetPath` relative to `workspaceRoot`.

- Trim both inputs.
- If `targetPath` is empty, return `""`.
- If `workspaceRoot` is empty, return the trimmed `targetPath` unchanged.
- Recognize POSIX absolute paths (leading `/`), Windows drive paths (`C:/` or `C:\`), UNC paths (`\\server\share\...`), and relative paths.
- A relative `targetPath` is normalized lexically and returned directly: drop empty and `.` segments, resolve `..` against preceding normal segments, preserve leading `..`, and return `.` if nothing remains. Join with `/`.
- Absolute paths normalize `.`, `..` (clamped at the root), and repeated separators.
- If `workspaceRoot` is absolute and has the same kind and root as `targetPath` (same drive letter for Windows, same server and share for UNC, always for POSIX), return the relative path from root to target: `..` for each root segment not shared, followed by the remaining target segments, joined with `/`; return `.` when the paths match. Comparisons are case-insensitive for Windows drive and UNC paths, and case-sensitive for POSIX.
- Otherwise return the normalized absolute `targetPath` using `/` separators (e.g. `d:/x/y`, `//server/share/x`, `/etc/hosts`).
