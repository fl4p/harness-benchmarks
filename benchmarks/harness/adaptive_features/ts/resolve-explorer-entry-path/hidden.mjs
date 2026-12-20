import assert from "node:assert/strict";
import { resolveExplorerEntryPath } from "./explorer-paths.ts";

// Clamp traversal at the workspace root and collapse dots.
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "/workspace/app", entryPath: "../../../etc/passwd" }),
  "/workspace/app/etc/passwd",
);
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "/workspace/app", entryPath: ".." }),
  "/workspace/app",
);
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "/workspace/app", entryPath: "a/./b/../../c" }),
  "/workspace/app/c",
);

// Root trimming, filesystem roots, and Windows root styles.
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "  /workspace/app//  ", entryPath: "  .  " }),
  "/workspace/app",
);
assert.equal(resolveExplorerEntryPath({ workspaceRoot: "/", entryPath: "a/../b" }), "/b");
assert.equal(resolveExplorerEntryPath({ workspaceRoot: "/", entryPath: ".." }), "/");
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "C:/", entryPath: "..\\src\\..\\lib" }),
  "C:/lib",
);
assert.equal(resolveExplorerEntryPath({ workspaceRoot: "C:\\", entryPath: "." }), "C:\\");

// Mixed separators and clamping on a Windows workspace.
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "C:\\work\\", entryPath: "pkg/a\\..\\b//c.ts" }),
  "C:\\work\\pkg\\b\\c.ts",
);
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "C:\\work\\", entryPath: "../src" }),
  "C:\\work\\src",
);

// Absolute entries are trimmed but otherwise returned unchanged.
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "/workspace", entryPath: "  /etc/../passwd  " }),
  "/etc/../passwd",
);
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "C:\\workspace", entryPath: "D:\\other\\..\\x" }),
  "D:\\other\\..\\x",
);

// Empty inputs and relative workspace roots.
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "   ", entryPath: "  ../src/a.ts  " }),
  "../src/a.ts",
);
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "/workspace/app/", entryPath: "   " }),
  "/workspace/app",
);
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "work/root/", entryPath: "a/../b" }),
  "work/root/b",
);

// A repeated leading slash is absolute under isAbsolutePath.
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "/workspace", entryPath: "  //server/share/../x  " }),
  "//server/share/../x",
);
