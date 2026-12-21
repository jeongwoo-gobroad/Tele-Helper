export type Region = { x: number; y: number; w: number; h: number };
type Geometry = Region & { columns: number };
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
  const { x, y, w, h, columns } = grid;
  if (![x, y, w, h].every(Number.isFinite) || ![2, 4, 8].includes(columns)) return;
  if (x < 0 || y < 0 || w <= 0 || h <= 0 || x + w > 1 || y + h > 1) return;
  if ((2 * h) / w < 1 || (2 * h) / w > 3) return;
  return { x, y, w, h, columns };
}

export function rowCount({ w, h }: Region, columns: number) {
  // 영상의 가로세로는 480×960이고, 표시 영역은 비율 좌표다.
  const cell = Math.round(w * 480) / columns;
  const height = Math.round(960 * h);
  const low = Math.max(1, Math.floor(height / cell));
  return Math.abs(height / low - cell) <= Math.abs(height / (low + 1) - cell) ? low : low + 1;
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
