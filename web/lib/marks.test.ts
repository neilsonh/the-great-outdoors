import assert from "node:assert/strict";
import { test } from "node:test";
import { KIND, MODES } from "./kinds.ts";
import { MARKS, MARK_OF, MARK_ZOOM, discOf, discSvg } from "./marks.ts";

test("every symbol belongs to a kind the map knows and has a drawing", () => {
  for (const [kind, mark] of Object.entries(MARK_OF)) {
    assert.ok(KIND[kind], kind);
    assert.ok(MARKS[mark], mark);
    assert.ok(!discSvg(mark, "#123456").includes("INK"));
  }
  for (const mode of MODES) assert.ok(MARK_ZOOM[mode.id]);
});

test("lines and single sites keep no symbol", () => {
  for (const kind of ["trail", "ski_run", "campsite", "climbing_route"]) assert.equal(MARK_OF[kind], undefined);
});

test("a hollow disc draws its symbol in the mode's color", () => {
  assert.ok(discSvg("tent", "#2f6b4f", true).includes('fill="#2f6b4f"'));
  assert.ok(decodeURIComponent(discOf("mark|steam|#b7791f|solid").url).includes('stroke="#ffffff"'));
});
