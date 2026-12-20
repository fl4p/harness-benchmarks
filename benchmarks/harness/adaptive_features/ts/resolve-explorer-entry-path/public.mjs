import assert from "node:assert/strict";
import { resolveExplorerEntryPath } from "./explorer-paths.ts";

assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "/workspace/app", entryPath: "./src/../src/index.ts" }),
  "/workspace/app/src/index.ts",
);
assert.equal(
  resolveExplorerEntryPath({ workspaceRoot: "C:\\work\\app", entryPath: "src/main.ts" }),
  "C:\\work\\app\\src\\main.ts",
);
