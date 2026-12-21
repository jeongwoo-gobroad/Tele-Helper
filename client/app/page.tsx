"use client";

import { useEffect, useRef, useState, type FormEvent, type PointerEvent } from "react";
import {
  Check,
  ChevronDown,
  CircleHelp,
  Eye,
  EyeOff,
  Grid2X2,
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

function SignIn({ done }: { done: (token: string) => void }) {
  const [visible, show] = useState(false),
    [busy, pending] = useState(false),
    [error, warn] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    pending(true);
    warn("");
    try {
      done(await login(String(form.get("id")).trim(), String(form.get("password"))));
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
          영상과 음성은 두 기기 사이에서 직접 전송됩니다.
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
            <input
              name="id"
              autoComplete="username"
              required
              maxLength={96}
              placeholder="아이디 입력"
            />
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
              부모님이 기기에서 ‘정우한테 지원받기’를 열고 공유를 시작하면, 로그인 후 ‘연결하기’를
              누르세요. 대화는 지원 이력 작성을 위해 전사될 수 있습니다.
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
function Desk({ token, logout }: { token: string; logout: () => void }) {
  const [phase, setPhase] = useState<"idle" | "calling" | "live">("idle");
  const [hint, say] = useState("부모님 기기에서 화면 공유를 먼저 시작해 주세요.");
  const [mic, mute] = useState(false),
    [voice, hear] = useState(false),
    [tool, select] = useState<"point" | "box">("point");
  const [grid, resize] = useState(4),
    [note, write] = useState(""),
    [sent, confirm] = useState(false);
  const [mark, draw] = useState<Mark | null>(null);
  const video = useRef<HTMLVideoElement>(null),
    audio = useRef<HTMLAudioElement>(null);
  const peer = useRef<RTCPeerConnection | null>(null),
    channel = useRef<RTCDataChannel | null>(null);
  const stream = useRef<MediaStream | null>(null),
    invitation = useRef("");
  const [blocked, setBlocked] = useState(false);
  const live = phase === "live",
    calling = phase === "calling";
  function close(message = "연결을 종료했습니다.") {
    const pc = peer.current;
    peer.current = null;
    if (invitation.current) void call("cancel", { id: invitation.current }, token).catch(() => {});
    invitation.current = "";
    channel.current?.close();
    channel.current = null;
    pc?.close();
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    if (video.current) video.current.srcObject = null;
    if (audio.current) audio.current.srcObject = null;
    setPhase("idle");
    draw(null);
    say(message);
    mute(false);
    hear(false);
    setBlocked(false);
    write("");
    confirm(false);
  }
  useEffect(() => {
    const exit = () => close();
    window.addEventListener("pagehide", exit);
    return () => {
      window.removeEventListener("pagehide", exit);
      exit();
    };
  }, []);
  async function connect() {
    if (peer.current) return;
    setPhase("calling");
    say("두 기기를 연결하고 있습니다.");
    const pc = (peer.current = new RTCPeerConnection({
      iceServers: [{ urls: "stun:stun.l.google.com:19302" }],
    }));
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
      if (active() && e.data === "note-ok") confirm(true);
    };
    pc.onconnectionstatechange = () => {
      if (active() && ["closed", "failed", "disconnected"].includes(pc.connectionState))
        close("직접 연결이 끊겼습니다. 네트워크를 확인해 주세요.");
    };
    pc.ontrack = (e) => {
      const player = e.track.kind === "video" ? video.current : audio.current;
      if (!active() || !player) return;
      player.srcObject = new MediaStream([e.track]);
      player.play().catch(() => {
        if (active() && e.track.kind === "audio") setBlocked(true);
      });
    };
    try {
      pc.addTransceiver("video", { direction: "recvonly" });
      const input = await navigator.mediaDevices
        ?.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
        .catch(() => null);
      if (!active()) {
        input?.getTracks().forEach((t) => t.stop());
        return;
      }
      if (input) {
        stream.current = input;
        pc.addTrack(input.getAudioTracks()[0], input);
        hear(true);
        mute(true);
      } else pc.addTransceiver("audio", { direction: "recvonly" });
      await pc.setLocalDescription(await pc.createOffer());
      for (let i = 0; i < 70 && active() && pc.iceGatheringState !== "complete"; i++) await pause(100);
      if (!active()) return;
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
              close("직접 연결이 차단되었습니다. 다른 네트워크에서 시도해 주세요.");
          }, 16000);
          return;
        }
      }
      if (active()) close("부모님 기기에서 공유를 시작한 후 다시 연결해 주세요.");
    } catch (e) {
      if (active()) close(e instanceof Error ? e.message : "연결할 수 없습니다.");
    }
  }
  function send(payload: object) {
    if (channel.current?.readyState === "open") channel.current.send(JSON.stringify(payload));
  }
  function point(e: PointerEvent<HTMLDivElement>) {
    if (!live) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width,
      y = (e.clientY - rect.top) / rect.height;
    if (x < 0 || y < 0 || x >= 1 || y >= 1) return;
    const m: Mark =
      tool === "point"
        ? { type: "point", x, y }
        : {
            type: "box",
            x: Math.floor(x * grid) / grid,
            y: Math.floor(y * grid * 2) / (grid * 2),
            w: 1 / grid,
            h: 1 / (grid * 2),
          };
    draw(m);
    send(m);
  }
  return (
    <div className="desk">
      <header>
        <Brand />
        <span>원격 지원</span>
        <button
          onClick={() => {
            close();
            void call("logout", {}, token).catch(() => {});
            logout();
          }}
        >
          <LogOut />
          로그아웃
        </button>
      </header>
      <main className="workspace">
        <section className="stage">
          <div className="stageTitle">
            <span>
              <Video />
              휴대전화 화면
            </span>
            <b className={live ? "live" : ""}>
              {live ? "직접 연결됨" : calling ? "연결 중" : "대기 중"}
            </b>
          </div>
          <div className="viewport">
            <div className="feed" onPointerDown={point} style={{ display: live ? "block" : "none" }}>
              <video ref={video} muted autoPlay playsInline />
              {tool === "box" && (
                <div className="grid" style={{ backgroundSize: 100 / grid + "% " + 50 / grid + "%" }} />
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
            {!live && (
              <div className="empty">
                <Scan size={72} />
                <h2>{calling ? "연결을 기다리고 있어요" : "화면을 함께 볼까요?"}</h2>
                <p>{hint}</p>
              </div>
            )}
          </div>
          <audio ref={audio} autoPlay />
          {blocked && (
            <button
              className="enable"
              onClick={() => audio.current?.play().then(() => setBlocked(false))}
            >
              <Volume2 />
              소리 켜기
            </button>
          )}
          {live && <p>{hint}</p>}
        </section>
        <aside>
          <section>
            <h3>통화</h3>
            <div className="row">
              <button
                className={live || calling ? "hang" : "primary"}
                onClick={phase === "idle" ? connect : () => close()}
              >
                {live || calling ? <PhoneOff /> : <Radio />}
                {live ? "연결 종료" : calling ? "취소" : "연결하기"}
              </button>
              <button
                disabled={!voice}
                aria-label={mic ? "마이크 끄기" : "마이크 켜기"}
                aria-pressed={mic}
                onClick={() => {
                  stream.current!.getAudioTracks()[0].enabled = !mic;
                  mute(!mic);
                }}
              >
                {mic ? <Mic /> : <MicOff />}
              </button>
            </div>
            <p>
              {live && !voice
                ? "마이크 권한이 없어 듣기만 가능합니다."
                : "음성은 지원 이력 작성을 위해 전사될 수 있습니다."}
            </p>
          </section>
          <section>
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
                {[2, 4, 8].map((n) => (
                  <button key={n} aria-pressed={grid === n} onClick={() => resize(n)}>
                    <Grid2X2 />
                    {n}×{2 * n}
                  </button>
                ))}
              </div>
            )}
            <button
              disabled={!mark}
              className="clear"
              onClick={() => {
                draw(null);
                send({ type: "clear" });
              }}
            >
              <X />
              표시 지우기
            </button>
          </section>
          <section>
            <h3>중요한 메모</h3>
            <textarea
              maxLength={140}
              placeholder="부모님 화면 하단에 남길 내용을 적으세요."
              value={note}
              onChange={(e) => {
                write(e.target.value);
                confirm(false);
              }}
            />
            <div className="row foot">
              <span>{note.length} / 140</span>
              <button
                disabled={!live || !note.trim()}
                onClick={() => {
                  confirm(false);
                  send({ type: "note", text: note.trim() });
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
  const [token, set] = useState("");
  return token ? <Desk token={token} logout={() => set("")} /> : <SignIn done={set} />;
}
