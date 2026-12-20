import assert from "node:assert/strict";
import { parentExplorerPath } from "./explorer-paths.ts";

// Trailing and repeated separators are ignored before navigating.
assert.equal(parentExplorerPath("/workspace/src/", 1), "/workspace");
assert.equal(parentExplorerPath("src/app/", 1), "src");
assert.equal(parentExplorerPath("C:\\work\\src\\", 1), "C:\\work");
assert.equal(parentExplorerPath("\\\\srv\\share\\dir\\sub\\", 1), "\\\\srv\\share\\dir");

// Clamping at roots and excess steps.
assert.equal(parentExplorerPath("/", 1), "/");
assert.equal(parentExplorerPath("/workspace", 3), "/");
assert.equal(parentExplorerPath("C:\\work", 5), "C:\\");
assert.equal(parentExplorerPath("C:/work/src", 3), "C:/");
assert.equal(parentExplorerPath("\\\\server\\share\\dir\\sub", 5), "\\\\server\\share");
assert.equal(parentExplorerPath("\\\\server\\share", 1), "\\\\server\\share");

// Relative clamping and normalized steps=0 output.
assert.equal(parentExplorerPath("src/app.ts", 5), ".");
assert.equal(parentExplorerPath("single", 1), ".");
assert.equal(parentExplorerPath("single", 0), "single");
assert.equal(parentExplorerPath("", 1), ".");
assert.equal(parentExplorerPath("a//b//", 0), "a/b");
assert.equal(parentExplorerPath("/work//src/", 0), "/work/src");
assert.equal(parentExplorerPath("C:/work/src/", 0), "C:/work/src");
assert.equal(parentExplorerPath("C:\\", 0), "C:\\");

// Mixed separators follow the root separator style.
assert.equal(parentExplorerPath("C:/work\\src/module.ts", 1), "C:/work/src");
assert.equal(parentExplorerPath("C:\\work/src\\module.ts", 1), "C:\\work\\src");
assert.equal(parentExplorerPath("/work\\src/app.ts", 1), "/work/src");
assert.equal(parentExplorerPath("src\\components\\App.tsx", 1), "src\\components");
assert.equal(parentExplorerPath("src\\components\\App.tsx", 2), "src");
assert.equal(parentExplorerPath("\\\\srv/share\\dir\\file", 1), "\\\\srv\\share\\dir");

// Dot segments are ordinary names.
assert.equal(parentExplorerPath("./a/b", 1), "./a");
assert.equal(parentExplorerPath("a/./b", 2), "a");
assert.equal(parentExplorerPath("../a", 1), "..");
assert.equal(parentExplorerPath("../a", 2), ".");
assert.equal(parentExplorerPath("a/../b", 1), "a/..");

// Invalid steps values throw RangeError.
for (const bad of [-1, 1.5, Number.NaN, Number.POSITIVE_INFINITY, "2"]) {
  assert.throws(() => parentExplorerPath("/a/b", bad), RangeError);
}
