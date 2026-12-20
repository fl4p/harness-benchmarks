# Resolve explorer entry paths safely

Add an exported `resolveExplorerEntryPath({ workspaceRoot, entryPath })` function to `explorer-paths.ts`.

The file explorer receives relative entry paths that may contain `.`, `..`, repeated separators, or mixed `/` and `\` separators. Resolve them against the workspace root while preventing navigation above the root:

- Trim both inputs.
- If `workspaceRoot` is empty, return the trimmed `entryPath` unchanged.
- If `entryPath` is absolute (using `isAbsolutePath`), return the trimmed `entryPath` unchanged, without normalizing it.
- Otherwise split `entryPath` on `/` or `\`, ignoring empty and `.` segments. A `..` segment removes the previous resolved segment; if there is no previous segment, ignore the `..` (clamp at the workspace root).
- If no segments remain, return the workspace root with trailing separators removed, except filesystem roots which keep their root form (`/`, `C:/`, `C:\`, etc.).
- Otherwise join the trimmed root and resolved segments using `\` when the root contains `\`, and `/` otherwise. Filesystem roots keep their separators (`/` + `a` -> `/a`, `C:/` + `a` -> `C:/a`, `C:\` + `a` -> `C:\a`).
