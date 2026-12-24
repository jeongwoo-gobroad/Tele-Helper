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

function setup(t, { capture, play, replace } = {}) {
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
    muted: true, paused: true,
    play: t.mock.fn(async () => {
      await play?.();
      player.paused = false;
    }),
    pause() {
      player.paused = true;
      player.dispatchEvent(new Event("pause"));
    },
  });
  const sender = { replaceTrack: t.mock.fn(replace ?? (async () => {})) };
  const pc = {
    addTransceiver: t.mock.fn(() => ({ sender, receiver: { track: remote } })),
  };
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
  assert.equal(devices.enumerateDevices.mock.callCount(), 0);
  assert.equal(states.length, count);
});
