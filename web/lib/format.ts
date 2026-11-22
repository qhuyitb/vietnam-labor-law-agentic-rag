// Định dạng ngày giờ kiểu Việt Nam.

import type { AsOfPrecision } from "./types.ts";

// "2024-07-01" → "01/07/2024"
export function formatDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return m ? `${m[3]}/${m[2]}/${m[1]}` : iso;
}

const pad = (n: number) => String(n).padStart(2, "0");

// Giờ của backend không kèm múi giờ và là UTC (PostgreSQL trong container)
export function parseServerDate(iso: string): Date {
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/.test(iso);
  return new Date(hasZone ? iso : `${iso}Z`);
}

// Đổi giờ backend sang giờ máy xem. `timeZone` chỉ để test cố định kết quả.
export function formatDateTime(iso: string, timeZone?: string): string {
  const date = parseServerDate(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(date);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${get("day")}/${get("month")}/${get("year")} ${pad(Number(get("hour")))}:${get("minute")}`;
}

// Thời điểm áp dụng luật cho câu trả lời: ngày người dùng nêu, không nêu thì quy định hiện hành.
// `undefined` là không biết (lượt mở lại từ lịch sử không có các bước xử lý): trả null để không hiện,
// khỏi đoán sai là "hiện hành".
export function appliedLaw(
  asOf: string | null | undefined,
  precision?: AsOfPrecision | null,
): string | null {
  if (asOf === undefined) return null;
  if (!asOf) return "Áp dụng quy định hiện hành";
  // Câu hỏi chỉ nêu năm thì backend lưu 01/01: ghi "năm 2019", không ghi một ngày người dùng không nói
  const m = /^(\d{4})-(\d{2})/.exec(asOf);
  if (m && precision === "year") return `Áp dụng quy định năm ${m[1]}`;
  if (m && precision === "month") return `Áp dụng quy định tháng ${m[2]}/${m[1]}`;
  return `Áp dụng quy định tại ngày ${formatDate(asOf)}`;
}

// Số trong phép tính theo cách viết Việt Nam: 5.000.000; 1,5
export function formatNumber(n: number): string {
  return new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 4 }).format(n);
}
