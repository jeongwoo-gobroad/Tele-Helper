type Microphone = { id: string; name: string };
type Playback = "waiting" | "playing" | "blocked" | "ended";

export type AudioStatus = {
  enabled: boolean;
  pending: boolean;
  warning: string;
  input: string;
  choices: Microphone[];
  playback: Playback;
};

export const initialAudio: AudioStatus = {
  enabled: false, pending: false, warning: "", input: "", choices: [], playback: "waiting",
};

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
  let state = initialAudio;
  let microphone: MediaStreamTrack | null = null;
  let switching: MediaStreamTrack | null = null;
  let wantsMic = true;
  let incoming: MediaStreamTrack | null = null;
  let closed = false;
  let playbackRequest = 0;
  let listRequest = 0;

  function update(change: Partial<AudioStatus>) {
    if (closed) return;
    state = { ...state, ...change };
    report(state);
  }

  async function listInputs() {
    const request = ++listRequest;
    if (!devices?.enumerateDevices) return;
    try {
      const inputs = (await devices.enumerateDevices())
        .filter((d) => d.kind === "audioinput" && d.deviceId)
        .map((d, index) => ({ id: d.deviceId, name: d.label || `마이크 ${index + 1}` }));
      if (request === listRequest) update({ choices: inputs });
    } catch {
      // 장치 목록 권한이 없어도 기본 마이크는 계속 쓸 수 있어요.
    }
  }

  function inputChanged() {
    if (microphone?.readyState === "ended") {
      microphone = null;
      update({ enabled: false, input: "", warning: "마이크 연결이 끊겼어요. 다시 연결하고 마이크를 켜세요." });
      void listInputs();
    } else if (microphone) {
      update({
        enabled: microphone.enabled,
        input: microphone.getSettings().deviceId ?? "",
        warning: microphone.muted ? "마이크 신호가 없어요. 컴퓨터의 음소거와 입력 장치를 확인하세요." : "",
      });
    }
  }

  async function capture(deviceId = "") {
    if (closed || state.pending) return;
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
      // 장치를 교체하는 도중에 누른 음소거도 새 마이크에 적용해요.
      switching = track;
      track.enabled = false;
      await sender.replaceTrack(track);
      if (closed) return;
      microphone?.stop();
      microphone = track;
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
        void listInputs();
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

  async function play() {
    if (closed || !incoming || incoming.readyState === "ended") return;
    const request = ++playbackRequest;
    try {
      player.muted = false;
      await player.play();
      if (request === playbackRequest && incoming && !incoming.muted && !player.paused)
        update({ playback: "playing" });
    } catch {
      if (request === playbackRequest) update({ playback: "blocked" });
    }
  }

  function receive(track: MediaStreamTrack) {
    if (closed) return;
    if (incoming !== track) {
      incoming = track;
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

  function paused() {
    if (player.paused && incoming?.readyState === "live" && !incoming.muted)
      update({ playback: "blocked" });
  }

  // 연결 버튼을 누른 바로 그 시점에 재생을 시작하고, 첫 패킷이 올 때 다시 확인해요.
  player.addEventListener("pause", paused);
  devices?.addEventListener?.("devicechange", listInputs);
  receive(receiver.track);
  const ready = capture();

  function close() {
    closed = true;
    incoming = null;
    switching?.stop();
    switching = null;
    microphone?.stop();
    microphone = null;
    devices?.removeEventListener?.("devicechange", listInputs);
    player.removeEventListener("pause", paused);
    player.pause();
    player.srcObject = null;
  }

  return { ready, receive, capture, play, toggle, close };
}
