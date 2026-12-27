import assert from "node:assert/strict";
import { test } from "node:test";
import { modesFor } from "./kinds.ts";
import { trailMode, usesOf } from "./trail-use.ts";

const BOTH = { hiking: true, biking: true };
const BIKES = { hiking: false, biking: true };

test("a trail open to both takes the look of the activity being viewed", () => {
  assert.equal(trailMode(BOTH, ["biking"]), "biking");
  assert.equal(trailMode(BOTH, ["hiking", "biking"]), "hiking");
  assert.equal(trailMode(BIKES, ["hiking"]), "biking");
  assert.equal(trailMode({ hiking: true, biking: false }, ["biking"]), "hiking");
});

test("a trail lists every use it is open to", () => {
  assert.equal(usesOf(BOTH), "hiking, mountain biking");
  assert.equal(usesOf(BIKES), "mountain biking");
  assert.equal(usesOf({ hiking: false, biking: false }), null);
});

test("opening a trail turns on an activity that draws it", () => {
  assert.deepEqual(modesFor("trail", ["hiking"], BIKES), ["hiking", "biking"]);
  assert.deepEqual(modesFor("trail", ["camping"], BIKES), ["camping", "biking"]);
  assert.deepEqual(modesFor("trail", ["biking"], BOTH), ["biking"]);
  assert.deepEqual(modesFor("trail", ["camping"], BOTH), ["camping", "hiking"]);
});
