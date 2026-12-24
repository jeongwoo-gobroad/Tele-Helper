import assert from "node:assert/strict";
import { test } from "node:test";
import { boxAt, markForFrame, readGeometry, rowCount, sameFrame } from "../app/grid.ts";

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

test("allows a landscape camera frame while keeping letterbox margins unclickable", () => {
  const wide = { type: "grid", x: 12 / 480, y: 352 / 960, w: 456 / 480, h: 256 / 960, columns: 4 };
  assert.equal(readGeometry(JSON.stringify(wide)), undefined);
  const camera = readGeometry(JSON.stringify({ ...wide, fullFrame: true, revision: 0 }));
  assert.equal(camera.fullFrame, true);
  assert.equal(rowCount(camera, camera.columns), 2);
  assert.equal(boxAt(camera, 4, 0.5, 0.1), null);
  const box = boxAt(camera, 4, 0.9, 0.6);
  assert.ok(Math.abs(box.x + box.w - 468 / 480) < 1e-9);
  assert.ok(Math.abs(box.y + box.h - 608 / 960) < 1e-9);
  for (const change of [{ fullFrame: 1 }, { fullFrame: "true" }, { revision: -1 }, { revision: "1" },
    { revision: null }, { revision: 1.5 }, { revision: 2 ** 53 }, { w: 0.00001 }])
    assert.equal(readGeometry(JSON.stringify({ ...wide, fullFrame: true, ...change })), undefined);
});

test("clears marks on frame switches and tags new marks, including revision zero", () => {
  const legacy = readGeometry(JSON.stringify(geometry));
  const current = readGeometry(JSON.stringify({ ...geometry, revision: 0, fullFrame: false }));
  assert.ok(sameFrame(legacy, { ...legacy, columns: 8 }));
  assert.ok(sameFrame(current, { ...current, columns: 2 }));
  for (const next of [null, legacy, { ...current, revision: 1 }, { ...current, fullFrame: true }])
    assert.equal(sameFrame(current, next), false);

  for (const mark of [
    { type: "clear" },
    { type: "point", x: 0.5, y: 0.3 },
    { type: "box", ...boxAt(current, 4, 0.5, 0.3) },
  ]) {
    assert.deepEqual(markForFrame(legacy, mark), mark);
    assert.deepEqual(markForFrame(current, mark), { ...mark, revision: 0 });
  }
});
