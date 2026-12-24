import assert from "node:assert/strict";
import { test } from "node:test";
import { resist, settle, sizesOf } from "./sheet.ts";

const SIZES = sizesOf(844, 2000);

test("a long card has three sizes that leave map showing", () => {
  assert.deepEqual(SIZES, { small: 80, medium: 304, full: 743 });
});

test("a short card is never taller than what is in it", () => {
  assert.deepEqual(sizesOf(844, 220), { small: 80, medium: 220, full: 220 });
});

test("a phone on its side keeps half its map", () => {
  assert.equal(sizesOf(375, 2000).medium, 188);
});

test("a slow drag settles on the nearest size", () => {
  assert.equal(settle(120, 0, SIZES), "small");
  assert.equal(settle(260, 0, SIZES), "medium");
  assert.equal(settle(650, 0, SIZES), "full");
});

test("a flick goes one size in its direction", () => {
  assert.equal(settle(280, -1, SIZES), "small");
  assert.equal(settle(320, 1, SIZES), "full");
  assert.equal(settle(700, -1, SIZES), "medium");
  assert.equal(settle(70, -1, SIZES), "small");
});

test("dragging past either end moves less than the finger", () => {
  assert.equal(resist(793, SIZES), 753);
  assert.equal(resist(30, SIZES), 70);
  assert.equal(resist(300, SIZES), 300);
});
