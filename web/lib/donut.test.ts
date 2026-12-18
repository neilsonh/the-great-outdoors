import assert from "node:assert/strict";
import { test } from "node:test";
import { countText, donutOf, donutParts, donutRadius } from "./donut.ts";

test("each climbing type gets its share of the ring, in order", () => {
  assert.deepEqual(
    donutParts([2, 0, 1, 1, 0]).map((p) => [p.start, p.share]),
    [[0, 0.5], [0.5, 0.25], [0.75, 0.25]],
  );
});

test("bigger groups get bigger donuts and short counts", () => {
  assert.ok(donutRadius(7329) > donutRadius(46));
  assert.equal(countText(7329), "7,329");
  assert.equal(countText(23456), "23k");
});

test("a route is a small dot with no number, a group shows its count", () => {
  assert.ok(donutOf("donut|1|0|0|0|0|1|route").size < donutOf("donut|1|0|0|0|0|1|group").size);
  assert.ok(decodeURIComponent(donutOf("donut|3|1|0|0|0|4|group").url).includes(">4<"));
  assert.ok(!decodeURIComponent(donutOf("donut|1|0|0|0|0|1|route").url).includes("<text"));
});

test("a crag with no routes listed is a small grey dot, not a zero", () => {
  assert.equal(donutOf("donut|0|0|0|0|0|0|group").size, donutOf("donut|1|0|0|0|0|1|route").size);
  assert.ok(!decodeURIComponent(donutOf("donut|0|0|0|0|0|0|group").url).includes("<text"));
});
