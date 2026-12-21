import assert from "node:assert/strict";
import { test } from "node:test";
import { boxAt, readGeometry, rowCount } from "../app/grid.ts";

const region = { x: 35 / 480, y: 24 / 960, w: 410 / 480, h: 912 / 960 };
const geometry = { type: "grid", ...region, columns: 4 };

test("chooses the nearest square by pixel height for each density", () => {
  for (const [width, height] of [
    [410, 912],
    [450, 900],
    [456, 803],
    [326, 912],
    [405, 900],
  ]) {
    const area = { w: width / 480, h: height / 960 };
    for (const columns of [2, 4, 8]) {
      const error = (n) => Math.abs(height / n - width / columns);
      const rows = rowCount(area, columns);
      assert.equal(error(rows), Math.min(...Array.from({ length: 24 }, (_, i) => error(i + 1))));
    }
  }
  assert.deepEqual(
    [2, 4, 8].map((c) => rowCount(region, c)),
    [5, 9, 18],
  );
});

test("ignores margins and projects the last box inside the detected phone", () => {
  assert.equal(boxAt(region, 8, 0, 0.5), null);
  const box = boxAt(region, 8, 0.92, 0.97);
  assert.ok(Math.abs(box.x + box.w - region.x - region.w) < 1e-9);
  assert.ok(Math.abs(box.y + box.h - region.y - region.h) < 1e-9);
});

test("distinguishes missing phones from invalid or unrelated messages", () => {
  assert.deepEqual(readGeometry(JSON.stringify(geometry)), { ...region, columns: 4 });
  assert.equal(readGeometry('{"type":"grid","missing":true}'), null);
  for (const delta of [{ x: -1 }, { h: 1 }, { w: 0.01 }, { columns: 20 }, { type: "note" }])
    assert.equal(readGeometry(JSON.stringify({ ...geometry, ...delta })), undefined);
  assert.equal(readGeometry("{"), undefined);
});
