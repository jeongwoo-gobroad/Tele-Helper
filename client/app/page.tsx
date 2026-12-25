"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent, type PointerEvent } from "react";
import { turnConfig } from "./turn";
import { watchConnection } from "./connection";
import { initialAudio, openCallAudio, type Signal } from "./call-audio";
import { deviceAudioHint, readDeviceAudio } from "./device-audio";
import { boxAt, fallback, markForFrame, readGeometry, rowCount, sameFrame } from "./grid";
import { Maintenance } from "./maintenance";
import { deviceTap, readDevice, type DeviceState } from "./device-control";
import {
  Check,
  ChevronDown,
  CircleHelp,
  Eye,
  EyeOff,
  LogOut,
  Mic,
  MicOff,
  MousePointer2,
  PhoneOff,
  Radio,
  Scan,
  Send,
  ShieldCheck,
  Smartphone,
  SquareDashed,
  Terminal,
  Video,
  Volume2,
  X,
} from "lucide-react";

const pause = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));
const enc = new TextEncoder();

async function call(action: string, data: object = {}, token = "") {
  const response = await fetch("/api/link", {
    method: "POST",
    headers: {
      "content-type": "application/json",
      ...(token ? { authorization: "Bearer " + token } : {}),
    },
    body: JSON.stringify({ action, ...data }),
    signal: AbortSignal.timeout(10000),
    keepalive: action === "ssh-cancel",
  });
  if (!response.ok)
    throw Error(
      response.status === 401
        ? "로그인 정보를 확인해 주세요."
        : response.status === 429
          ? "1분 후에 다시 시도해 주세요."
          : "연결을 확인한 뒤 다시 시도해 주세요.",
    );
  return response.json() as Promise<Record<string, string>>;
}

async function login(id: string, password: string) {
  const { nonce, salt } = await call("challenge");
  const key = await crypto.subtle.importKey("raw", enc.encode(id + "\0" + password), "PBKDF2", false, [
    "deriveKey",
  ]);
  const derived = await crypto.subtle.deriveKey(
    { name: "PBKDF2", salt: enc.encode(salt), iterations: 600000, hash: "SHA-256" },
    key,
    { name: "HMAC", hash: "SHA-256", length: 256 },
    false,
    ["sign"],
  );
  const result = await crypto.subtle.sign("HMAC", derived, enc.encode(nonce));
  const proof = Array.from(new Uint8Array(result), (v) => v.toString(16).padStart(2, "0")).join("");
  return (await call("login", { nonce, proof })).token;
}

function Brand() {
  return (
    <div className="brand">
      <span>
        <Smartphone size={25} />
        <MousePointer2 size={18} />
      </span>
      Tele Helper
    </div>
  );
}

type Session = { token: string; loginId: string };

