import assert from "node:assert/strict";
import { test } from "node:test";
import { feet, miles } from "./facts.ts";
import { KIND, MODES, colorOf, kindsAt, modeFor } from "./kinds.ts";

test("a mode shows only its own kinds, more of them as you zoom in", () => {
  assert.deepEqual(kindsAt(5, "skiing", false), ["ski_area"]);
  assert.deepEqual(kindsAt(5, "skiing", true), []);
  assert.deepEqual(kindsAt(12, "skiing", true), ["ski_run", "ski_lift"]);
});

test("every kind but parks belongs to a mode", () => {
  const covered = new Set(MODES.flatMap((m) => m.kinds));
  assert.deepEqual(Object.keys(KIND).filter((k) => !covered.has(k)), ["recreation_area"]);
});

test("opening a place switches to a mode that shows it", () => {
  assert.equal(modeFor("crag", "camping"), "climbing");
  assert.equal(modeFor("trail", "biking"), "biking");
  assert.equal(modeFor("recreation_area", "skiing"), "skiing");
  assert.equal(modeFor("permit", "camping"), "permits");
  assert.equal(modeFor("campground", "permits", true), "permits");
  assert.equal(modeFor("campground", "permits"), "camping");
});

test("a kind takes its mode's colour", () => {
  assert.equal(colorOf("campsite"), colorOf("campground"));
  assert.notEqual(colorOf("crag"), colorOf("trail"));
});

test("distances read in miles and feet", () => {
  assert.equal(miles(1609.344), "1.0 mi");
  assert.equal(miles(32186.88), "20 mi");
  assert.equal(feet(1000), "3,281 ft");
});
