import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { axisTicks, stackBars } from "@/lib/chart.ts";
import { formatDate } from "@/lib/format.ts";

import { Axes, EmptyNote, Legend, PAD, Tooltip, type Series, useWidth } from "./common";

// Biểu đồ cột chồng theo ngày (SVG tự vẽ). Rê chuột vào một ngày hiện tooltip; có `hrefFor` thì bấm
// cột mở trang lọc theo ngày đó (trên màn hình cảm ứng: chạm lần đầu hiện tooltip, chạm lần nữa mới mở).
export function StackedBars({
  label,
  days,
  series,
  values,
  emptyText,
  totalLabel = "Tổng",
  hrefFor,
  height = 200,
}: {
  // Mô tả cho trình đọc màn hình (aria-label và <title>)
  label: string;
  days: string[];
  series: readonly Series[];
  // values[ngày][chuỗi], cùng thứ tự với `series`
  values: number[][];
  emptyText: string;
  totalLabel?: string;
  hrefFor?: (day: string) => string;
  height?: number;
}) {
  const router = useRouter();
  const [box, width] = useWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);
  // Loại con trỏ của lần nhấn gần nhất: chạm thì lần đầu chỉ hiện tooltip
  const pointer = useRef<string>("mouse");

  const totals = values.map((row) => row.reduce((a, b) => a + b, 0));
  const max = Math.max(0, ...totals);
  const ticks = axisTicks(max, true);
  const top = ticks[ticks.length - 1];
  const empty = max === 0;

  const plotW = Math.max(0, width - PAD.left - PAD.right);
  const band = days.length ? plotW / days.length : plotW;
  const barW = Math.min(36, Math.max(3, band * 0.62));
  const stacks = stackBars(
    values.map((v) => ({ values: v })),
    height,
    top,
  );

  function open(i: number) {
    if (hrefFor) router.push(hrefFor(days[i]));
  }

  // Chạm lần đầu vào một ngày chỉ hiện tooltip, chạm lần nữa mới mở; chuột thì mở ngay
  function onClick(i: number) {
    if (pointer.current === "touch" && active !== i) {
      setActive(i);
      return;
    }
    open(i);
  }

  const tip =
    active !== null && !empty ? (
      <Tooltip
        x={PAD.left + band * (active + 0.5)}
        gap={band / 2}
        width={width}
        title={formatDate(days[active])}
        rows={[
          ...series.map((s, k) => ({
            label: s.label,
            value: String(values[active][k]),
            color: s.color,
          })),
          { label: totalLabel, value: String(totals[active]) },
        ]}
        footer={hrefFor ? "Bấm vào cột để xem các câu hỏi ngày này" : undefined}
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
            role={hrefFor ? "group" : "img"}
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
              // Khung rỗng: chỉ vẽ lưới, không ghi số trên trục
              format={(v) => (empty ? "" : String(v))}
            />
            {days.map((day, i) => {
              const x = PAD.left + band * i;
              const summary = `${formatDate(day)}: ${totals[i]} (${series
                .map((s, k) => `${s.label} ${values[i][k]}`)
                .join(", ")})`;
              return (
                <g key={day}>
                  {active === i && (
                    <rect
                      x={x}
                      y={PAD.top}
                      width={band}
                      height={height}
                      className="adm-band-active"
                    />
                  )}
                  {stacks[i].map((seg, k) =>
                    seg.h > 0 ? (
                      <rect
                        key={series[k].key}
                        x={x + (band - barW) / 2}
                        y={PAD.top + seg.y}
                        width={barW}
                        height={seg.h}
                        fill={series[k].color}
                        className="adm-bar"
                      />
                    ) : null,
                  )}
                  {/* Vùng bắt chuột phủ cả cột, kể cả ngày không có câu nào */}
                  <rect
                    x={x}
                    y={PAD.top}
                    width={band}
                    height={height}
                    className={hrefFor ? "adm-hit adm-hit-link" : "adm-hit"}
                    onPointerEnter={(e) => {
                      // Chạm cũng phát pointerenter: để lần chạm đầu chỉ chọn ngày, không mở luôn
                      if (e.pointerType !== "touch") setActive(i);
                    }}
                    onPointerDown={(e) => {
                      pointer.current = e.pointerType;
                    }}
                    onClick={() => onClick(i)}
                    onFocus={(e) => {
                      // Chỉ focus bằng bàn phím mới chọn ngày: chạm cũng focus ô trước khi click,
                      // chọn ở đây thì lần chạm đầu đã mở luôn trang câu hỏi
                      if (e.currentTarget.matches(":focus-visible")) setActive(i);
                    }}
                    onBlur={() => setActive(null)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        open(i);
                      }
                    }}
                    tabIndex={hrefFor && !empty ? 0 : undefined}
                    role={hrefFor && !empty ? "link" : undefined}
                    aria-label={hrefFor && !empty ? summary : undefined}
                  />
                </g>
              );
            })}
          </svg>
        )}
        {empty && <EmptyNote text={emptyText} />}
        {tip}
      </div>
    </div>
  );
}
