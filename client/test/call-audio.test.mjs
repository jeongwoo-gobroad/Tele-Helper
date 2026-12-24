import assert from "node:assert/strict";
import { setImmediate as tick } from "node:timers/promises";
import { test } from "node:test";
import { openCallAudio } from "../app/call-audio.ts";

class Track extends EventTarget {
  enabled = true;
  muted = false;
  readyState = "live";
  constructor(id) {
    super();
    this.id = id;
  }
  getSettings() { return { deviceId: this.id }; }
  stop() { this.readyState = "ended"; }
  signal(event) {
    if (event === "ended") this.stop();
    this.muted = event === "mute";
    this.dispatchEvent(new Event(event));
  }
}

class Stream {
  constructor(tracks) { this.tracks = tracks; }
  getTracks() { return this.tracks; }
  getAudioTracks() { return this.tracks; }
}

function setup(t, { capture, play, replace, output, stats, volume = 1 } = {}) {
  const local = new Track("primary");
  const remote = new Track("remote");
  remote.muted = true;
  const devices = Object.assign(new EventTarget(), {
    getUserMedia: t.mock.fn(capture ?? (async () => new Stream([local]))),
    enumerateDevices: t.mock.fn(async () => [
      { kind: "audioinput", deviceId: "" },
      { kind: "audioinput", deviceId: "primary", label: "내장" },
      { kind: "audioinput", deviceId: "usb", label: "" },
      { kind: "audiooutput", deviceId: "speaker" },
    ]),
  });
  const player = Object.assign(new EventTarget(), {
    muted: true, paused: true, volume,
    play: t.mock.fn(async () => {
      await play?.();
      player.paused = false;
    }),
    pause() {
      player.paused = true;
      player.dispatchEvent(new Event("pause"));
    },
  });
  if (output) {
    player.sinkId = "";
    player.setSinkId = t.mock.fn(async (id) => {
      await output(id);
      player.sinkId = id;
    });
  }
  const sender = { replaceTrack: t.mock.fn(replace ?? (async () => {})) };
  const pc = {
    connectionState: "connected",
    addTransceiver: t.mock.fn(() => ({ sender, receiver: { track: remote } })),
  };
  if (stats) pc.getStats = t.mock.fn(stats);
  const states = [];
  globalThis.MediaStream = Stream;
  navigator.mediaDevices = devices;
  const audio = openCallAudio(pc, player, (state) => states.push(state));
  t.after(() => {
    audio.close();
    delete globalThis.MediaStream;
    delete navigator.mediaDevices;
  });
  return { audio, pc, player, local, remote, devices, sender, states, status: () => states.at(-1) };
}

