import assert from "node:assert/strict";
import { test } from "node:test";
import { deviceAudioHint, readDeviceAudio } from "../app/device-audio.ts";

test("the Pi reports playback separately from the browser's microphone", () => {
  const state = (sink, source="active") => deviceAudioHint(readDeviceAudio(JSON.stringify({ type: "audio", source, sink })));
  assert.match(state("active"), /소리 도착/);
  assert.doesNotMatch(state("quiet"), /소리 도착/);
  assert.match(state("mock"), /연습/);
  assert.match(state("missing"), /도착하지/);
  assert.match(state("quiet", "missing"), /마이크/);
  assert.match(state("unavailable"), /이어폰/);
  assert.match(state("waiting"), /확인 중/);
});

test("unrelated or malformed data messages cannot announce a successful call", () => {
  for (const input of ["", "note-ok", "null", '{"type":"grid"}', '{"type":"audio","source":"active"}',
    '{"type":"audio","source":"active","sink":"error"}', " ".repeat(161)]) {
    assert.equal(readDeviceAudio(input), undefined);
    assert.equal(deviceAudioHint(readDeviceAudio(input)), "");
  }
});
