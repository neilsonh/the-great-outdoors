import assert from "node:assert/strict";
import { test } from "node:test";
import { LEVEL } from "./levels.ts";

test("the map fills in from the biggest places to the smallest", () => {
  const order = [LEVEL.nationalPark, LEVEL.statePark, LEVEL.monument, LEVEL.campground, LEVEL.trail, LEVEL.trailhead, LEVEL.campsite];
  assert.deepEqual([...order].sort((a, b) => a - b), order);
});