function SignIn({ done }: { done: (session: Session) => void }) {
  const [visible, show] = useState(false),
    [busy, pending] = useState(false),
    [error, warn] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    pending(true);
    warn("");
    try {
      const loginId = String(form.get("id")).trim();
      const token = await login(loginId, String(form.get("password")));
      done({ token, loginId });
    } catch (err) {
      warn(err instanceof Error ? err.message : "인증하지 못했습니다.");
    } finally {
      pending(false);
    }
  }
  return (
    <main className="login">
      <section className="cover">
        <Brand />
        <div className="headline">
          <h1>
            같은 화면을 보며
            <br />한 걸음씩 함께.
          </h1>
          <p>휴대전화 화면을 가리키고, 목소리로 안내하세요.</p>
        </div>
        <div className="art" aria-hidden>
          <div className="orbit" />
          <div className="orbit small" />
          <div className="phone">
            <i />
            <div className="mock">
              <span />
              <span />
              <span />
              <span />
              <span />
              <span />
              <span />
              <span />
              <span />
            </div>
            <b />
          </div>
          <div className="bubble">
            <Mic size={25} />
            {[12, 23, 32, 21, 11, 19, 30, 42, 32, 20, 12].map((v, i) => (
              <i key={i} style={{ height: v }} />
            ))}
          </div>
          <div className="pointer">
            <MousePointer2 size={76} fill="#fff" strokeWidth={1.2} />
          </div>
        </div>
        <span className="privacy">
          <ShieldCheck size={20} />
          영상과 음성은 두 기기 사이에서 암호화됩니다.
        </span>
      </section>
      <section className="access">
        <form onSubmit={submit}>
          <div className="eyebrow">
            <Radio size={19} />
            원격 지원
          </div>
          <h2>헬퍼 로그인</h2>
          <p>가족 기기에 등록한 계정으로 로그인하세요.</p>
          <label>
            아이디
            <input name="id" autoComplete="username" required maxLength={96} placeholder="아이디 입력" />
          </label>
          <label>
            비밀번호
            <div className="input">
              <input
                type={visible ? "text" : "password"}
                name="password"
                required
                autoComplete="current-password"
                placeholder="비밀번호 입력"
              />
              <button
                type="button"
                aria-label={visible ? "비밀번호 숨기기" : "비밀번호 보기"}
                onClick={() => show(!visible)}
              >
                {visible ? <EyeOff /> : <Eye />}
              </button>
            </div>
          </label>
          {error && (
            <p className="warning" role="alert">
              {error}
            </p>
          )}
          <button className="primary" disabled={busy}>
            {busy ? "확인 중…" : "로그인"}
          </button>
          <details>
            <summary>
              <CircleHelp size={18} />
              연결은 어떻게 하나요?
              <ChevronDown size={17} />
            </summary>
            <p>
              부모님이 ‘지원받기’에서 기기 관리나 폰 관리를 고르면 로그인 후 ‘연결하기’를
              누르세요. 기기 조작에는 별도 허용이 필요합니다. 대화는 이력 작성을 위해 전사될 수 있습니다.
            </p>
          </details>
          <a
            className="source"
            href="https://github.com/jeongwoo-gobroad/Tele-Helper/blob/main/docs/licenses.md"
            target="_blank"
            rel="noreferrer"
          >
            소스 코드 및 라이선스
          </a>
        </form>
      </section>
    </main>
  );
}

type Mark = { type: "point" | "box"; x: number; y: number; w?: number; h?: number };

function AudioSignal({ direction, signal }: { direction: string; signal: Signal }) {
  const label = {
    checking: "확인 중", active: "소리 감지", quiet: "조용함", missing: "신호 없음", unknown: "측정 불가",
  }[signal];
  return <span className="audioSignal" data-signal={signal}>{direction} {label}</span>;
}

