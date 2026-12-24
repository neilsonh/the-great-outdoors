import assert from "node:assert/strict";
import { test } from "node:test";
import { climbOf, gridLines, heightOf, startsHigh, pixelAt, sample, tilesFor, zoomFor } from "./elevation.ts";

test("terrarium colours decode to meters", () => {
  assert.equal(heightOf(128, 0, 0), 0);
  assert.equal(heightOf(130, 112, 128), 624.5);
});

test("a point lands in the tile the map would draw it in", () => {
  const p = pixelAt(-111.7078, 40.6172, 14);
  assert.equal(p.tile, "14/3108/6165");
  assert.ok(p.x >= 0 && p.x < 256 && p.y >= 0 && p.y < 256);
});

test("small wobbles in the ground do not count as climbing", () => {
  assert.equal(climbOf([100, 101, 100, 102, 101, 100]), 0);
  assert.equal(climbOf([100, 110, 105, 120]), 25);
});

test("a trail drawn from its high end is spotted, so its profile can be turned round", () => {
  assert.deepEqual(startsHigh([300, 200, 100]), true);
  assert.deepEqual(startsHigh([100, 300]), false);
});

test("long trails drop to a coarser zoom so a card never loads many tiles", () => {
  const short: [number, number][] = [[-111.72, 40.63], [-111.69, 40.61]];
  const long: [number, number][] = Array.from({ length: 200 }, (_, i) => [-120 + i * 0.05, 40 + i * 0.03]);
  assert.equal(zoomFor(short), 14);
  assert.ok(tilesFor(long, zoomFor(long)).size <= 16);
});

test("sampling between pixels blends their heights", () => {
  const data = new Uint8ClampedArray(256 * 256 * 4);
  for (let i = 0; i < 256 * 256; i++) data.set([128, i % 256 === 0 ? 0 : 10, 0, 255], i * 4);
  assert.equal(sample(data, 0.5, 0), 5);
});

test("grid lines sit on round numbers inside the range", () => {
  assert.deepEqual(gridLines(6210, 8930), [7000, 8000]);
  assert.deepEqual(gridLines(5009, 5419), [5200, 5400]);
});
