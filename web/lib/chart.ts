// Phép tính thuần cho biểu đồ SVG ở trang Tổng quan (không dùng thư viện biểu đồ).

// Số tròn nhỏ nhất ≥ n trong dãy 1, 2, 5 × 10^k; n ≤ 0 trả 1 để trục không chia cho 0
export function niceMax(n: number): number {
  if (!(n > 0)) return 1;
  const k = Math.floor(Math.log10(n));
  const base = 10 ** k;
  for (const m of [1, 2, 5, 10]) {
    const v = m * base;
    if (v >= n * (1 - 1e-12)) return Number(v.toPrecision(12));
  }
  return 10 * base;
}

// Mỗi cột một mảng đoạn xếp từ dưới lên; y là mép trên của đoạn (gốc SVG ở trên cùng)
export function stackBars(
  rows: { values: number[] }[],
  height: number,
  max: number,
): { y: number; h: number }[][] {
  const scale = max > 0 ? height / max : 0;
  return rows.map((row) => {
    let acc = 0;
    return row.values.map((v) => {
      const h = v * scale;
      acc += h;
      return { y: height - acc, h };
    });
  });
}

const num = (n: number) => String(Number(n.toFixed(2)));

// Path SVG "M…L…"; null làm đứt đoạn (điểm hợp lệ kế tiếp bắt đầu bằng M mới)
export function linePath(
  values: (number | null)[],
  width: number,
  height: number,
  max: number,
): string {
  const step = values.length > 1 ? width / (values.length - 1) : 0;
  const parts: string[] = [];
  let pen = false;
  values.forEach((v, i) => {
    if (v === null) {
      pen = false;
      return;
    }
    const y = max > 0 ? height - (v / max) * height : height;
    parts.push(`${pen ? "L" : "M"}${num(i * step)},${num(y)}`);
    pen = true;
  });
  return parts.join(" ");
}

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

// Vạch chia trục y: bước tròn (1, 2, 5 × 10^k) để có khoảng 4 vạch; `integer` cho số đếm (bước ≥ 1).
// Không có dữ liệu (max ≤ 0) vẫn trả trục 0..1 để vẽ được khung rỗng.
export function axisTicks(max: number, integer = false): number[] {
  let step = niceMax(max / 4);
  if (integer) step = Math.max(1, Math.round(step));
  const top = Math.max(1, Math.ceil(max / step - 1e-9)) * step;
  const out: number[] = [];
  for (let v = 0; v <= top + step / 2; v += step) out.push(Number(v.toPrecision(12)));
  return out;
}
