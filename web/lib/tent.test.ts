import assert from "node:assert/strict";
import { test } from "node:test";
import { tentScale } from "./tent.ts";

test("a tent starts as a dot, swells a little past full size and settles", () => {
  const steps = Array.from({ length: 101 }, (_, i) => tentScale(i / 100));
  assert.ok(steps[0] < 0.35);
  assert.equal(steps[100], 1);
  assert.ok(Math.max(...steps) > 1.03 && Math.max(...steps) < 1.25);
  assert.ok(Math.min(...steps) > 0.2);
});
