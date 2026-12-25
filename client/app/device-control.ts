export type DeviceState =
  | { state: "offline" | "idle" | "pending"; version: number }
  | { state: "active"; version: number; image: string };

export function readDevice(raw: string): DeviceState | undefined {
  if (raw.length > 61000) return;
  try {
    const { type, state, version, image } = JSON.parse(raw);
    if (type !== "device" || !Number.isSafeInteger(version) || version < 1) return;
    if (state === "idle" || state === "pending" || state === "offline") return { state, version };
    if (state === "active" && typeof image === "string" && /^\/9j\/[A-Za-z0-9+/]+=*$/.test(image))
      return { state, version, image: "data:image/jpeg;base64," + image };
  } catch {
    return;
  }
}

export function deviceTap(version: number, x: number, y: number) {
  if (![x, y].every((v) => v >= 0 && v < 1)) return;
  return { type: "device-tap", version, x, y };
}
