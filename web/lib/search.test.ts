import assert from "node:assert/strict";
import { test } from "node:test";
import { KIND } from "./kinds.ts";
import { TOWN_ZOOM, centerOf, isTown } from "./search.ts";

test("a town is told apart from every place that opens a card", () => {
  for (const size of ["city", "town", "village", "hamlet"]) assert.ok(isTown({ kind: size }));
  for (const kind of Object.keys(KIND)) assert.ok(!isTown({ kind }), kind);
});

test("a bigger town is seen from farther out", () => {
  assert.ok(TOWN_ZOOM.city < TOWN_ZOOM.town && TOWN_ZOOM.town < TOWN_ZOOM.village && TOWN_ZOOM.village < TOWN_ZOOM.hamlet);
});

test("the map's center is read only when both numbers are real places", () => {
  const read = (query: string) => centerOf(new URLSearchParams(query));
  assert.deepEqual(read("lon=-111.85&lat=40.55"), { lon: -111.85, lat: 40.55 });
  for (const query of ["", "lon=-111.85", "lon=&lat=", "lon=abc&lat=40", "lon=-200&lat=40", "lon=-111&lat=95"]) assert.equal(read(query), null, query);
});
