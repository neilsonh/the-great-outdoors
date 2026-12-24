import assert from "node:assert/strict";
import { test } from "node:test";
import { beside, boundsOf, hikeLine, hikeStats, permitLabel, sorted, timeText, type HikeLine } from "./hike.ts";

const MILE = 1609.344;
const hike = (values: Partial<HikeLine>): HikeLine => ({ trip: "out_and_back", trip_m: 4.4 * MILE, climb_m: 473, permit: false, ropes: false, ...values });

test("a hike row gives miles, climb and time", () => {
  assert.equal(hikeLine(hike({})), "4.4 mi round trip, 1,550 ft climb, 3 hr");
  assert.equal(hikeLine(hike({ trip: "loop", climb_m: null })), "4.4 mi loop");
  assert.equal(hikeLine(hike({ trip: null, trip_m: null, climb_m: null })), "Full trip not known");
});

test("steepness counts only the way up on a round trip", () => {
  const steepness = (h: HikeLine) => hikeStats(h).find((s) => s.label === "Steepness")?.value;
  assert.equal(steepness(hike({ trip_m: 4 * MILE, climb_m: 304.8 })), "500 ft/mi");
  assert.equal(steepness(hike({ trip: "one_way", trip_m: 4 * MILE, climb_m: 304.8 })), "250 ft/mi");
});

test("with no climb there is no time or steepness", () => {
  assert.deepEqual(hikeStats(hike({ climb_m: null })).map((s) => s.label), ["Round trip"]);
});

test("short times are minutes and long ones half hours", () => {
  assert.equal(timeText(0.2), "10 min");
  assert.equal(timeText(0.7), "40 min");
  assert.equal(timeText(3.2), "3 hr");
  assert.equal(timeText(3.4), "3.5 hr");
});

test("hikes sort by miles or climb, with unknown ones last", () => {
  const items = [
    { id: "none", hike: hike({ trip_m: null, climb_m: null }) },
    { id: "long", hike: hike({ trip_m: 9000, climb_m: 10 }) },
    { id: "canyon", hike: hike({ trip_m: 5000, climb_m: null }) },
    { id: "short", hike: hike({ trip_m: 1000, climb_m: 50 }) },
  ];
  const ids = (by: Parameters<typeof sorted>[1]) => sorted(items, by).map((i) => i.id);
  assert.deepEqual(ids("shortest"), ["short", "canyon", "long", "none"]);
  assert.deepEqual(ids("longest"), ["long", "canyon", "short", "none"]);
  assert.deepEqual(ids("climb").slice(0, 2), ["long", "short"]);
});

test("stepping through hikes stops at both ends", () => {
  assert.deepEqual(beside(["a", "b", "c"], "a"), { at: 1, of: 3, before: null, after: "b" });
  assert.deepEqual(beside(["a", "b", "c"], "c"), { at: 3, of: 3, before: "b", after: null });
  assert.equal(beside(["a"], "z"), null);
});

test("a hike's frame holds its whole path", () => {
  assert.deepEqual(boundsOf([[-113, 37.2], [-112.9, 37.1], [-112.95, 37.3]]), [-113, 37.1, -112.9, 37.3]);
});

test("a seasonal permit is named by its season and dates", () => {
  assert.equal(permitLabel("Angels Landing: Spring (Hikes on March 1 -- May 31)"), "Spring, March 1 to May 31");
  assert.equal(permitLabel("Angels Landing: Summer (Hikes on June 1 – August 31)"), "Summer, June 1 to August 31");
  assert.equal(permitLabel("The Subway Permits"), "The Subway Permits");
});
