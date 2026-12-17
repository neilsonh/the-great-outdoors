import assert from "node:assert/strict";
import { test } from "node:test";
import { OWNERS, overviewAt, ownerOf } from "./land.ts";

test("wide views use the simplified land, close views the real outlines", () => {
  assert.deepEqual([4, 5, 6, 7, 8, 9, 10, 13].map(overviewAt), [5, 5, 7, 7, 9, 9, null, null]);
});

test("every owner has its own colour", () => {
  assert.equal(new Set(OWNERS.map((o) => o.color)).size, OWNERS.length);
  assert.equal(ownerOf("blm").label, "BLM");
});
