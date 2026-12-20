# Make parentExplorerPath platform-aware and multi-step

Extend the exported `parentExplorerPath(entryPath, steps = 1)` function in `explorer-paths.ts`:

- `steps` defaults to `1` and must be a non-negative integer. Throw a `RangeError` for negative, fractional, non-finite, or non-number values.
- Recognize `/` and `\` as separators, collapse repeated separators, and ignore trailing separators before navigating. Return the ancestor `steps` levels above the entry.
- `steps === 0` returns the path with separators normalized (repeated and trailing separators removed; root form preserved).
- Clamp at the filesystem root: POSIX `/`, Windows drive roots `C:\` and `C:/`, and UNC share roots `\\server\share`. Parent traversal never removes a root, even when `steps` exceeds the path depth.
- Relative paths clamp at `.`.
- Preserve the separator style in the output: POSIX absolute paths use `/`; Windows drive paths use the separator that follows the drive colon (`C:/` or `C:\`); UNC paths use `\`; relative paths use `\` if the input contains a backslash, otherwise `/`.
- `.` and `..` are treated as ordinary path segments (no dot resolution). Empty input returns `.`.
