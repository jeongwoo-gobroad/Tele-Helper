import assert from "node:assert/strict";
import test from "node:test";
import { deviceTap, readDevice } from "../app/device-control.ts";

test("device pictures only appear inside an active grant", () => {
  const packet = (state, image, version = 4) => JSON.stringify({ type: "device", state, image, version });
  for (const state of ["idle", "offline", "pending"]) {
    assert.deepEqual(readDevice(packet(state, "/9j/AA==")), { state, version: 4 });
  }
  assert.equal(readDevice(packet("active", "/9j/AA==")).image, "data:image/jpeg;base64,/9j/AA==");
  for (const bad of [packet("active", "https://example.org"), packet("idle", "", 0), packet("active", ""),
    packet("active", "/9j/" + "x".repeat(65000)), '{"type":"device"', '{"type":"grid"}'])
    assert.equal(readDevice(bad), undefined);
});

test("device taps carry the displayed revision and stay inside the app", () => {
  assert.deepEqual(deviceTap(8, .25, .9), { type: "device-tap", version: 8, x: .25, y: .9 });
  for (const x of [-.1, 1, NaN, Infinity]) assert.equal(deviceTap(2, x, 0), undefined);
});
