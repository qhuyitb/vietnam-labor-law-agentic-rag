import Link from "next/link";
import type { ReactNode } from "react";

export interface Delta {
  text: string;
  dir: "up" | "down" | "flat";
}

// Thẻ số ở trang Tổng quan: nhãn, giá trị, dòng phụ và mức đổi so với kỳ trước. `better` cho biết
// chiều nào là tốt (tỉ lệ trả lời được tăng là tốt, thời gian trả lời tăng là xấu) để tô màu mức đổi.
export function StatCard({
  label,
  value,
  hint,
  delta,
  deltaNote,
  better = "up",
  href,
}: {
  label: string;
  value: string;
  hint?: ReactNode;
  delta?: Delta;
  // Mức đổi so với cái gì, ví dụ "so với 7 ngày trước"
  deltaNote?: string;
  better?: "up" | "down" | "none";
  href?: string;
}) {
  const tone =
    !delta || delta.dir === "flat" || better === "none"
      ? "flat"
      : delta.dir === better
        ? "good"
        : "bad";
  const body = (
    <>
      <span className="adm-stat-label">{label}</span>
      <span className="adm-stat-value">{value}</span>
      {hint && <span className="adm-stat-hint">{hint}</span>}
      {delta && (
        <span className="adm-stat-delta">
          <span className={`adm-delta adm-delta-${tone}`}>{delta.text}</span>
          {deltaNote && <span className="muted">{deltaNote}</span>}
        </span>
      )}
    </>
  );
  return href ? (
    <Link href={href} className="adm-stat adm-stat-link">
      {body}
    </Link>
  ) : (
    <div className="adm-stat">{body}</div>
  );
}
