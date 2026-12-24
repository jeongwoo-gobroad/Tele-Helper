type AudioDevice = { id: string; name: string };
type Playback = "waiting" | "playing" | "blocked" | "ended";
export type Signal = "checking" | "active" | "quiet" | "missing" | "unknown";

export type AudioStatus = {
  enabled: boolean;
  pending: boolean;
  warning: string;
  input: string;
  choices: AudioDevice[];
  output: string;
  speakers: AudioDevice[];
  routing: boolean;
  outputWarning: string;
  playback: Playback;
  sending: Signal;
  receiving: Signal;
};

export const initialAudio: AudioStatus = {
  enabled: false, pending: false, warning: "", input: "", choices: [], playback: "waiting",
  output: "", speakers: [], routing: false, outputWarning: "",
  sending: "checking", receiving: "checking",
};

function devicePreference(kind: "input" | "output", id?: string) {
  const key = `tele-helper.audio.${kind}`;
  try {
    if (id === undefined) return localStorage.getItem(key) || "";
    if (id) localStorage.setItem(key, id);
    else localStorage.removeItem(key);
  } catch {
    // 저장을 차단한 브라우저에서도 이번 통화의 장치 선택은 유지해요.
  }
  return "";
}

type Levels = {
  audioLevel?: number;
  totalAudioEnergy?: number;
  totalSamplesDuration?: number;
};

function signalMeter() {
  let packets = 0, stalled = 0;
  let previous: Levels | undefined;
  return (count: number | undefined, levels?: Levels): Signal => {
    const last = previous;
    previous = levels;
    if (count === undefined) return "unknown";
    // 무음이어도 패킷은 도착해요. 약 3초 동안 끊긴 경우에만 연결을 확인해요.
    stalled = count > packets ? 0 : stalled + 1;
    packets = count;
    if (stalled) return stalled >= 5 ? "missing" : "checking";
    if (!levels) return "unknown";
    // 누적 에너지 대신 방금 받은 구간의 평균 음량을 비교해요.
    if (last?.totalAudioEnergy !== undefined && levels.totalAudioEnergy !== undefined) {
      const energy = levels.totalAudioEnergy - last.totalAudioEnergy;
      const seconds = (levels.totalSamplesDuration ?? 0) - (last.totalSamplesDuration ?? 0);
      if (energy >= 0 && seconds > 0) return energy / seconds > 0.005 ** 2 ? "active" : "quiet";
      if (energy >= 0 && levels.totalSamplesDuration === undefined) return energy > 0 ? "active" : "quiet";
    }
    if (levels.audioLevel !== undefined) return levels.audioLevel > 0.005 ? "active" : "quiet";
    return "unknown";
  };
}

function microphoneError(error: unknown) {
  const name = error instanceof Error ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError")
    return "브라우저에서 마이크를 허용한 뒤 마이크를 켜세요.";
  if (name === "NotFoundError" || name === "OverconstrainedError")
    return "마이크가 보이지 않아요. 장치를 연결하고 다시 선택하세요.";
  return "마이크를 열 수 없어요. 다른 앱의 마이크 사용과 컴퓨터 설정을 확인하세요.";
}

