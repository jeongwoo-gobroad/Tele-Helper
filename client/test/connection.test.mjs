import assert from "node:assert/strict";
import { test } from "node:test";
import { watchConnection } from "../app/connection.ts";

function call() {
  const pc = new EventTarget();
  const events = [];
  const stop = watchConnection(pc, (paused) => events.push(paused), () => events.push("end"));
  const change = (state) => {
    pc.connectionState = state;
    pc.dispatchEvent(new Event("connectionstatechange"));
  };
  change("connected");
  return { change, stop, events };
}

test("a brief outage pauses controls and resumes only the same call", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { change, events } = call();
  change("disconnected");
  t.mock.timers.tick(9_999);
  change("connected");
  t.mock.timers.tick(10_000);
  assert.deepEqual(events, [true, false]);
  change("disconnected");
  t.mock.timers.tick(10_000);
  change("connected");
  assert.deepEqual(events, [true, false, true, "end"]);
});

test("repeated disconnects cannot extend the deadline or close a new call", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const first = call();
  first.change("disconnected");
  t.mock.timers.tick(6_000);
  first.change("disconnected");
  t.mock.timers.tick(4_000);
  assert.deepEqual(first.events, [true, "end"]);
  const next = call();
  first.change("closed");
  t.mock.timers.tick(10_000);
  assert.deepEqual(first.events, [true, "end"]);
  assert.deepEqual(next.events, []);
});

test("manual hangup disarms the timer, terminal failures close immediately", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  for (const action of ["hangup", "failed", "closed"]) {
    const { change, events, stop } = call();
    change("disconnected");
    if (action === "hangup") stop();
    else change(action);
    const expected = action === "hangup" ? [true] : [true, "end"];
    assert.deepEqual(events, expected);
    change("connected");
    t.mock.timers.tick(15_000);
    assert.deepEqual(events, expected);
  }
});
