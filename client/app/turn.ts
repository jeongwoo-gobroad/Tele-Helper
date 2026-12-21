// 한 번에 한 서버만 사용해 영상·음성·메모가 같은 중계 할당을 공유한다.
export function turnConfig(value: unknown): RTCIceServer {
  const invalid = new Error("TURN 설정 파일의 주소와 인증 정보를 확인해 주세요.");
  if (!value || typeof value !== "object") throw invalid;
  const { urls, username, credential } = value as Record<string, unknown>;
  const list = Array.isArray(urls) ? urls : [urls];
  const safeString = (item: unknown): item is string =>
    typeof item === "string" && item.length > 0 && item.length <= 1024 && !/[\s\x00-\x1f]/.test(item);
  if (!safeString(username) || !safeString(credential)) throw invalid;
  const usable = list.filter((item): item is string => {
    if (!safeString(item)) return false;
    const match =
      /^(turns?):([a-z0-9][a-z0-9.-]*\.[a-z]{2,})(?::(\d{1,5}))?(?:\?transport=(udp|tcp))?$/i.exec(item);
    if (!match || match[2].length > 253 || /\.(local|localhost|internal)$/i.test(match[2])) return false;
    if (match[2].split(".").some((part) => !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(part)))
      return false;
    if (match[3] && (+match[3] < 1 || +match[3] > 65535)) return false;
    return !/^turns:.*transport=udp$/i.test(item);
  });
  if (!usable.length || new Set(usable.map((v) => v.split(/[:?]/)[1].toLowerCase())).size !== 1)
    throw invalid;
  const url = usable.find((v) => /^turn:/i.test(v) && !/=tcp$/i.test(v)) ?? usable[0];
  return { urls: url, username, credential };
}