test("starts receiving on the connect click before microphone permission settles", async (t) => {
  const permission = Promise.withResolvers();
  const { pc, audio, player, local, remote, devices, sender, status } = setup(t, {
    capture: () => permission.promise,
  });
  assert.deepEqual(pc.addTransceiver.mock.calls[0].arguments, ["audio", { direction: "sendrecv" }]);
  assert.equal(player.play.mock.callCount(), 1);
  assert.equal(player.muted, false);
  assert.deepEqual(player.srcObject.getTracks(), [remote]);
  assert.equal(status().pending, true);
  assert.equal(status().enabled, false);
  const [request] = devices.getUserMedia.mock.calls[0].arguments;
  assert.deepEqual(request, { audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  audio.receive(remote);
  remote.signal("unmute");
  await tick();
  assert.equal(status().playback, "playing");
  permission.resolve(new Stream([local]));
  await audio.ready;
  assert.equal(sender.replaceTrack.mock.calls[0].arguments[0], local);
  assert.equal(status().enabled, true);
  assert.equal(status().input, "primary");
  assert.deepEqual(status().choices, [{ id: "primary", name: "내장" }, { id: "usb", name: "마이크 2" }]);
  assert.equal(pc.addTransceiver.mock.callCount(), 1);
});

test("recovers denied microphone permission on the same outgoing sender", async (t) => {
  let denied = true;
  const { audio, local, remote, pc, sender, status } = setup(t, {
    capture: async () => {
      if (denied) throw new DOMException("", "NotAllowedError");
      return new Stream([local]);
    },
  });
  await audio.ready;
  assert.match(status().warning, /허용/);
  assert.equal(status().pending, false);
  assert.equal(status().enabled, false);
  assert.equal(sender.replaceTrack.mock.callCount(), 0);
  remote.signal("unmute");
  await tick();
  assert.equal(status().playback, "playing");
  denied = false;
  audio.toggle();
  await tick();
  assert.equal(status().warning, "");
  assert.equal(status().enabled, true);
  assert.equal(sender.replaceTrack.mock.calls[0].arguments[0], local);
  assert.equal(pc.addTransceiver.mock.callCount(), 1);
});

test("keeps mute changes through microphone replacement and reports unplugged inputs", async (t) => {
  const switching = Promise.withResolvers();
  const usb = new Track("usb");
  const { audio, devices, local, status } = setup(t, {
    replace: (track) => track === usb ? switching.promise : Promise.resolve(),
  });
  await audio.ready;
  devices.getUserMedia.mock.mockImplementation(async () => new Stream([usb]));
  const pending = audio.capture("usb");
  await tick();
  assert.deepEqual(devices.getUserMedia.mock.calls[1].arguments[0].audio.deviceId, { exact: "usb" });
  assert.equal(usb.enabled, false);
  audio.toggle();
  assert.equal(local.enabled, false);
  switching.resolve();
  await pending;
  assert.equal(local.readyState, "ended");
  assert.equal(status().input, "usb");
  assert.equal(usb.enabled, false);
  audio.toggle();
  assert.equal(usb.enabled, true);
  usb.signal("mute");
  assert.match(status().warning, /신호/);
  usb.signal("unmute");
  assert.equal(status().warning, "");
  devices.enumerateDevices.mock.mockImplementation(async () => []);
  devices.dispatchEvent(new Event("devicechange"));
  await tick();
  assert.deepEqual(status().choices, []);
  usb.signal("ended");
  assert.equal(status().enabled, false);
  assert.match(status().warning, /끊겼/);
});

test("failed replacement releases the new microphone and keeps the previous one", async (t) => {
  const { audio, devices, sender, local, status } = setup(t);
  await audio.ready;
  const usb = new Track("usb");
  devices.getUserMedia.mock.mockImplementation(async () => new Stream([usb]));
  sender.replaceTrack.mock.mockImplementation(async () => { throw new Error(); });
  await audio.capture("usb");
  assert.equal(local.readyState, "live");
  assert.equal(usb.readyState, "ended");
  assert.equal(status().input, "primary");
  assert.match(status().warning, /이전 장치/);
});

test("recovers from repeat autoplay rejection, pause and remote packet interruption", async (t) => {
  let blocked = true;
  const { audio, player, remote, status } = setup(t, {
    play: async () => { if (blocked) throw new DOMException("", "NotAllowedError"); },
  });
  await audio.ready;
  remote.signal("unmute");
  await tick();
  assert.equal(status().playback, "blocked");
  await audio.play();
  assert.equal(status().playback, "blocked");
  blocked = false;
  await audio.play();
  assert.equal(status().playback, "playing");
  player.pause();
  assert.equal(status().playback, "blocked");
  await audio.play();
  remote.signal("mute");
  assert.equal(status().playback, "waiting");
  remote.signal("unmute");
  await tick();
  assert.equal(status().playback, "playing");
  remote.signal("ended");
  assert.equal(status().playback, "ended");
});

test("closing during a permission prompt stops late tracks and detaches listeners", async (t) => {
  const permission = Promise.withResolvers();
  const { audio, player, remote, local, states, devices } = setup(t, { capture: () => permission.promise });
  const lists = devices.enumerateDevices.mock.callCount();
  audio.close();
  const count = states.length;
  permission.resolve(new Stream([local]));
  remote.signal("unmute");
  devices.dispatchEvent(new Event("devicechange"));
  await audio.ready;
  await tick();
  assert.equal(local.readyState, "ended");
  assert.equal(player.srcObject, null);
  assert.equal(player.play.mock.callCount(), 1);
  assert.equal(devices.enumerateDevices.mock.callCount(), lists);
  assert.equal(states.length, count);
});

test("detects a silent or failed player and repairs playback only on explicit retry", async (t) => {
  const { audio, player, remote, status, states } = setup(t, { volume: 0 });
  await audio.ready;
  remote.signal("unmute");
  await tick();
  assert.equal(status().playback, "blocked");
  assert.equal(player.volume, 0);
  await audio.play();
  assert.equal(player.volume, 1);
  assert.equal(status().playback, "playing");
  player.muted = true;
  player.dispatchEvent(new Event("volumechange"));
  assert.equal(status().playback, "blocked");
  remote.signal("unmute");
  assert.equal(player.muted, true);
  await audio.play();
  assert.equal(player.muted, false);
  const failed = player.srcObject;
  player.dispatchEvent(new Event("error"));
  assert.equal(status().playback, "blocked");
  await audio.play();
  assert.notEqual(player.srcObject, failed);
  assert.deepEqual(player.srcObject.getTracks(), [remote]);
  assert.equal(status().playback, "playing");
  audio.close();
  const count = states.length;
  player.dispatchEvent(new Event("error"));
  assert.equal(states.length, count);
});

test("switches speakers without a new connection, reports denied and disconnected outputs", async (t) => {
  const { audio, devices, pc, local, player, status } = setup(t, {
    output: async (id) => { if (id === "denied") throw new DOMException("", "NotAllowedError"); },
  });
  await audio.ready;
  await tick();
  assert.deepEqual(status().speakers, [{ id: "speaker", name: "스피커 1" }]);
  await audio.selectOutput("speaker");
  assert.equal(status().output, "speaker");
  await audio.selectOutput("denied");
  assert.match(status().outputWarning, /출력/);
  assert.equal(status().output, "speaker");
  assert.equal(status().routing, false);
  devices.enumerateDevices.mock.mockImplementation(async () => []);
  devices.dispatchEvent(new Event("devicechange"));
  await tick();
  assert.match(status().outputWarning, /끊겼/);
  assert.equal(player.setSinkId.mock.callCount(), 2);
  await audio.selectOutput("");
  assert.equal(player.sinkId, "");
  assert.equal(status().outputWarning, "");
  assert.equal(local.readyState, "live");
  assert.equal(pc.addTransceiver.mock.callCount(), 1);
});

test("browsers without output selection or stats keep the regular audio path", async (t) => {
  const { audio, remote, status } = setup(t);
  await audio.ready;
  remote.signal("unmute");
  await tick();
  assert.deepEqual(status().speakers, []);
  assert.equal(status().receiving, "unknown");
  assert.equal(status().sending, "unknown");
  assert.equal(status().playback, "playing");
  assert.equal(status().enabled, true);
});

function savedDevices(t) {
  const previous = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  const entries = new Map();
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: {
      setItem: (key, value) => entries.set(key, value),
      getItem: (key) => entries.get(key),
      removeItem: (key) => entries.delete(key),
    },
  });
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, "localStorage", previous);
    else delete globalThis.localStorage;
  });
  return entries;
}

