import { useState } from "react";

import { axisTicks, linePath } from "@/lib/chart.ts";
import { formatDate } from "@/lib/format.ts";

import { Axes, EmptyNote, Legend, PAD, Tooltip, type Series, useWidth } from "./common";

export interface LineSeries extends Series {
  // Một giá trị mỗi ngày; null là ngày không có số liệu (đường bị đứt ở đó)
  values: (number | null)[];
}

// Biểu đồ đường theo ngày (SVG tự vẽ), điểm đặt giữa cột ngày để thẳng hàng với biểu đồ cột.
// Rê chuột hoặc chạm vào một ngày hiện tooltip giá trị các đường.
export function LineChart({
  label,
  days,
  series,
  format,
  emptyText,
  integer = false,
  height = 200,
}: {
  label: string;
  days: string[];
  series: readonly LineSeries[];
  // Định dạng giá trị trên trục và tooltip
  format: (v: number) => string;
  emptyText: string;
  integer?: boolean;
  height?: number;
}) {
  const [box, width] = useWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);

  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  const max = Math.max(0, ...all);
  const empty = all.length === 0;
  const ticks = axisTicks(max, integer);
  const top = ticks[ticks.length - 1];

  const plotW = Math.max(0, width - PAD.left - PAD.right);
  const band = days.length ? plotW / days.length : plotW;
  const xOf = (i: number) => PAD.left + band * (i + 0.5);
  const yOf = (v: number) => PAD.top + height - (top > 0 ? (v / top) * height : 0);

  const tip =
    active !== null && !empty ? (
      <Tooltip
        x={xOf(active)}
        gap={band / 2}
        width={width}
        title={formatDate(days[active])}
        rows={series.map((s) => {
          const v = s.values[active];
          return { label: s.label, value: v === null ? "—" : format(v), color: s.color };
        })}
      />
    ) : null;

  return (
    <div className="adm-chart">
      <Legend series={series} />
      <div className="adm-chart-box" ref={box} style={{ height: height + PAD.top + PAD.bottom }}>
        {width > 0 && (
          <svg
            width={width}
            height={height + PAD.top + PAD.bottom}
            role="img"
            aria-label={label}
            onMouseLeave={() => setActive(null)}
          >
            <title>{label}</title>
            <Axes
              ticks={ticks}
              top={top}
              days={days}
              width={width}
              height={height}
              format={(v) => (empty ? "" : format(v))}
            />
            {active !== null && !empty && (
              <line
                x1={xOf(active)}
                x2={xOf(active)}
                y1={PAD.top}
                y2={PAD.top + height}
                className="adm-guide"
              />
            )}
            {series.map((s) => (
              <g key={s.key} style={{ color: s.color }}>
                <path
                  d={linePath(s.values, Math.max(0, plotW - band), height, top)}
                  transform={`translate(${PAD.left + band / 2},${PAD.top})`}
                  className="adm-line"
                />
                {s.values.map((v, i) =>
                  v === null ? null : (
                    <circle
                      key={i}
                      cx={xOf(i)}
                      cy={yOf(v)}
                      r={active === i ? 4.5 : days.length > 14 ? 2 : 3}
                      className="adm-dot"
                    />
                  ),
                )}
              </g>
            ))}
            {days.map((day, i) => (
              <rect
                key={day}
                x={PAD.left + band * i}
                y={PAD.top}
                width={band}
                height={height}
                className="adm-hit"
                onPointerEnter={() => setActive(i)}
                onClick={() => setActive(i)}
              />
            ))}
          </svg>
        )}
        {empty && <EmptyNote text={emptyText} />}
        {tip}
      </div>
    </div>
  );
}
