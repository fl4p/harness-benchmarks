import assert from "node:assert/strict";
import { toRelativeExplorerPath } from "./explorer-paths.ts";

assert.equal(
  toRelativeExplorerPath({
    workspaceRoot: "/workspace/app",
    targetPath: "/workspace/app/src/components/App.tsx",
  }),
  "src/components/App.tsx",
);
assert.equal(
  toRelativeExplorerPath({
    workspaceRoot: "C:\\work\\app",
    targetPath: "C:\\work\\shared\\util.ts",
  }),
  "../shared/util.ts",
);
