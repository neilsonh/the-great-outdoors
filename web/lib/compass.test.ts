import assert from "node:assert/strict";
import { test } from "node:test";
import { turnOf } from "./compass.ts";

test("the needle turns against the map so it keeps pointing north", () => {
  assert.equal(turnOf(90, 0), "rotateX(0deg) rotateZ(-90deg)");
  assert.equal(turnOf(-45, 60), "rotateX(42deg) rotateZ(45deg)");
});