function Desk({ token, loginId, logout }: Session & { logout: () => void }) {
  const [maintenance, setMaintenance] = useState(false);
  const dismissMaintenance = useCallback(() => setMaintenance(false), []);
  const [phase, setPhase] = useState<"idle" | "calling" | "live">("idle");
  const [recovering, setRecovering] = useState(false);
  const stopWatching = useRef<(() => void) | null>(null);
  const [hint, say] = useState("부모님 기기에서 기기 관리나 폰 관리를 선택해 주세요.");
  const [sound, setSound] = useState(initialAudio);
  const [deviceAudio, setDeviceAudio] = useState<ReturnType<typeof readDeviceAudio>>();
  const [control, setControl] = useState<DeviceState>();
  const operating = control?.state === "active";
  const [tool, select] = useState<"point" | "box">("point");
  const [grid, resize] = useState(0),
    [note, write] = useState(""),
    [sent, confirm] = useState(false);
  const [mark, draw] = useState<Mark | null>(null);
  const revision = useRef(0);
  const sentRevisions = useRef<number[]>([]);
  const [area, setArea] = useState<typeof fallback | null>(null);
  const currentArea = useRef<typeof fallback | null>(null);
  const columns = grid || area?.columns || 4;
  const video = useRef<HTMLVideoElement>(null),
    audio = useRef<HTMLAudioElement>(null);
  const peer = useRef<RTCPeerConnection | null>(null),
    channel = useRef<RTCDataChannel | null>(null);
  const callAudio = useRef<ReturnType<typeof openCallAudio> | null>(null),
    invitation = useRef("");
  const [relay, setRelay] = useState<RTCIceServer | null>(null);
  const [reading, setReading] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  async function loadRelay(config: File) {
    setReading(true);
    setRelay(null);
    try {
      if (config.size > 16384) throw Error();
      const parsed = turnConfig(JSON.parse(await config.text()));
      setRelay(parsed);
      say("중계 서버 주소를 확인하고 연결하기를 누르세요.");
    } catch {
      say("TURN 설정을 읽지 못했습니다. 서버 주소와 인증 정보가 담긴 JSON 파일을 선택하세요.");
    } finally {
      setReading(false);
    }
  }
  const live = phase === "live",
    calling = phase === "calling",
    guiding = live && !recovering;
  const close = useCallback((message = "연결을 종료했습니다.") => {
    const pc = peer.current;
    peer.current = null;
    stopWatching.current?.();
    stopWatching.current = null;
    setRecovering(false);
    if (invitation.current) void call("cancel", { id: invitation.current }, token).catch(() => {});
    invitation.current = "";
    channel.current?.close();
    channel.current = null;
    callAudio.current?.close();
    callAudio.current = null;
    pc?.close();
    if (video.current) video.current.srcObject = null;
    setPhase("idle");
    draw(null);
    currentArea.current = null;
    setArea(null);
    setControl(undefined);
    say(message);
    setSound(initialAudio);
    setDeviceAudio(undefined);
    write("");
    sentRevisions.current = [];
    confirm(false);
  }, [token]);
  useEffect(() => {
    const exit = () => close();
    window.addEventListener("pagehide", exit);
    return () => {
      window.removeEventListener("pagehide", exit);
      exit();
    };
  }, [close]);
  async function connect() {
    if (peer.current || reading) return;
    setPhase("calling");
    say("두 기기를 연결하고 있습니다.");
    let pc: RTCPeerConnection;
    try {
      pc = new RTCPeerConnection({
        bundlePolicy: "max-bundle",
        iceTransportPolicy: relay ? "relay" : "all",
        iceServers: [relay ?? { urls: "stun:stun.l.google.com:19302" }],
      });
      peer.current = pc;
    } catch {
      close("브라우저와 연결 설정을 확인해 주세요.");
      return;
    }
    const active = () => pc === peer.current;
    const dc = (channel.current = pc.createDataChannel("guide"));
    dc.onopen = () => {
      if (active()) {
        setPhase("live");
        say("화면을 클릭하면 부모님 기기에 표시됩니다.");
      }
    };
    dc.onclose = () => {
      if (active()) close("부모님 기기와 연결이 끝났습니다.");
    };
    dc.onmessage = (e) => {
      if (!active() || typeof e.data !== "string") return;
      // 기본 데이터 채널은 전송 순서대로 확인 메시지를 돌려줘요.
      if (e.data === "note-ok") return confirm(sentRevisions.current.shift() === revision.current);
      const panel = readDevice(e.data);
      if (panel) {
        setControl((old) => old && old.version > panel.version ? old : panel);
        return;
      }
      const device = readDeviceAudio(e.data);
      if (device) return setDeviceAudio(device);
      const geometry = readGeometry(e.data);
      if (geometry === undefined) return;
      if (!sameFrame(currentArea.current, geometry)) draw(null);
      currentArea.current = geometry;
      setArea(geometry);
    };
    stopWatching.current = watchConnection(pc, (lost) => {
      if (!active()) return;
      setRecovering(lost);
      if (lost && dc.readyState === "open") dc.send(JSON.stringify({ type: "device-stop" }));
    }, () => {
      if (active()) close("연결이 끊겼습니다. 인터넷을 확인하고 부모님 기기에서 공유를 다시 시작해 주세요.");
    });
    try {
      pc.addTransceiver("video", { direction: "recvonly" });
      const soundPath = (callAudio.current = openCallAudio(pc, audio.current!, setSound));
      pc.ontrack = ({ track }) => {
        if (!active()) return;
        if (track.kind === "audio") return soundPath.receive(track);
        const player = video.current;
        if (!player) return;
        player.srcObject = new MediaStream([track]);
        void player.play().catch(() => {
          if (active()) say("화면을 재생할 수 없어요. 브라우저의 재생 권한을 확인하세요.");
        });
      };
      // 권한 창에 대답하지 않아도 화면과 부모님 음성 연결은 진행해요.
      await Promise.race([soundPath.ready, pause(4000)]);
      if (!active()) return;
      await pc.setLocalDescription(await pc.createOffer());
      for (let i = 0; i < 70 && active() && pc.iceGatheringState !== "complete"; i++) await pause(100);
      if (!active()) return;
      if (relay && !pc.localDescription?.sdp.includes(" typ relay")) {
        close("중계 서버에 연결할 수 없습니다. 설정 파일의 유효 시간과 네트워크를 확인해 주세요.");
        return;
      }
      const { id } = await call("offer", { sdp: pc.localDescription!.sdp }, token);
      if (!active()) {
        void call("cancel", { id }, token).catch(() => {});
        return;
      }
      invitation.current = id;
      for (let i = 0; i < 48 && active(); i++) {
        await pause(1000);
        if (!active()) return;
        const { sdp } = await call("poll", { id }, token);
        if (!active()) return;
        if (sdp) {
          invitation.current = "";
          await pc.setRemoteDescription({ type: "answer", sdp });
          setTimeout(() => {
            if (active() && dc.readyState !== "open")
              close(
                relay
                  ? "중계 연결에 실패했습니다. 새 설정 파일과 부모님 기기의 공유 상태를 확인해 주세요."
                  : "직접 연결할 수 없습니다. 부모님 기기에서 공유를 다시 시작하고 다른 네트워크나 중계 연결을 시도하세요.",
              );
          }, 16000);
          return;
        }
      }
      if (active()) close("부모님 기기에서 공유를 시작한 후 다시 연결해 주세요.");
    } catch (e) {
      if (active())
        close(
          e instanceof DOMException
            ? "기기 연결 설정을 확인해 주세요."
            : e instanceof Error
              ? e.message
              : "연결할 수 없습니다.",
        );
    }
  }
  function send(payload: object) {
    if (!guiding || peer.current?.connectionState !== "connected" || channel.current?.readyState !== "open")
      return false;
    channel.current.send(JSON.stringify(payload));
    return true;
  }
  function sendMark(payload: Mark | { type: "clear" }) {
    if (operating) return false;
    // 화면을 바꾸는 도중 이전 영상에 찍은 표시는 보내지 않아요.
    return area && sameFrame(area, currentArea.current) && send(markForFrame(area, payload));
  }
  function point(e: PointerEvent<HTMLDivElement>) {
    if (!guiding) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width,
      y = (e.clientY - rect.top) / rect.height;
    if (x < 0 || y < 0 || x >= 1 || y >= 1) return;
    if (!area) return;
    const box = boxAt(area, columns, x, y);
    if (!box) return;
    const m: Mark = tool === "point" ? { type: "point", x, y } : { type: "box", ...box };
    if (sendMark(m)) draw(m);
  }
  return (
    <div className="desk">
      <header>
        <Brand />
        <span>원격 지원</span>
        <div className="deskActions">
          <button
            aria-haspopup="dialog"
            aria-expanded={maintenance}
            onClick={() => setMaintenance(true)}
          >
            <Terminal />
            SSH
          </button>
          <button
            aria-label="로그아웃"
            onClick={() => {
              close();
              void call("logout", {}, token).catch(() => {});
              logout();
            }}
          >
            <LogOut />
            <span>로그아웃</span>
          </button>
        </div>
      </header>
      {maintenance && <Maintenance token={token} loginId={loginId} call={call} dismiss={dismissMaintenance} />}
      <main className="workspace">
        <section className="stage">
          <div className="stageTitle">
            <span>
              {control ? <Smartphone /> : <Video />}
              {control ? "기기 관리" : guiding && area ? "폰 관리" : "원격 지원"}
            </span>
            <b className={guiding ? "live" : ""}>
              {recovering ? "연결 확인 중" : live ? (relay ? "중계 연결됨" : "직접 연결됨") : calling ? "연결 중" : "대기 중"}
            </b>
          </div>
          <div className="viewport">
            {guiding && control?.state === "active" && (
              <img
                key={control.version}
                className="device-screen"
                alt="부모님 Phone Helper 앱 화면"
                src={control.image}
                draggable={false}
                onPointerDown={(e) => {
                  if (e.button !== 0 || !e.isPrimary || !e.currentTarget.complete) return;
                  const r = e.currentTarget.getBoundingClientRect();
                  const tap = deviceTap(control.version, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
                  if (tap) send(tap);
                }}
                onWheel={(e) => {
                  if (e.deltaY) send({ type: "device-scroll", version: control.version, direction: Math.sign(e.deltaY) });
                }}
              />
            )}
            {guiding && control && !operating && (
              <div className="empty">
                <Smartphone size={68} />
                <h2>{control.state === "pending" ? "허용을 기다리고 있습니다" : "Phone Helper 기기 관리"}</h2>
                <p>통화 중 부모님이 허용하면 메뉴, 설정과 지원 이력을 함께 볼 수 있습니다.</p>
                <p>카메라 미리보기는 카메라 설정에서만 열립니다.</p>
              </div>
            )}
            <div className="feed" onPointerDown={point} style={{ display: guiding && !control ? "block" : "none" }}>
              <video ref={video} muted autoPlay playsInline />
              {tool === "box" && area && (
                <div
                  className="grid"
                  style={{
                    left: area.x * 100 + "%",
                    top: area.y * 100 + "%",
                    width: area.w * 100 + "%",
                    height: area.h * 100 + "%",
                    backgroundSize: 100 / columns + "% " + 100 / rowCount(area, columns) + "%",
                  }}
                />
              )}
              {mark && (
                <div
                  className={mark.type}
                  style={{
                    left: mark.x * 100 + "%",
                    top: mark.y * 100 + "%",
                    width: mark.w && mark.w * 100 + "%",
                    height: mark.h && mark.h * 100 + "%",
                  }}
                />
              )}
            </div>
            {!guiding && (
              <div className="empty">
                <Scan size={72} />
                <h2>{recovering ? "연결이 잠시 끊겼어요" : calling ? "연결을 기다리고 있어요" : "화면을 함께 볼까요?"}</h2>
                <p>{recovering ? "10초 동안 기다릴게요. 다시 연결되면 화면을 보여 드려요." : hint}</p>
              </div>
            )}
          </div>
          <audio ref={audio} playsInline />
          {guiding && control && control.state !== "offline" && (
            <div className="device-control">
              {operating && <>
                <button onClick={() => send({ type: "device-scroll", direction: -1, version: control.version })}>이력 위로</button>
                <button onClick={() => send({ type: "device-scroll", direction: 1, version: control.version })}>이력 아래로</button>
              </>}
              <button className={control.state === "idle" ? "primary" : ""}
                onClick={() => send({ type: control.state === "idle" ? "device-request" : "device-stop" })}>
                <Smartphone />
                {operating ? "조작 끝내기" : control.state === "pending" ? "요청 취소" : "기기 조작 요청"}
              </button>
            </div>
          )}
          {guiding && <p>{operating ? "앱 메뉴와 설정을 누를 수 있습니다. 3분간 조작하지 않으면 권한이 끝납니다."
            : control?.state === "pending" ? "부모님 기기에서 허용을 기다리고 있어요."
            : control ? "폰 관리로 바꾸려면 통화를 끝내고 기기에서 폰 관리를 선택하세요."
            : !area ? "화면을 확인하고 있어요." : area.fullFrame ? "카메라 화면을 보며 표시할 수 있습니다." : hint}</p>}
        </section>
        <aside>
          <section>
            <h3>통화</h3>
            <div className="row">
              <button
                className={live || calling ? "hang" : "primary"}
                disabled={reading}
                onClick={phase === "idle" ? connect : () => close()}
              >
                {live || calling ? <PhoneOff /> : <Radio />}
                {live ? "연결 종료" : calling ? "취소" : "연결하기"}
              </button>
              <button
                disabled={phase === "idle" || (sound.pending && !sound.enabled && !sound.input)}
                aria-label={sound.enabled ? "마이크 끄기" : "마이크 켜기"}
                aria-pressed={sound.enabled}
                onClick={() => callAudio.current?.toggle()}
              >
                {sound.enabled ? <Mic /> : <MicOff />}
              </button>
            </div>
            {phase !== "idle" && (
              <div className="callAudio">
                <div className="audioLine">
                  <span role="status">
                    {sound.pending ? "브라우저에서 마이크를 허용해 주세요." :
                      sound.warning || (sound.enabled ? "내 마이크 켜짐" : "내 마이크 꺼짐")}
                  </span>
                  {guiding && sound.enabled && !sound.warning && !sound.pending &&
                    <AudioSignal direction="송신" signal={sound.sending} />}
                </div>
                {sound.choices.length > 0 && (
                  <div className="audioDevice">
                    <Mic aria-hidden size={17} />
                    <select
                      aria-label="내 마이크 선택"
                      disabled={sound.pending}
                      value={sound.input}
                      onChange={(event) => void callAudio.current?.capture(event.target.value)}
                    >
                      {!sound.choices.some((device) => device.id === sound.input) && (
                        <option value="" disabled>마이크 선택</option>
                      )}
                      {sound.choices.map((device) => (
                        <option value={device.id} key={device.id}>{device.name}</option>
                      ))}
                    </select>
                  </div>
                )}
                {guiding && (
                  <>
                    <div className="audioLine">
                      <span role="status">
                        {sound.playback === "blocked" ? "부모님 소리가 멈췄어요. 브라우저의 소리 권한을 확인하세요." :
                          sound.playback === "ended" ? "부모님 음성 연결이 끝났어요." :
                          sound.receiving === "missing" ? "부모님 음성이 오지 않아요. 연결을 확인하세요." :
                          sound.playback === "playing" ? "부모님 음성 재생 중" : "부모님 음성을 기다리고 있어요."}
                      </span>
                      {sound.playback !== "ended" && <AudioSignal direction="수신" signal={sound.receiving} />}
                    </div>
                    {(sound.speakers.length > 0 || sound.output) && (
                      <div className="audioDevice">
                        <Volume2 aria-hidden size={17} />
                        <select
                          aria-label="내 스피커 선택"
                          disabled={sound.routing}
                          value={sound.output}
                          onChange={(event) => void callAudio.current?.selectOutput(event.target.value)}
                        >
                          <option value="">컴퓨터 기본 출력</option>
                          {sound.output && !sound.speakers.some((device) => device.id === sound.output) &&
                            <option value={sound.output} disabled>연결이 끊긴 스피커</option>}
                          {sound.speakers.map((device) => (
                            <option value={device.id} key={device.id}>{device.name}</option>
                          ))}
                        </select>
                      </div>
                    )}
                    {sound.outputWarning && <span role="status">{sound.outputWarning}</span>}
                    <div className="audioLine">
                      <span className="deviceAudio">{deviceAudioHint(deviceAudio)}</span>
                      {sound.playback !== "blocked" && (
                        <button className="restartSound" disabled={sound.pending || sound.routing}
                          onClick={() => callAudio.current?.reconnect()}>소리 다시 연결</button>
                      )}
                    </div>
                    {sound.playback === "blocked" && (
                      <button className="enable" onClick={() => void callAudio.current?.play()}>
                        <Volume2 />소리 켜기
                      </button>
                    )}
                  </>
                )}
              </div>
            )}
            <p>음성은 지원 이력 작성을 위해 전사될 수 있습니다.</p>
            {phase === "idle" && (
              <div className="route">
                <input
                  hidden
                  type="file"
                  accept=".json,application/json"
                  ref={file}
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (f) void loadRelay(f);
                  }}
                />
                {relay ? (
                  <>
                    <p>중계 서버 · {String(relay.urls).split(/[:?]/)[1]}</p>
                    <button
                      type="button"
                      onClick={() => {
                        setRelay(null);
                        say("부모님 기기에서 화면 공유를 먼저 시작해 주세요.");
                      }}
                    >
                      직접 연결로 전환
                    </button>
                  </>
                ) : (
                  <details>
                    <summary>
                      직접 연결이 안 될 때<ChevronDown size={16} />
                    </summary>
                    <p>
                      신뢰하는 TURN 서버의 JSON 파일을 선택하세요. 암호화된 통화가 이 서버를 거칩니다.
                      설정은 로그아웃하면 사라집니다.
                    </p>
                    <button type="button" disabled={reading} onClick={() => file.current?.click()}>
                      중계 설정 열기
                    </button>
                  </details>
                )}
              </div>
            )}
          </section>
          {control ? <section>
            <h3>{operating ? "기기 조작 중" : "기기 조작 안내"}</h3>
            <p>설정에서 카메라 범위와 회전, 소리와 글자 크기를 맞출 수 있습니다. 지원 이력은 휠이나 화면 아래 버튼으로 넘기세요.</p>
            <p>비밀번호, 전원, 녹음, 예약 발송은 잠겨 있습니다. 조작을 끝내도 음성 통화는 이어집니다.</p>
          </section> : <section>
            <h3>화면 안내</h3>
            <div className="row">
              <button aria-pressed={tool === "point"} onClick={() => select("point")}>
                <MousePointer2 />
                가리키기
              </button>
              <button aria-pressed={tool === "box"} onClick={() => select("box")}>
                <SquareDashed />칸 표시
              </button>
            </div>
            {tool === "box" && (
              <div className="row scales">
                <button aria-pressed={grid === 0} onClick={() => resize(0)}>
                  자동
                </button>
                {[2, 4, 8].map((n) => (
                  <button key={n} aria-pressed={grid === n} onClick={() => resize(n)}>
                    {n}×{rowCount(area ?? fallback, n)}
                  </button>
                ))}
              </div>
            )}
            <button
              disabled={!guiding || !mark}
              className="clear"
              onClick={() => {
                if (sendMark({ type: "clear" })) draw(null);
              }}
            >
              <X />
              표시 지우기
            </button>
          </section>}
          <section>
            <h3>중요한 메모</h3>
            <textarea
              maxLength={140}
              placeholder="부모님 화면 하단에 남길 내용을 적으세요."
              value={note}
              onChange={(e) => {
                revision.current++;
                write(e.target.value);
                confirm(false);
              }}
            />
            <div className="row foot">
              <span>{note.length} / 140</span>
              <button
                disabled={!guiding || !note.trim()}
                onClick={() => {
                  confirm(false);
                  if (send({ type: "note", text: note.trim() }))
                    sentRevisions.current.push(revision.current);
                }}
              >
                {sent ? <Check /> : <Send />}
                {sent ? "전달됨" : "메모 보내기"}
              </button>
            </div>
          </section>
        </aside>
      </main>
    </div>
  );
}

export default function Home() {
  const [session, setSession] = useState<Session | null>(null);
  return session ? <Desk {...session} logout={() => setSession(null)} /> : <SignIn done={setSession} />;
}
