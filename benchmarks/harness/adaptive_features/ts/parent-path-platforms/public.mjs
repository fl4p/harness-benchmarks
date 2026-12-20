import assert from "node:assert/strict";
import { parentExplorerPath } from "./explorer-paths.ts";

assert.equal(parentExplorerPath("/workspace/src/app.ts"), "/workspace/src");
assert.equal(parentExplorerPath("C:\\workspace\\src\\app.ts"), "C:\\workspace\\src");
assert.equal(parentExplorerPath("/workspace/src/app.ts", 2), "/workspace");
