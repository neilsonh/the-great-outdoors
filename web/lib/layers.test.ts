import assert from "node:assert/strict";
import { test } from "node:test";
import { avalancheSection, dayText, landSection, layersFrom, layersParam, roadSection, seasonText, snowSection } from "./layers.ts";

test("a shared link keeps the layers that were on", () => {
  const parks = ["national_parks", "monuments", "state_parks", "forests", "other_areas"];
  assert.deepEqual(layersFrom(null), parks);
  assert.deepEqual(layersFrom("none"), []);
  assert.deepEqual(layersFrom("snow,land,junk"), ["land", "snow"]);
  assert.equal(layersParam(layersFrom(null)), null);
  assert.equal(layersParam([]), "none");
  assert.deepEqual(layersFrom(layersParam(["roads", "state_parks"])), ["state_parks", "roads"]);
  assert.deepEqual(layersFrom("parks,snow"), [...parks, "snow"]);
});

test("seasons read as dates", () => {
  assert.equal(seasonText("04/01-11/30"), "Apr 1 to Nov 30");
  assert.equal(seasonText("01/01-10/11    10/22-12/31"), "Jan 1 to Oct 11, Oct 22 to Dec 31");
  assert.equal(seasonText("06/01-9/30"), null);
  assert.equal(dayText("2026-12-17"), "Dec 17, 2026");
});

test("a road says who can drive it and when", () => {
  const road = roadSection({ kind: "road", number: "772", name: null, vehicle: "high_clearance", seasonal: true, season: null });
  assert.equal(road.title, "Forest road 772");
  assert.deepEqual(road.rows.slice(1), [["Good for", "High clearance"], ["Open", "Part of the year, dates not listed"]]);
  assert.equal(roadSection({ kind: "trail", vehicle: "atv", seasonal: false }).rows.at(-1)![1], "All year");
});

test("danger and depth take their own colours", () => {
  assert.equal(avalancheSection({ level: -1, danger: "no rating" }).title, "No rating");
  assert.equal(avalancheSection({ level: 3, danger: "considerable", url: "javascript:x" }).url, undefined);
  assert.notEqual(snowSection({ depth: 11 }).color, snowSection({ depth: 12 }).color);
});

test("land named after the office that runs it is called by its owner, with the office as a row", () => {
  const land = (name: string | null) =>
    landSection({ fid: 1, owner: "blm", name, manager: "BLM", access: "OA", acres: 10, inside: [] });
  assert.equal(land("Richfield  Field Office").title, "BLM land");
  assert.deepEqual(land("Richfield  Field Office").rows.find(([label]) => label === "Field office"), ["Field office", "Richfield Field Office"]);
  assert.equal(land("National Public Lands").title, "BLM land");
  assert.equal(land("National Public Lands").rows.some(([label]) => label === "Field office"), false);
  assert.equal(land("The Hogback").title, "The Hogback");
  assert.equal(land(null).title, "BLM land");
});
