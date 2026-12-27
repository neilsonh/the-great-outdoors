import assert from "node:assert/strict";
import { test } from "node:test";
import { KIND } from "./kinds.ts";
import { TOWN_ZOOM, isTown } from "./search.ts";

test("a town is told apart from every place that opens a card", () => {
  for (const size of ["city", "town", "village", "hamlet"]) assert.ok(isTown({ kind: size }));
  for (const kind of Object.keys(KIND)) assert.ok(!isTown({ kind }), kind);
});

test("a bigger town is seen from farther out", () => {
  assert.ok(TOWN_ZOOM.city < TOWN_ZOOM.town && TOWN_ZOOM.town < TOWN_ZOOM.village && TOWN_ZOOM.village < TOWN_ZOOM.hamlet);
});