export function openCallAudio(
  pc: RTCPeerConnection,
  player: HTMLAudioElement,
  report: (status: AudioStatus) => void,
) {
  // 최초 권한 요청이 실패해도 같은 통화에서 마이크를 붙일 수 있도록 송신 자리를 남겨요.
  const { sender, receiver } = pc.addTransceiver("audio", { direction: "sendrecv" });
  const devices = navigator.mediaDevices;
  let selectedMic = devicePreference("input");
  const inputAliases = new Map<string, string>();
  const savedOutput = typeof player.setSinkId === "function" ? devicePreference("output") : "";
  let waitForOutput = Boolean(savedOutput);
  let state = initialAudio;
  let microphone: MediaStreamTrack | null = null;
  let switching: MediaStreamTrack | null = null;
  let wantsMic = true;
  let incoming: MediaStreamTrack | null = null;
  let closed = false;
  let playbackRequest = 0;
  let listRequest = 0;
  let resetPlayer = false;
  let outgoing = signalMeter(), inbound = signalMeter();
  let polling = false;

  function update(change: Partial<AudioStatus>) {
    if (closed) return;
    state = { ...state, ...change };
    report(state);
  }

  async function checkSignals() {
    if (closed || polling || pc.connectionState !== "connected") return;
    polling = true;
    const currentMic = microphone;
    try {
      const rows = await pc.getStats();
      if (closed || currentMic !== microphone || pc.connectionState !== "connected") return;
      let received: RTCInboundRtpStreamStats | undefined;
      let sent: RTCOutboundRtpStreamStats | undefined;
      let source: Levels | undefined;
      let hasPackets = false;
      rows.forEach((row) => {
        if (row.type === "inbound-rtp" && row.packetsReceived > 0) hasPackets = true;
        if ((row.kind ?? row.mediaType) !== "audio") return;
        if (row.type === "inbound-rtp") received = row;
        if (row.type === "outbound-rtp") sent = row;
        if (row.type === "media-source" && (!row.trackIdentifier || row.trackIdentifier === currentMic?.id))
          source = row;
      });
      const receiving = inbound(received ? received.packetsReceived : sent || hasPackets ? 0 : undefined, received);
      const sending = currentMic?.enabled
        ? outgoing(sent ? sent.packetsSent : received ? 0 : undefined, source) : "checking";
      if (sending !== state.sending || receiving !== state.receiving) update({ sending, receiving });
    } catch {
      update({ sending: "unknown", receiving: "unknown" });
    } finally {
      polling = false;
    }
  }

  async function listDevices() {
    const request = ++listRequest;
    if (!devices?.enumerateDevices) return;
    try {
      const all = await devices.enumerateDevices();
      if (request !== listRequest || closed) return;
      // Windows 기본 장치의 별칭은 바뀔 수 있어요. 사용자가 고를 때 보인 장치에 고정해요.
      inputAliases.clear();
      const aliases = ["default", "communications"];
      for (const input of all) {
        if (input.kind !== "audioinput" || !input.groupId || !aliases.includes(input.deviceId)) continue;
        const physical = all.find((d) => d.kind === input.kind && d.groupId === input.groupId &&
          d.deviceId && !aliases.includes(d.deviceId));
        if (physical) inputAliases.set(input.deviceId, physical.deviceId);
      }
      const options = (kind: MediaDeviceKind, title: string) => all
        .filter((d) => d.kind === kind && d.deviceId && !(kind === "audiooutput" && d.deviceId === "default"))
        .map((d, index) => ({ id: d.deviceId, name: d.label || `${title} ${index + 1}` }));
      const speakers = typeof player.setSinkId === "function" ? options("audiooutput", "스피커") : [];
      update({ choices: options("audioinput", "마이크"), speakers });
      if (state.output && !state.routing && !waitForOutput && !speakers.some((d) => d.id === state.output)) {
        waitForOutput = true;
        player.pause();
        update({ playback: "waiting", outputWarning: "출력 장치가 끊겼어요. 다른 스피커를 선택하세요." });
      }
    } catch {
      // 장치 목록 권한이 없어도 기본 마이크는 계속 쓸 수 있어요.
    }
  }

  function inputChanged() {
    if (microphone?.readyState === "ended") {
      microphone = null;
      update({ enabled: false, input: "", warning: "마이크 연결이 끊겼어요. 다시 연결하고 마이크를 켜세요." });
      void listDevices();
    } else if (microphone) {
      update({
        enabled: microphone.enabled, sending: meter === undefined ? "unknown" : "checking",
        input: microphone.getSettings().deviceId ?? "",
        warning: microphone.muted ? "마이크 신호가 없어요. 컴퓨터의 음소거와 입력 장치를 확인하세요." : "",
      });
    }
  }

  async function capture(deviceId = selectedMic, remember = true) {
    if (closed || state.pending) return;
    if (remember) deviceId = inputAliases.get(deviceId) ?? deviceId;
    if (!devices?.getUserMedia) {
      update({ warning: "이 브라우저에서 마이크를 사용할 수 없어요. 화면과 메모로 안내하세요." });
      return;
    }
    update({ pending: true, warning: "" });
    let input: MediaStream | undefined;
    try {
      input = await devices.getUserMedia({
        audio: {
          echoCancellation: true, noiseSuppression: true, autoGainControl: true,
          ...(deviceId ? { deviceId: { exact: deviceId } } : {}),
        },
      });
      if (closed) return;
      const track = input.getAudioTracks()[0];
      if (!track || track.readyState === "ended") throw new DOMException("", "NotFoundError");
      // 기억한 장치가 없을 때 기본 마이크로 바꿔 송신하지 않아요.
      if (deviceId && track.getSettings().deviceId !== deviceId)
        throw new DOMException("", "OverconstrainedError");
      // 장치를 교체하는 도중에 누른 음소거도 새 마이크에 적용해요.
      switching = track;
      track.enabled = false;
      await sender.replaceTrack(track);
      if (closed) return;
      microphone?.stop();
      microphone = track;
      if (remember && deviceId && deviceId !== selectedMic) {
        selectedMic = deviceId;
        devicePreference("input", deviceId);
      }
      outgoing = signalMeter();
      microphone.enabled = wantsMic;
      input = undefined;
      for (const event of ["ended", "mute", "unmute"])
        track.addEventListener(event, () => { if (microphone === track) inputChanged(); });
      inputChanged();
    } catch (error) {
      update({ warning: microphoneError(error) + (microphone ? " 이전 장치를 유지합니다." : "") });
    } finally {
      switching = null;
      input?.getTracks().forEach((track) => track.stop());
      if (!closed) {
        update({ pending: false });
        void listDevices();
      }
    }
  }

  function toggle() {
    if (closed) return;
    if (!microphone) {
      if (state.pending) return;
      wantsMic = true;
      return void capture();
    }
    wantsMic = microphone.enabled = !microphone.enabled;
    inputChanged();
  }

  async function selectOutput(id: string, restore = false) {
    if (closed || state.routing || typeof player.setSinkId !== "function") return;
    update({ routing: true, outputWarning: "" });
    try {
      await player.setSinkId(id);
      if (closed) return;
      waitForOutput = false;
      if (!restore) devicePreference("output", id);
      update({ output: id });
      void play();
    } catch {
      if (restore) {
        update({ output: id, outputWarning: "저장한 출력을 쓸 수 없어요. 다른 스피커를 선택하세요." });
      } else {
        update({ outputWarning: "출력을 바꿀 수 없어요. 컴퓨터의 소리 설정에서 스피커를 확인하세요." });
      }
    } finally {
      update({ routing: false });
    }
  }

  async function play(retry = false) {
    if (closed || waitForOutput || !incoming || incoming.readyState === "ended") return;
    const request = ++playbackRequest;
    try {
      if (retry) {
        if (resetPlayer) player.srcObject = new MediaStream([incoming]);
        resetPlayer = false;
        player.muted = false;
        if (player.volume === 0) player.volume = 1;
      }
      if (player.muted || player.volume === 0 || resetPlayer) return update({ playback: "blocked" });
      await player.play();
      if (request === playbackRequest && !waitForOutput && incoming && !incoming.muted) {
        const blocked = player.paused || player.muted || player.volume === 0 || resetPlayer;
        update({ playback: blocked ? "blocked" : "playing" });
      }
    } catch {
      if (request === playbackRequest) update({ playback: "blocked" });
    }
  }

  function receive(track: MediaStreamTrack) {
    if (closed) return;
    if (incoming !== track) {
      incoming = track;
      inbound = signalMeter();
      resetPlayer = false;
      player.srcObject = new MediaStream([track]);
      track.addEventListener("unmute", () => { if (incoming === track) void play(); });
      track.addEventListener("mute", () => {
        if (incoming === track) update({ playback: "waiting" });
      });
      track.addEventListener("ended", () => {
        if (incoming === track) {
          playbackRequest++;
          update({ playback: "ended" });
        }
      });
    }
    void play();
  }

  function checkPlayer(event: Event) {
    if (closed || waitForOutput || incoming?.readyState !== "live") return;
    if (event.type === "error") resetPlayer = true;
    if (resetPlayer || player.muted || player.volume === 0 || (player.paused && !incoming.muted)) {
      playbackRequest++;
      update({ playback: "blocked" });
    }
  }

  async function reconnect() {
    if (closed) return;
    // 재생을 다시 붙일 때 꺼 둔 마이크를 켜거나 다른 입력으로 바꾸지 않아요.
    resetPlayer = true;
    const playback = play(true);
    const id = microphone?.getSettings().deviceId;
    if (id && microphone?.enabled && !microphone.muted && microphone.readyState === "live")
      await capture(id, false);
    await playback;
  }

  // 연결 버튼을 누른 바로 그 시점에 재생을 시작하고, 첫 패킷이 올 때 다시 확인해요.
  const playerEvents = ["pause", "volumechange", "error"];
  player.muted = false;
  playerEvents.forEach((name) => player.addEventListener(name, checkPlayer));
  devices?.addEventListener?.("devicechange", listDevices);
  const meter = typeof pc.getStats === "function" ? setInterval(checkSignals, 600) : undefined;
  if (meter === undefined) update({ sending: "unknown", receiving: "unknown" });
  receive(receiver.track);
  void listDevices();
  const ready = capture(selectedMic, false).then(() => {
    if (savedOutput && waitForOutput) return selectOutput(savedOutput, true);
  });

  function close() {
    closed = true;
    clearInterval(meter);
    incoming = null;
    switching?.stop();
    switching = null;
    microphone?.stop();
    microphone = null;
    devices?.removeEventListener?.("devicechange", listDevices);
    playerEvents.forEach((name) => player.removeEventListener(name, checkPlayer));
    player.pause();
    player.srcObject = null;
  }

  return { ready, receive, capture, selectOutput, play: () => play(true), reconnect, toggle, close };
}
