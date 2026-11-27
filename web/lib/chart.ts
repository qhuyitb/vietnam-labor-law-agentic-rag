// Phép tính thuần cho số liệu ở trang Tổng quan (biểu đồ do Recharts vẽ, xem charts/DayCharts.tsx).

export function pct(part: number, total: number): string {
  return total > 0 ? `${Math.round((part / total) * 100)}%` : "—";
}

export function delta(cur: number, prev: number): { text: string; dir: "up" | "down" | "flat" } {
  if (prev === 0) return cur > 0 ? { text: "mới", dir: "up" } : { text: "—", dir: "flat" };
  const p = Math.round(((cur - prev) / prev) * 100);
  if (p === 0) return { text: "0%", dir: "flat" };
  return p > 0 ? { text: `+${p}%`, dir: "up" } : { text: `−${-p}%`, dir: "down" };
}

export function formatMs(ms: number | null): string {
  if (ms === null) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(1).replace(".", ",")} s`;
}

// Chênh lệch tỉ lệ giữa hai kỳ theo điểm phần trăm ("+3 điểm"); kỳ nào không có mẫu thì "—"
export function pointDelta(
  part: number,
  total: number,
  prevPart: number,
  prevTotal: number,
): { text: string; dir: "up" | "down" | "flat" } {
  if (total <= 0 || prevTotal <= 0) return { text: "—", dir: "flat" };
  const p = Math.round((part / total) * 100) - Math.round((prevPart / prevTotal) * 100);
  if (p === 0) return { text: "0 điểm", dir: "flat" };
  return p > 0 ? { text: `+${p} điểm`, dir: "up" } : { text: `−${-p} điểm`, dir: "down" };
}
