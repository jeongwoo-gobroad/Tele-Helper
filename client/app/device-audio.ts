const states = ["waiting", "active", "quiet", "missing", "unavailable", "mock"] as const;
type State = typeof states[number];
type DeviceAudio = { source: State; sink: State };

export function readDeviceAudio(message: string): DeviceAudio | undefined {
  if (message.length > 160) return;
  try {
    const record = JSON.parse(message);
    if (record?.type === "audio" && states.includes(record.source) && states.includes(record.sink))
      return { source: record.source, sink: record.sink };
  } catch {
    return;
  }
}

export function deviceAudioHint(audio?: DeviceAudio) {
  if (!audio) return "";
  const { source, sink } = audio;
  if (source === "mock" || sink === "mock") return "기기 연습 모드라 음성이 꺼져 있어요.";
  if (source === "unavailable" || sink === "unavailable")
    return "부모님 이어폰을 확인한 뒤 통화를 다시 시작하세요.";
  if (source === "missing") return "부모님 마이크 입력이 멈췄어요.";
  if (sink === "missing") return "내 소리가 부모님 기기에 도착하지 않아요.";
  if (sink === "waiting" || source === "waiting") return "기기 입출력 확인 중";
  return sink === "active" ? "부모님 기기에 소리 도착" : "부모님 기기 입출력 연결됨";
}
