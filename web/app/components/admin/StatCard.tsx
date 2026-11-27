import { ArrowDownRightIcon, ArrowUpRightIcon, MinusIcon } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

export interface Delta {
  text: string;
  dir: "up" | "down" | "flat";
}

// Một ô trong dải số liệu ở trang Tổng quan: nhãn, giá trị, dòng phụ và mức đổi so với kỳ trước.
// `better` cho biết chiều nào là tốt (tỉ lệ trả lời được tăng là tốt, thời gian trả lời tăng là xấu)
// để tô màu mức đổi. Các ô nằm chung một khối, ngăn bằng đường kẻ (xem StatBand).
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
      ? "text-muted-foreground"
      : delta.dir === better
        ? "text-ok"
        : "text-bad";
  const Arrow = !delta || delta.dir === "flat" ? MinusIcon : delta.dir === "up" ? ArrowUpRightIcon : ArrowDownRightIcon;
  const body = (
    <>
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="text-3xl font-semibold tracking-tight tabular-nums">{value}</span>
      <span className="min-h-4 text-xs text-muted-foreground">{hint}</span>
      {delta && (
        <span className="mt-1 flex flex-wrap items-center gap-x-1.5 text-xs">
          <span className={`inline-flex items-center gap-0.5 font-medium tabular-nums ${tone}`}>
            {/* Không so được (kỳ rỗng) thì chỉ hiện "—", không kèm mũi tên */}
            {delta.text !== "—" && <Arrow className="size-3.5" aria-hidden="true" />}
            {delta.text}
          </span>
          {deltaNote && <span className="text-muted-foreground">{deltaNote}</span>}
        </span>
      )}
    </>
  );
  const cell = "flex min-w-0 flex-col gap-1 bg-card p-4";
  return href ? (
    <Link
      href={href}
      className={`${cell} outline-hidden transition-colors hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset`}
    >
      {body}
    </Link>
  ) : (
    <div className={cell}>{body}</div>
  );
}

// Dải số liệu: các ô cách nhau bằng đường kẻ 1px (nền viền lộ ra giữa các ô), tự xuống hàng
export function StatBand({
  label,
  busy,
  cols = "grid-cols-2 md:grid-cols-3 xl:grid-cols-6",
  children,
}: {
  label: string;
  busy: boolean;
  // Lớp số cột theo độ rộng màn hình; số ô nên chia hết cho số cột để không còn ô trống
  cols?: string;
  children: ReactNode;
}) {
  return (
    <section
      aria-label={label}
      aria-busy={busy}
      className={`grid gap-px overflow-hidden rounded-xl border bg-border ${cols}`}
    >
      {children}
    </section>
  );
}