test("remembers only successful, explicit browser device choices between calls", async (t) => {
  const saved = savedDevices(t);
  const output = async () => {};
  const first = setup(t, { output });
  await first.audio.ready;
  assert.equal(saved.size, 0);
  first.devices.getUserMedia.mock.mockImplementation(async () => new Stream([new Track("usb")]));
  await first.audio.capture("usb");
  await first.audio.selectOutput("speaker");
  await first.audio.capture("invalid");
  first.audio.close();
  assert.deepEqual([...saved.values()], ["usb", "speaker"]);
  const next = setup(t, { output, capture: async () => new Stream([new Track("usb")]) });
  await next.audio.ready;
  assert.deepEqual(next.devices.getUserMedia.mock.calls[0].arguments[0].audio.deviceId, { exact: "usb" });
  assert.equal(next.player.sinkId, "speaker");
  assert.equal(next.status().input, "usb");
  await next.audio.selectOutput("");
  assert.deepEqual([...saved.values()], ["usb"]);
});

test("missing saved devices neither publish a fallback microphone nor play over another speaker", async (t) => {
  const saved = savedDevices(t);
  saved.set("tele-helper.audio.input", "gone");
  saved.set("tele-helper.audio.output", "missing");
  const { audio, status, local, remote, player, sender, devices } = setup(t, {
    output: async (id) => { if (id) throw new DOMException("", "NotFoundError"); },
  });
  remote.signal("unmute");
  await audio.ready;
  assert.equal(local.readyState, "ended");
  assert.equal(status().enabled, false);
  assert.match(status().warning, /다시 선택/);
  assert.match(status().outputWarning, /다른 스피커/);
  assert.equal(sender.replaceTrack.mock.callCount(), 0);
  assert.equal(player.play.mock.callCount(), 0);
  devices.getUserMedia.mock.mockImplementation(async () => { throw new DOMException("", "OverconstrainedError"); });
  audio.toggle();
  await tick();
  assert.deepEqual(devices.getUserMedia.mock.calls[1].arguments[0].audio.deviceId, { exact: "gone" });
  assert.equal(sender.replaceTrack.mock.callCount(), 0);
  devices.getUserMedia.mock.mockImplementation(async () => new Stream([new Track("usb")]));
  await audio.capture("usb");
  await audio.selectOutput("");
  assert.equal(status().input, "usb");
  assert.equal(status().output, "");
  assert.equal(player.play.mock.callCount(), 1);
  assert.deepEqual([...saved.values()], ["usb"]);
});

