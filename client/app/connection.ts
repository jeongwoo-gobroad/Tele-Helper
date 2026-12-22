// 잠깐 끊긴 같은 통화만 기다려요. 끊어진 연결을 새로 시작하지는 않아요.
export function watchConnection(
  pc: RTCPeerConnection,
  pause: (waiting: boolean) => void,
  end: () => void,
) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  function stop() {
    pc.removeEventListener("connectionstatechange", changed);
    clearTimeout(timer);
    timer = undefined;
  }
  function changed() {
    switch (pc.connectionState) {
      case "failed":
      case "closed":
        stop();
        end();
        break;
      case "disconnected":
        if (timer !== undefined) break;
        pause(true);
        timer = setTimeout(() => {
          if (pc.connectionState === "connected") return changed();
          stop();
          end();
        }, 10_000);
        break;
      case "connected":
        if (timer === undefined) break;
        clearTimeout(timer);
        timer = undefined;
        pause(false);
    }
  }
  pc.addEventListener("connectionstatechange", changed);
  return stop;
}
