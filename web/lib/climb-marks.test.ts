import assert from "node:assert/strict";
import { test } from "node:test";
import { climbOf, climbRadius, countText } from "./climb-marks.ts";

test("bigger areas get bigger markers and short counts", () => {
  assert.ok(climbRadius(7329) > climbRadius(46));
  assert.equal(countText(7329), "7.3k");
  assert.equal(countText(946), "946");
  assert.equal(countText(23456), "23k");
});

test("an area shows its route count, a route is a small plain dot", () => {
  assert.ok(decodeURIComponent(climbOf("climb|4|group").url).includes(">4<"));
  assert.ok(!decodeURIComponent(climbOf("climb|1|route").url).includes("<text"));
  assert.ok(climbOf("climb|1|route").size < climbOf("climb|1|group").size);
});
