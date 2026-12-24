import assert from "node:assert/strict";
import { test } from "node:test";
import { feet, miles } from "./facts.ts";
import { KIND, MODES, VERY_HARD, colorOf, kindsAt, modesFor, modesOf, toggled } from "./kinds.ts";

test("a mode shows only its own kinds, more of them as you zoom in", () => {
  assert.deepEqual(kindsAt(6, "skiing", false), ["ski_area"]);
  assert.deepEqual(kindsAt(6, "skiing", true), []);
  assert.deepEqual(kindsAt(12, "skiing", true), ["ski_run", "ski_lift"]);
});

test("every kind but parks belongs to a mode", () => {
  const covered = new Set(MODES.flatMap((m) => m.kinds));
  assert.deepEqual(Object.keys(KIND).filter((k) => !covered.has(k)), ["recreation_area"]);
});

test("opening a place adds the activity that shows it", () => {
  assert.deepEqual(modesFor("crag", ["camping"]), ["camping", "climbing"]);
  assert.deepEqual(modesFor("trail", ["biking"]), ["biking"]);
  assert.deepEqual(modesFor("recreation_area", ["skiing"]), ["skiing"]);
});

test("activities switch on and off, but the last one stays on", () => {
  assert.deepEqual(toggled(["hiking"], "camping"), ["camping", "hiking"]);
  assert.deepEqual(toggled(["camping", "hiking"], "camping"), ["hiking"]);
  assert.deepEqual(toggled(["hiking"], "hiking"), ["hiking"]);
});

test("a link can ask for several activities", () => {
  assert.deepEqual(modesOf("hiking,camping,nonsense"), ["camping", "hiking"]);
  assert.deepEqual(modesOf(null), ["camping"]);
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

test("biking trails rated 5 or 6 are very hard, shown as a double black line", () => {
  assert.deepEqual(VERY_HARD, ["5", "6"]);
  assert.deepEqual(
    MODES.find((m) => m.id === "biking")!.legend.find((l) => l.mark === "double"),
    { mark: "double", label: "Very hard", color: "hard" },
  );
});