test("a chosen communications alias is pinned to its matching physical microphone", async (t) => {
  const saved = savedDevices(t);
  const { audio, devices, status } = setup(t);
  await audio.ready;
  devices.enumerateDevices.mock.mockImplementation(async () => [
    { kind: "audioinput", deviceId: "default", groupId: "pc" },
    { kind: "audioinput", deviceId: "communications", groupId: "headset" },
    { kind: "audiooutput", deviceId: "headphones", groupId: "headset" },
    { kind: "audioinput", deviceId: "internal", groupId: "pc" },
    { kind: "audioinput", deviceId: "usb", groupId: "headset" },
  ]);
  devices.dispatchEvent(new Event("devicechange"));
  await tick();
  devices.getUserMedia.mock.mockImplementation(async () => new Stream([new Track("usb")]));
  await audio.capture("communications");
  assert.equal(status().input, "usb");
  assert.deepEqual(devices.getUserMedia.mock.calls[1].arguments[0].audio.deviceId, { exact: "usb" });
  assert.deepEqual([...saved.values()], ["usb"]);
});

test("manual recovery reattaches the receiver and reopens only the same active microphone", async (t) => {
  const saved = savedDevices(t);
  const { audio, player, sender, remote, devices, local, status } = setup(t);
  await audio.ready;
  remote.signal("unmute");
  await tick();
  const previous = player.srcObject;
  const next = new Track("primary");
  devices.getUserMedia.mock.mockImplementation(async () => new Stream([next]));
  player.muted = true;
  await audio.reconnect();
  assert.equal(player.muted, false);
  assert.notEqual(player.srcObject, previous);
  assert.deepEqual(player.srcObject.getTracks(), [remote]);
  assert.equal(status().playback, "playing");
  assert.deepEqual(devices.getUserMedia.mock.calls[1].arguments[0].audio.deviceId, { exact: "primary" });
  assert.equal(sender.replaceTrack.mock.calls[1].arguments[0], next);
  assert.equal(local.readyState, "ended");
  assert.equal(saved.size, 0);
  audio.toggle();
  await audio.reconnect();
  assert.equal(next.enabled, false);
  audio.toggle();
  next.signal("mute");
  await audio.reconnect();
  next.signal("ended");
  await audio.reconnect();
  assert.equal(devices.getUserMedia.mock.callCount(), 2);
  assert.equal(status().enabled, false);
});

