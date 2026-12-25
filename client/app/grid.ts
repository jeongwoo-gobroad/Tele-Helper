export type Region = { x: number; y: number; w: number; h: number };
type Geometry = Region & { columns: number; fullFrame?: boolean; revision?: number };
export const fallback: Geometry = { x: 0, y: 0, w: 1, h: 1, columns: 4 };

export function readGeometry(message: string): Geometry | null | undefined {
  if (message.length > 512) return;
  let grid;
  try {
    grid = JSON.parse(message);
  } catch {
    return;
  }
  if (grid?.type !== "grid") return;
  if (grid.missing === true) return null;
  const { x, y, w, h, columns, fullFrame, revision } = grid;
  if (![x, y, w, h].every(Number.isFinite) || ![2, 4, 8].includes(columns)) return;
  if (x < 0 || y < 0 || w <= 0 || h <= 0 || x + w > 1 || y + h > 1) return;
  if (fullFrame !== undefined && typeof fullFrame !== "boolean") return;
  if (revision !== undefined && (!Number.isSafeInteger(revision) || revision < 0)) return;
  // 카메라 전체 화면은 가로로 길 수도 있어요.
  if (Math.round(w * 480) < 1 || Math.round(h * 960) < 1) return;
  if (!fullFrame && ((2 * h) / w < 1 || (2 * h) / w > 3)) return;
  const area: Geometry = { x, y, w, h, columns };
  if (fullFrame !== undefined) area.fullFrame = fullFrame;
  if (revision !== undefined) area.revision = revision;
  return area;
}

export function sameFrame(a: Geometry | null, b: Geometry | null) {
  return a !== null && b !== null && a.revision === b.revision && a.fullFrame === b.fullFrame;
}

export function markForFrame<T extends { type: "point" | "box" | "clear" }>(area: Geometry, mark: T) {
  return area.revision === undefined ? mark : { ...mark, revision: area.revision };
}

export function rowCount({ w, h }: Region, columns: number) {
  // 영상의 가로세로는 480×960이고, 표시 영역은 비율 좌표다.
  const cell = Math.round(w * 480) / columns;
  const height = Math.round(960 * h);
  const low = Math.max(1, Math.floor(height / cell));
  return Math.min(24, Math.abs(height / low - cell) <= Math.abs(height / (low + 1) - cell) ? low : low + 1);
}

export function boxAt(area: Region, columns: number, x: number, y: number): Region | null {
  const rows = rowCount(area, columns);
  const w = area.w / columns,
    h = area.h / rows;
  const col = Math.floor((x - area.x) / w),
    row = Math.floor((y - area.y) / h);
  if (col < 0 || row < 0 || col >= columns || row >= rows) return null;
  return { x: area.x + col * w, y: area.y + row * h, w, h };
}
