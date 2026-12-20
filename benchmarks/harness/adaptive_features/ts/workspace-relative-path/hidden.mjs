import assert from "node:assert/strict";
import { toRelativeExplorerPath } from "./explorer-paths.ts";

// POSIX matching, ancestors, roots, and case sensitivity.
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "/repo/app/", targetPath: "/repo/app" }),
  ".",
);
assert.equal(toRelativeExplorerPath({ workspaceRoot: "/repo/app", targetPath: "/repo" }), "..");
assert.equal(toRelativeExplorerPath({ workspaceRoot: "/repo/app", targetPath: "/" }), "../..");
assert.equal(toRelativeExplorerPath({ workspaceRoot: "/", targetPath: "/etc/hosts" }), "etc/hosts");
assert.equal(toRelativeExplorerPath({ workspaceRoot: "/", targetPath: "/" }), ".");
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "/Workspace/app", targetPath: "/workspace/app/src.ts" }),
  "../../workspace/app/src.ts",
);

// Dot segments and repeated separators on both absolute inputs.
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "/repo/src/..", targetPath: "/repo//lib/./a.ts" }),
  "lib/a.ts",
);
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "/repo", targetPath: "/repo/../etc/./hosts" }),
  "../etc/hosts",
);

// Windows drives compare roots and segments case-insensitively, and preserve target spelling.
assert.equal(
  toRelativeExplorerPath({
    workspaceRoot: "C:\\Work\\App",
    targetPath: "c:\\work\\app\\Src\\Index.ts",
  }),
  "Src/Index.ts",
);
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "C:/work/", targetPath: "C:\\work" }),
  ".",
);
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "C:\\work\\app", targetPath: "C:\\work" }),
  "..",
);
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "C:\\Work", targetPath: "d:\\Other\\..\\x\\y" }),
  "d:/x/y",
);

// Relative targets normalize lexically and keep leading parent segments.
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "/repo", targetPath: "../shared/./a/../b.ts" }),
  "../shared/b.ts",
);
assert.equal(toRelativeExplorerPath({ workspaceRoot: "/repo", targetPath: "." }), ".");
assert.equal(toRelativeExplorerPath({ workspaceRoot: "/repo", targetPath: "a/../.." }), "..");
assert.equal(toRelativeExplorerPath({ workspaceRoot: "/repo", targetPath: "../.." }), "../..");

// Empty-input handling.
assert.equal(toRelativeExplorerPath({ workspaceRoot: "   ", targetPath: "  ./a/../b  " }), "./a/../b");
assert.equal(toRelativeExplorerPath({ workspaceRoot: "/repo", targetPath: "   " }), "");

// Different path kinds or roots fall back to the normalized target.
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "/repo", targetPath: "C:\\work\\src" }),
  "C:/work/src",
);
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "C:\\work", targetPath: "/repo/src" }),
  "/repo/src",
);
assert.equal(
  toRelativeExplorerPath({ workspaceRoot: "work/app", targetPath: "/repo/src" }),
  "/repo/src",
);

// UNC roots match case-insensitively; a different share returns the normalized target.
assert.equal(
  toRelativeExplorerPath({
    workspaceRoot: "\\\\Server\\Share\\Work",
    targetPath: "\\\\server\\share\\work\\src\\a.ts",
  }),
  "src/a.ts",
);
assert.equal(
  toRelativeExplorerPath({
    workspaceRoot: "\\\\server\\share",
    targetPath: "\\\\server\\other\\dir\\..\\x",
  }),
  "//server/other/x",
);
