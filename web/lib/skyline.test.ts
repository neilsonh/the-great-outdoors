import assert from "node:assert/strict";
import { test } from "node:test";
import { ridgePaths, ridgesOf, scenePoints, sceneWidthKm } from "./skyline.ts";

test("a scene looks north, from the far ridge to the near one", () => {
  const points = scenePoints(-111.7, 40.6, 20);
  assert.ok(points[0][1] > points[points.length - 1][1]);
  assert.ok(points[0][0] < -111.7 && points[100][0] > -111.7);
});

test("a big park gets a wider scene, within limits", () => {
  assert.equal(sceneWidthKm(null, 40), 14);
  assert.equal(sceneWidthKm([-120, 35, -110, 45], 40), 70);
});

test("flat land stays flat instead of being stretched into mountains", () => {
  const heights = scenePoints(-98, 38, 14).map((_, i) => 400 + (i % 5));
  const ys = ridgePaths(ridgesOf(heights))[0].match(/,([\d.]+)/g)!.map((y) => Number(y.slice(1)));
  assert.ok(Math.max(...ys) - Math.min(...ys) < 2);
});
