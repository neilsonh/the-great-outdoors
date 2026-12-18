import assert from "node:assert/strict";
import { test } from "node:test";
import { BADGE_IMAGE, FRAMES, SCENES, badgeSvg, sceneOfPark, sceneOfSkiArea, unreadableStateLogo, type Frame } from "./badges.ts";

test("a famous park gets its own picture", () => {
  assert.equal(sceneOfPark("Yosemite National Park", "national"), "halfdome");
  assert.equal(sceneOfPark("Glacier Bay National Park & Preserve", "national"), "glacier");
  assert.equal(sceneOfPark("Crater Lake National Park", "national"), "lake");
});

test("any other park is drawn from the words in its name", () => {
  assert.equal(sceneOfPark("Dead Horse Point State Park", "state"), "pines");
  assert.equal(sceneOfPark("Starved Rock State Park", "state"), "pines");
  assert.equal(sceneOfPark("Monarch State Park", "state"), "pines");
  assert.equal(sceneOfPark("Niagara Falls State Park", "state"), "falls");
});

test("a ski area's picture grows with its height", () => {
  assert.deepEqual([60, 300, 900].map((v) => sceneOfSkiArea(v, false)), ["hill", "slope", "summit"]);
  assert.equal(sceneOfSkiArea(900, true), "nordic");
});

test("every picture the map can ask for exists", () => {
  const asked = JSON.stringify(BADGE_IMAGE).match(/badge\|[a-z]+\|[a-z]+/g)!;
  for (const id of asked) {
    const [, frame, scene] = id.split("|");
    assert.ok(FRAMES[frame as Frame] && SCENES[scene], id);
    assert.ok(badgeSvg(frame as Frame, scene).includes("<svg"));
  }
});

test("a state logo that is mostly white with small lettering gives way to a park badge", () => {
  const side = 10;
  const paint = (inked: (i: number) => boolean) => {
    const pixels = new Uint8ClampedArray(side * side * 4);
    for (let i = 0; i < side * side; i++) pixels.set(inked(i) ? [30, 90, 40, 255] : [255, 255, 255, 255], i * 4);
    return pixels;
  };
  assert.equal(unreadableStateLogo("art|state|CA", paint(() => true), side), false);
  assert.equal(unreadableStateLogo("art|state|AZ", paint((i) => i % 10 === 5), side), true);
  assert.equal(unreadableStateLogo("art|national|RA-1", paint(() => false), side), false);
});
