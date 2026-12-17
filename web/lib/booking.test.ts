import assert from "node:assert/strict";
import { test } from "node:test";
import { badgeOf } from "./badges.ts";

const campground = (logo: string | null) => badgeOf({ id: "CG-0000001", kind: "campground", name: "Pine Flat", logo, facts: {} });

test("a campground wears the state's logo only when no park on the map can stand in for it", () => {
  assert.match(campground("UT")!, /^\/images\/state\//);
  assert.equal(campground(null), null);
});
