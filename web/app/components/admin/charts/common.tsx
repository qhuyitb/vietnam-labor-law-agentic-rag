import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { formatDate } from "@/lib/format.ts";

// Phần dùng chung của các biểu đồ theo ngày: đo bề rộng khung, lề, nhãn trục, chú thích, tooltip.
// Vẽ theo pixel thật (đo bằng ResizeObserver) thay vì viewBox co giãn, để chữ trên trục không méo.

export const PAD = { top: 12, right: 8, bottom: 26, left: 44 };

export interface Series {
  key: string;
  label: string;
  // Màu CSS, thường là biến var(--adm-c-…)
  color: string;
}

export function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

// "2026-11-26" → "26/11"
export function shortDay(day: string): string {
  return formatDate(day).slice(0, 5);
}

// Ngày nào có nhãn trên trục x: thưa dần theo bề rộng, luôn giữ ngày cuối (hôm nay)
export function showDayLabel(i: number, n: number, plotWidth: number): boolean {
  const room = Math.max(2, Math.floor(plotWidth / 46));
  const every = Math.ceil(n / room);
  return (n - 1 - i) % every === 0;
}

export function Legend({ series }: { series: readonly Series[] }) {
  return (
    <ul className="adm-legend">
      {series.map((s) => (
        <li key={s.key}>
          <span className="adm-swatch" style={{ background: s.color }} aria-hidden="true" />
          {s.label}
        </li>
      ))}
    </ul>
  );
}

// Lưới ngang, nhãn trục y và trục x (ngày)
export function Axes({
  ticks,
  top,
  days,
  width,
  height,
  format,
}: {
  ticks: number[];
  top: number;
  days: string[];
  width: number;
  height: number;
  format: (v: number) => string;
}) {
  const plotW = width - PAD.left - PAD.right;
  const band = days.length ? plotW / days.length : plotW;
  return (
    <g className="adm-axes" aria-hidden="true">
      {ticks.map((t) => {
        const y = PAD.top + height - (top > 0 ? (t / top) * height : 0);
        return (
          <g key={t}>
            <line x1={PAD.left} x2={width - PAD.right} y1={y} y2={y} className="adm-gridline" />
            <text x={PAD.left - 8} y={y} dy="0.32em" textAnchor="end">
              {format(t)}
            </text>
          </g>
        );
      })}
      {days.map((d, i) =>
        showDayLabel(i, days.length, plotW) ? (
          <text
            key={d}
            x={PAD.left + band * (i + 0.5)}
            y={PAD.top + height + 18}
            textAnchor="middle"
          >
            {shortDay(d)}
          </text>
        ) : null,
      )}
    </g>
  );
}

export interface TipRow {
  label: string;
  value: string;
  color?: string;
}

// Tooltip số liệu của một ngày, đặt cạnh cột/điểm đang rê (không che cột đó): nửa trái thì nằm bên
// phải, nửa phải thì nằm bên trái; vẫn tràn (màn hình hẹp) thì kẹp vào trong khung biểu đồ.
// `gap` là nửa bề rộng cột ngày.
export function Tooltip({
  x,
  gap,
  width,
  title,
  rows,
  footer,
}: {
  x: number;
  gap: number;
  width: number;
  title: string;
  rows: TipRow[];
  footer?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);

  // Vị trí phụ thuộc bề rộng thật của tooltip nên đặt sau khi đo, trước khi trình duyệt vẽ
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const w = el.offsetWidth;
    const want = x < width / 2 ? x + gap + 6 : x - gap - 6 - w;
    el.style.left = `${Math.max(0, Math.min(want, width - w))}px`;
  }, [x, gap, width, title]);

  return (
    <div ref={ref} className="adm-tooltip" role="status">
      <strong>{title}</strong>
      {rows.map((r) => (
        <span key={r.label} className="adm-tooltip-row">
          {r.color && <span className="adm-swatch" style={{ background: r.color }} />}
          <span>{r.label}</span>
          <b>{r.value}</b>
        </span>
      ))}
      {footer && <span className="adm-tooltip-foot">{footer}</span>}
    </div>
  );
}

// Lớp chữ đè giữa vùng vẽ khi không có dữ liệu (trục vẫn vẽ để thấy khung)
export function EmptyNote({ text }: { text: string }) {
  return <div className="adm-chart-empty">{text}</div>;
}
