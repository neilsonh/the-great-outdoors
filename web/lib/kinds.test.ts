import assert from "node:assert/strict";
import { test } from "node:test";
import { feet, miles } from "./facts.ts";
import { KIND, LINE_KINDS, POINT_KINDS, colorOf, kindsAt } from "./kinds.ts";

test("zoomed out shows only the big things", () => {
  assert.deepEqual(kindsAt(5, POINT_KINDS), ["recreation_area"]);
  assert.deepEqual(kindsAt(8, LINE_KINDS), []);
});

test("zoomed in shows everything", () => {
  assert.equal(kindsAt(14, [...POINT_KINDS, ...LINE_KINDS]).length, Object.keys(KIND).length);
});

test("a kind takes its activity's colour", () => {
  assert.equal(colorOf("campsite"), colorOf("campground"));
  assert.notEqual(colorOf("crag"), colorOf("trail"));
});

test("distances read in miles and feet", () => {
  assert.equal(miles(1609.344), "1.0 mi");
  assert.equal(miles(32186.88), "20 mi");
  assert.equal(feet(1000), "3,281 ft");
});
