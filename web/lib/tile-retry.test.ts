import assert from "node:assert/strict";
import { test } from "node:test";
import { setTimeout as sleep } from "node:timers/promises";
import { tileRetry, waitFor, type Health, type TileId } from "./tile-retry.ts";

const TILE = { z: 5, x: 6, y: 12 };

function setup(states: Health[], stillBroken = false) {
  const refreshed: [string, TileId[]][] = [];
  const down: boolean[] = [];
  const retry = tileRetry({
    refresh: (source, tiles) => {
      refreshed.push([source, tiles]);
      if (stillBroken) for (const tile of tiles) retry.fail(source, tile);
    },
    health: async () => (states.length > 1 ? states.shift()! : states[0]),
    onDown: (value) => down.push(value),
    wait: () => 1,
  });
  return { retry, refreshed, down };
}

test("a dropped tile is asked for again without blaming the database", async () => {
  const { retry, refreshed, down } = setup(["up"]);
  retry.fail("areas", TILE);
  retry.fail("areas", { ...TILE, x: 7 });
  await sleep(40);
  assert.deepEqual(refreshed, [["areas", [TILE, { ...TILE, x: 7 }]]]);
  assert.ok(!down.includes(true));
});

test("a database that is down is reported, then cleared when it returns", async () => {
  const { retry, refreshed, down } = setup(["down", "down", "up"]);
  retry.fail("areas", TILE);
  await sleep(60);
  assert.deepEqual(down, [true, true, false]);
  assert.equal(refreshed.length, 1);
});

test("an unreachable web server is not called a database problem", async () => {
  const { retry, refreshed, down } = setup(["unknown", "up"]);
  retry.fail("areas", TILE);
  await sleep(40);
  assert.deepEqual(down, [false]);
  assert.equal(refreshed.length, 1);
});

test("a tile that always fails is given up on", async () => {
  const { retry, refreshed } = setup(["up"], true);
  retry.fail("areas", TILE);
  await sleep(120);
  assert.equal(refreshed.length, 6);
});

test("nothing happens after stopping", async () => {
  const { retry, refreshed } = setup(["up"]);
  retry.fail("areas", TILE);
  retry.stop();
  await sleep(20);
  assert.equal(refreshed.length, 0);
});

test("waits grow to fifteen seconds", () => {
  assert.deepEqual([0, 1, 2, 3, 4, 9].map(waitFor), [1000, 2000, 4000, 8000, 15000, 15000]);
});
