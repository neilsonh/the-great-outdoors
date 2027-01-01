import assert from "node:assert/strict";
import { test } from "node:test";
import { setTimeout as sleep } from "node:timers/promises";
import { imageRetry } from "./image-retry.ts";

function setup(failures: number) {
  const drawn: string[] = [];
  let left = failures;
  const images = imageRetry(async (id) => {
    drawn.push(id);
    if (left-- > 0) throw new Error("failed to load");
  }, () => 1);
  return { images, drawn };
}

test("an image that fails to load is tried until it loads", async () => {
  const { images, drawn } = setup(3);
  images.ask("art|state|CA");
  await sleep(60);
  assert.equal(drawn.length, 4);
});

test("an image being loaded is not asked for twice", async () => {
  const { images, drawn } = setup(0);
  images.ask("art|state|CA");
  images.ask("art|state|CA");
  await sleep(10);
  assert.equal(drawn.length, 1);
});

test("an image the map has dropped is drawn again", async () => {
  const { images, drawn } = setup(0);
  images.ask("art|state|CA");
  await sleep(10);
  images.ask("art|state|CA");
  await sleep(10);
  assert.equal(drawn.length, 2);
});

test("nothing is tried after the map closes", async () => {
  const { images, drawn } = setup(Infinity);
  images.ask("art|state|CA");
  await sleep(10);
  images.stop();
  const before = drawn.length;
  await sleep(30);
  assert.equal(drawn.length, before);
});
