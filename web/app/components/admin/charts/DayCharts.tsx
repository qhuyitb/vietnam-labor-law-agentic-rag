import { Bar, BarChart, CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts";

import {
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";

export interface DaySeries {
  key: string;
  label: string;
  // Màu là biến CSS (token trong app/(admin)/admin.css), đã có bản tối
  color: string;
}

type Row = { day: string } & Record<string, number | string | null>;

// "2026-11-27" -> "27/11"
export function shortDay(day: string): string {
  const [, m, d] = day.split("-");
  return `${d}/${m}`;
}

// "2026-11-27" -> "27/11/2026" cho tooltip
function longDay(day: unknown): string {
  if (typeof day !== "string") return "";
  const [y, m, d] = day.split("-");
  return `${d}/${m}/${y}`;
}

function configOf(series: readonly DaySeries[]): ChartConfig {
  return Object.fromEntries(series.map((s) => [s.key, { label: s.label, color: s.color }]));
}

// Ghi chú giữa vùng biểu đồ khi kỳ không có dữ liệu; trục vẫn vẽ để thấy đủ các ngày
function EmptyNote({ text }: { text: string }) {
  return (
    <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
      <span className="rounded-md bg-card/90 px-3 py-1.5 text-sm text-muted-foreground ring-1 ring-border">
        {text}
      </span>
    </div>
  );
}

// Cột chồng theo ngày. `onDayClick` (nếu có) mở danh sách câu hỏi của ngày được bấm.
export function StackedDayChart({
  label,
  rows,
  series,
  empty,
  emptyText,
  height = 260,
  onDayClick,
}: {
  label: string;
  rows: Row[];
  series: readonly DaySeries[];
  empty: boolean;
  emptyText: string;
  height?: number;
  onDayClick?: (day: string) => void;
}) {
  const last = series.length - 1;
  return (
    <figure className="relative m-0" aria-label={label}>
      <ChartContainer
        config={configOf(series)}
        className="aspect-auto w-full"
        style={{ height }}
        role="img"
        aria-label={label}
      >
        <BarChart data={rows} margin={{ top: 4, right: 4, left: -16, bottom: 0 }} barCategoryGap="18%">
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="day"
            tickLine={false}
            axisLine={false}
            tickMargin={8}
            minTickGap={12}
            tickFormatter={shortDay}
          />
          <YAxis tickLine={false} axisLine={false} allowDecimals={false} width={44} />
          {!empty && (
            <ChartTooltip
              cursor={{ fill: "var(--muted)" }}
              content={<ChartTooltipContent labelFormatter={longDay} />}
            />
          )}
          {/* Giữ thứ tự chuỗi như thứ tự chồng cột (mặc định Recharts xếp theo tên) */}
          <ChartLegend
            itemSorter={null}
            content={<ChartLegendContent className="flex-wrap gap-x-4 gap-y-1.5 [&>div]:whitespace-nowrap" />}
          />
          {series.map((s, i) => (
            <Bar
              key={s.key}
              dataKey={s.key}
              stackId="a"
              fill={`var(--color-${s.key})`}
              radius={i === last ? [3, 3, 0, 0] : 0}
              // Từng chuỗi mọc lên nối nhau từ dưới lên
              animationBegin={i * 90}
              animationDuration={550}
              animationEasing="ease-out"
              className={onDayClick ? "cursor-pointer" : undefined}
              onClick={onDayClick ? (d: { payload?: Row }) => d.payload && onDayClick(d.payload.day) : undefined}
            />
          ))}
        </BarChart>
      </ChartContainer>
      {empty && <EmptyNote text={emptyText} />}
    </figure>
  );
}

// Đường theo ngày (thời gian trả lời p50/p95); ngày không có số liệu (null) làm đứt đường
export function LineDayChart({
  label,
  rows,
  series,
  empty,
  emptyText,
  format,
  height = 220,
}: {
  label: string;
  rows: Row[];
  series: readonly DaySeries[];
  empty: boolean;
  emptyText: string;
  format: (v: number) => string;
  height?: number;
}) {
  return (
    <figure className="relative m-0" aria-label={label}>
      <ChartContainer
        config={configOf(series)}
        className="aspect-auto w-full"
        style={{ height }}
        role="img"
        aria-label={label}
      >
        <LineChart data={rows} margin={{ top: 4, right: 8, left: -4, bottom: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="day"
            tickLine={false}
            axisLine={false}
            tickMargin={8}
            minTickGap={12}
            tickFormatter={shortDay}
          />
          <YAxis
            tickLine={false}
            axisLine={false}
            width={56}
            tickFormatter={(v: number) => format(v)}
          />
          {!empty && (
            <ChartTooltip
              content={
                <ChartTooltipContent
                  labelFormatter={longDay}
                  formatter={(value, name, item) => (
                    <div className="flex w-full items-center gap-2">
                      <span
                        className="size-2.5 shrink-0 rounded-[2px]"
                        style={{ background: item.color }}
                        aria-hidden="true"
                      />
                      <span className="text-muted-foreground">{name}</span>
                      <span className="ml-auto font-medium text-foreground tabular-nums">
                        {format(Number(value))}
                      </span>
                    </div>
                  )}
                />
              }
            />
          )}
          {/* Giữ thứ tự chuỗi như thứ tự chồng cột (mặc định Recharts xếp theo tên) */}
          <ChartLegend
            itemSorter={null}
            content={<ChartLegendContent className="flex-wrap gap-x-4 gap-y-1.5 [&>div]:whitespace-nowrap" />}
          />
          {series.map((s) => (
            <Line
              key={s.key}
              dataKey={s.key}
              name={s.label}
              type="monotone"
              stroke={`var(--color-${s.key})`}
              strokeWidth={2}
              dot={rows.length <= 7}
              connectNulls={false}
              animationDuration={900}
              animationEasing="ease-out"
            />
          ))}
        </LineChart>
      </ChartContainer>
      {empty && <EmptyNote text={emptyText} />}
    </figure>
  );
}
