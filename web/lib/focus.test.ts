import assert from "node:assert/strict";
import { test } from "node:test";
import type { Feature } from "geojson";
import { fanOut } from "./focus.ts";

const at = (lon: number, lat: number): Feature => ({ type: "Feature", geometry: { type: "Point", coordinates: [lon, lat] }, properties: {} });
const offsets = (features: Feature[]) => fanOut(features).map((f) => (f.properties!.fan as string).split(",").map(Number) as [number, number]);

test("a campground alone on its spot stays put", () => {
  assert.deepEqual(offsets([at(-120, 40), at(-121, 40)]), [[0, 0], [0, 0]]);
});

test("campgrounds sharing one spot never cover each other", () => {
  for (const total of [2, 4, 7, 8, 30, 74]) {
    const all = offsets(Array.from({ length: total }, () => at(-120, 40)));
    all.forEach(([x, y], i) => all.slice(i + 1).forEach(([a, b]) => assert.ok(Math.hypot(x - a, y - b) > 24, `${total}`)));
  }
});