test("manual recovery never retries denied microphone permission", async (t) => {
  const { audio, devices, sender, remote, status } = setup(t, {
    capture: async () => { throw new DOMException("", "NotAllowedError"); },
  });
  await audio.ready;
  remote.signal("unmute");
  await audio.reconnect();
  assert.equal(status().playback, "playing");
  assert.equal(status().enabled, false);
  assert.equal(devices.getUserMedia.mock.callCount(), 1);
  assert.equal(sender.replaceTrack.mock.callCount(), 0);
});

function meterClock(t) {
  let sample;
  const timer = {};
  t.mock.method(globalThis, "setInterval", (fn, ms) => {
    assert.equal(ms, 600);
    sample = fn;
    return timer;
  });
  t.mock.method(globalThis, "clearInterval", (id) => {
    assert.equal(timer, id);
    sample = null;
  });
  return () => sample;
}

test("tracks sound independently of playback, quiet packets, stalled audio and recovery", async (t) => {
  const clock = meterClock(t);
  let packets = 10, input = 0, output = 0;
  const { audio, status, remote, player } = setup(t, {
    stats: async () => [
      { type: "media-source", kind: "audio", trackIdentifier: "primary",
        totalAudioEnergy: output, totalSamplesDuration: packets / 50 },
      { type: "outbound-rtp", kind: "audio", packetsSent: packets },
      { type: "inbound-rtp", kind: "audio", packetsReceived: packets,
        totalAudioEnergy: input, totalSamplesDuration: packets / 50 },
      { type: "inbound-rtp", kind: "video", packetsReceived: 900 },
    ],
  });
  await audio.ready;
  remote.signal("unmute");
  await clock()();
  packets += 30;
  input += .01;
  player.pause();
  await clock()();
  assert.equal(status().sending, "quiet");
  assert.equal(status().receiving, "active");
  assert.equal(status().playback, "blocked");
  await audio.play();
  output += .03;
  packets += 30;
  await clock()();
  assert.equal(status().sending, "active");
  assert.equal(status().receiving, "quiet");
  assert.equal(status().playback, "playing");
  for (let i = 0; i < 5; i++) await clock()();
  assert.equal(status().sending, "missing");
  assert.equal(status().receiving, "missing");
  packets += 30;
  input += .04;
  await clock()();
  assert.equal(status().receiving, "active");
  audio.close();
  assert.equal(clock(), null);
});

test("video alone warns of missing audio and a late stats response cannot revive a closed call", async (t) => {
  const clock = meterClock(t);
  const { pc, status, audio, states } = setup(t, {
    stats: async () => [{ type: "inbound-rtp", kind: "video", packetsReceived: 2 }],
  });
  await audio.ready;
  await tick();
  for (let i = 0; i < 5; i++) await clock()();
  assert.equal(status().receiving, "missing");
  pc.getStats.mock.mockImplementation(async () => { throw new Error(); });
  await clock()();
  assert.equal(status().receiving, "unknown");
  const late = Promise.withResolvers();
  pc.getStats.mock.mockImplementation(() => late.promise);
  const checking = clock()();
  audio.close();
  const count = states.length;
  late.resolve([{ type: "inbound-rtp", kind: "audio", packetsReceived: 10, audioLevel: .8 }]);
  await checking;
  assert.equal(states.length, count);
});
