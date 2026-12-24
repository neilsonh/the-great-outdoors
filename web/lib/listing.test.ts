import assert from "node:assert/strict";
import { test } from "node:test";
import type { Feature } from "geojson";
import { detailOf, listedIn, nearZoom, nounOf, standouts } from "./listing.ts";

const place = (properties: object): Feature => ({ type: "Feature", geometry: { type: "Point", coordinates: [0, 0] }, properties: { mode: "hiking", ...properties } });

test("a hiking list has trails, not trailheads, with unnamed ones last", () => {
  const items = listedIn("hiking", [place({ id: "a", kind: "trailhead", name: "Start" }), place({ id: "b", kind: "trail", name: null }), place({ id: "c", kind: "trail", name: "Rim" }), place({ id: "d", kind: "trail", name: "Loop", mode: "biking" })]);
  assert.deepEqual(items.map((i) => i.id), ["c", "b"]);
});

test("pieces that are not a hike stay out of the list", () => {
  assert.deepEqual(listedIn("hiking", [place({ id: "a", kind: "trail", name: "Exit", scrap: true })]), []);
});

test("a list row shows miles or routes", () => {
  assert.equal(detailOf({ id: "a", kind: "trail", name: "Rim", length_m: 5794 }), "3.6 mi");
  assert.equal(detailOf({ id: "a", kind: "crag", name: "Wall", count: 1 }), "1 route");
  assert.equal(detailOf({ id: "a", kind: "campground", name: "Camp", count: 0 }), "");
});

test("the map lists ski areas while a ski area lists its runs", () => {
  assert.equal(nounOf("skiing", 2, true), "ski areas");
  assert.equal(nounOf("skiing", 2), "ski runs");
});

test("the list starts where the map starts drawing", () => {
  assert.equal(nearZoom("hiking"), 10);
  assert.equal(nearZoom("camping"), 7);
});

test("only the first five popular places in a list keep the tag", () => {
  const items = [...Array(7)].map((_, i) => ({ id: i, popular: i !== 1 }));
  assert.deepEqual(standouts(items).filter((i) => i.popular).map((i) => i.id), [0, 2, 3, 4, 5]);
});
