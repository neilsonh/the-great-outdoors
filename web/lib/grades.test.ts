import assert from "node:assert/strict";
import { test } from "node:test";
import { gradeBand, gradeSpread, typeLabels } from "./grades.ts";

test("rope grades fall into number bands, letters and pluses ignored", () => {
  assert.equal(gradeBand("5.6", null), "≤5.7");
  assert.equal(gradeBand("5.10a", null), "5.10");
  assert.equal(gradeBand("5.9+", null), "5.9");
  assert.equal(gradeBand("5.14b", null), "5.13+");
});

test("boulder grades fall into pairs, wherever the source put them", () => {
  assert.equal(gradeBand(null, "V-easy"), "V0–1");
  assert.equal(gradeBand(null, "V3"), "V2–3");
  assert.equal(gradeBand("V2-3", null), "V2–3");
  assert.equal(gradeBand("5.10", "V5"), "V4–5");
  assert.equal(gradeBand(null, "V12"), "V8+");
});

test("an ungraded route is left out", () => {
  assert.equal(gradeBand(null, null), null);
  assert.equal(gradeBand("Easy Snow", null), null);
});

test("the spread shows only rope bands for a crag with no boulders", () => {
  const spread = gradeSpread([{ yds: "5.10a", v: null, count: 3 }, { yds: "5.8", v: null, count: 1 }]);
  assert.equal(spread.length, 7);
  assert.deepEqual(spread.find((s) => s.band === "5.10"), { band: "5.10", count: 3 });
});

test("route types read in a fixed order", () => {
  assert.equal(typeLabels(["sport", "trad"]), "Trad, Sport");
  assert.equal(typeLabels(null), "");
});
