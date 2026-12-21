"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Check,
  ChevronDown,
  Copy,
  ExternalLink,
  Eye,
  EyeOff,
  KeyRound,
  Network,
  Route,
  Terminal,
  Timer,
  X,
} from "lucide-react";

type Ticket = { id: string; password: string; until: number };
type Props = {
  token: string;
  loginId: string;
  call: (action: string, data: object, token: string) => Promise<Record<string, string>>;
  dismiss: () => void;
};

const guide = "https://github.com/jeongwoo-gobroad/Tele-Helper/blob/main/client/maintenance/README.md";

function remaining(until: number) {
  return Math.ceil((until - Date.now()) / 1000);
}

export function Maintenance({ token, loginId, call, dismiss }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const active = useRef("");
  const generation = useRef(0);
  const [relay, setRelay] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [visible, setVisible] = useState(false);
  const [copied, setCopied] = useState("");
  const [error, setError] = useState("");

  const cancel = useCallback(
    (id: string) => {
      if (id) void call("ssh-cancel", { id }, token).catch(() => {});
    },
    [call, token],
  );

  const clear = useCallback(() => {
    generation.current++;
    cancel(active.current);
    active.current = "";
  }, [cancel]);

  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    const leave = () => {
      clear();
      node.close();
      dismiss();
    };
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      clear();
      node.close();
    };
  }, [clear, dismiss]);

  const expire = useCallback(() => {
    clear();
    setBusy(false);
    setTicket(null);
    setVisible(false);
    setCopied("");
    setError("연결 정보가 만료됐습니다. 새 연결이 필요하면 다시 발급하세요.");
  }, [clear]);

  useEffect(() => {
    if (!ticket) return;
    const tick = () => {
      const left = remaining(ticket.until);
      if (left <= 0) expire();
      else setSeconds(left);
    };
    const timer = window.setInterval(tick, 250);
    document.addEventListener("visibilitychange", tick);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [ticket, expire]);

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(""), 2200);
    return () => window.clearTimeout(timer);
  }, [copied]);

  async function issue() {
    if (busy || ticket) return;
    const request = ++generation.current;
    const started = Date.now();
    setBusy(true);
    setError("");
    try {
      const { id, password, ttl } = await call("ssh-issue", {}, token);
      const until = started + Math.min(180, Number(ttl) || 180) * 1000;
      if (!/^[0-9a-f]{32}$/.test(id)) throw Error();
      // 발급을 기다리다 창을 닫았다면 늦게 온 정보도 폐기한다.
      if (generation.current !== request) return cancel(id);
      if (!/^[0-9a-f]{64}$/.test(password)) {
        cancel(id);
        throw Error();
      }
      active.current = id;
      if (remaining(until) <= 0) return expire();
      setSeconds(remaining(until));
      setTicket({ id, password, until });
    } catch (err) {
      if (generation.current === request) {
        setError(
          err instanceof Error && !(err instanceof DOMException) && err.message
            ? err.message
            : "발급하지 못했습니다. 연결과 로그인 상태를 확인하세요.",
        );
      }
    } finally {
      if (generation.current === request) setBusy(false);
    }
  }

  async function copy(label: string, value: string) {
    if (!ticket || remaining(ticket.until) <= 0) return expire();
    setError("");
    try {
      await navigator.clipboard.writeText(value);
      if (active.current === ticket.id) setCopied(label);
    } catch {
      if (active.current === ticket.id)
        setError("자동 복사가 차단됐습니다. 내용을 표시한 뒤 직접 선택해 복사하세요.");
    }
  }

  function field(label: string, value: string, secret = false) {
    return (
      <div className="sshField">
        <code>{secret && !visible ? "•••• •••• •••• ••••" : value}</code>
        {secret && (
          <button
            aria-label={visible ? "터널 비밀번호 숨기기" : "터널 비밀번호 보기"}
            onClick={() => (ticket && remaining(ticket.until) > 0 ? setVisible(!visible) : expire())}
          >
            {visible ? <EyeOff /> : <Eye />}
          </button>
        )}
        <button aria-label={label + " 복사"} title={label + " 복사"} onClick={() => copy(label, value)}>
          {copied === label ? <Check /> : <Copy />}
        </button>
      </div>
    );
  }

  const port = ticket && 35000 + (parseInt(ticket.id.slice(0, 4), 16) % 14000);
  // 복사할 명령에는 기기 계정으로 쓸 수 있는 아이디만 넣어요.
  const user = /^[a-z_][a-z0-9_-]{0,31}$/.test(loginId) ? loginId : "PI_USER";
  const address = `${user}@127.0.0.1`;
  const command = ticket ? `tele-ssh ${ticket.id} --user ${user}${relay ? " --turn" : ""}` : "";
  return (
    <dialog
      ref={dialog}
      className="maintenance"
      aria-labelledby="sshTitle"
      aria-describedby="sshIntro"
      onCancel={dismiss}
    >
      <div className="sshTitle">
        <span>
          <Terminal />
        </span>
        <h2 id="sshTitle">SSH 연결</h2>
        <button aria-label="SSH 창 닫기" onClick={dismiss}>
          <X />
        </button>
      </div>
      <p id="sshIntro">
        기기가 켜져 있으면 등록한 PC 또는 Mac에서 통화 없이 관리할 수 있습니다.{" "}
        <a href={guide} target="_blank" rel="noreferrer">
          연결 도구 설치 <ExternalLink size={15} />
        </a>
      </p>
      <div className="sshModes" role="group" aria-label="SSH 연결 방식">
        <button
          aria-pressed={!relay}
          onClick={() => {
            setRelay(false);
            setCopied("");
          }}
        >
          <Network />
          직접 연결
        </button>
        <button
          aria-pressed={relay}
          onClick={() => {
            setRelay(true);
            setCopied("");
          }}
        >
          <Route />
          중계 연결
        </button>
      </div>
      {relay && (
        <p className="sshRelay">
          중계 서버 설정 파일을 이 컴퓨터의 <code>Downloads/turn-credentials.json</code>에 준비하세요.
        </p>
      )}
      {!ticket ? (
        <>
          <p className="sshInfo">
            최대 3분 동안 한 번 쓸 수 있는 터널 비밀번호를 발급합니다. 연결 후에는 라즈베리파이 계정으로
            다시 인증합니다.
          </p>
          <button className="primary" disabled={busy} onClick={issue}>
            <KeyRound />
            {busy ? "발급 중…" : "SSH 연결 정보 발급"}
          </button>
        </>
      ) : (
        <>
          <div className="sshTime">
            <Timer size={18} />
            터널 연결까지 남은 시간
            <b role="timer">
              {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}
            </b>
          </div>
          <ol className="sshSteps">
            <li>
              <h3>컴퓨터 터미널에서 연결 도구를 먼저 실행하세요.</h3>
              {field("연결 명령", command)}
              <p>
                {user === "PI_USER" ? "PI_USER를 기기 계정으로 바꿔 주세요." :
                  "기기 계정이 로그인 아이디와 다르면 --user 뒤의 이름을 바꿔 주세요."}
              </p>
            </li>
            <li>
              <h3>터널 비밀번호를 물으면 한 번만 입력하세요.</h3>
              {field("터널 비밀번호", ticket.password, true)}
            </li>
            <li>
              <h3>SSH가 열리면 라즈베리파이 계정으로 로그인하세요.</h3>
              <p>
                주소 <code>{address}</code> · 포트 <code>{port}</code>
              </p>
              <details>
                <summary>
                  별도 터미널에서 접속할 때 <ChevronDown size={16} />
                </summary>
                <p>
                  첫 명령 끝에 <code>--listen</code>을 붙여 실행한 경우에만 아래 명령을 사용하세요.
                </p>
                {field(
                  "SSH 명령",
                  `ssh -F none -o HostKeyAlias=tele-helper -o StrictHostKeyChecking=yes -o UserKnownHostsFile=~/.tele-helper/known_hosts -o ClearAllForwardings=yes -p ${port} ${address}`,
                )}
              </details>
            </li>
          </ol>
          <p className="sshEnd">
            이 창을 닫으면 미사용 발급 정보가 취소됩니다. 이미 연결한 SSH는 터미널에서 <code>exit</code>
            로 종료하세요.
          </p>
        </>
      )}
      <div role="status" className="sshCopied">
        {copied && `${copied} 복사 완료`}
      </div>
      {error && (
        <p className="warning" role="alert">
          {error}
        </p>
      )}
    </dialog>
  );
}
