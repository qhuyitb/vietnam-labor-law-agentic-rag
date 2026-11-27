import { ChevronLeftIcon, ChevronRightIcon } from "lucide-react";
import type { ReactNode } from "react";

import type { Tone } from "@/lib/labels.ts";
import { pageItems } from "@/lib/pagination.ts";
import type { Page } from "@/lib/types.ts";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

// Khối dựng dùng chung của các mục quản trị (tiêu đề trang, bộ lọc, nhãn màu, chuyển trang, bảng).

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">
      {children}
    </p>
  );
}

const TONE_CLASS: Record<Tone | "info", string> = {
  ok: "bg-ok-soft text-ok",
  warn: "bg-seal-soft text-seal-foreground",
  bad: "bg-bad-soft text-bad",
  unknown: "bg-muted text-muted-foreground",
  info: "bg-accent text-accent-foreground",
};

// Nhãn màu theo mức (lý do, kết quả, trạng thái); màu luôn đi kèm chữ, không dùng màu đơn thuần
export function ToneBadge({ tone, children }: { tone: Tone | "info"; children: ReactNode }) {
  return (
    <Badge variant="secondary" className={`border-0 font-medium whitespace-nowrap ${TONE_CLASS[tone]}`}>
      {children}
    </Badge>
  );
}

// Ô chọn của bộ lọc. Base UI không nhận "" làm giá trị nên lựa chọn "tất cả" dùng giá trị thay thế.
const ALL = "__all";
export function FilterSelect({
  label,
  value,
  options,
  onChange,
  className = "",
}: {
  label: string;
  value: string;
  options: readonly { value: string; label: string }[];
  onChange: (value: string) => void;
  className?: string;
}) {
  const items = options.map((o) => ({ value: o.value || ALL, label: o.label }));
  return (
    <Select
      items={items}
      value={value || ALL}
      onValueChange={(v) => onChange(v === ALL || v == null ? "" : String(v))}
    >
      <SelectTrigger aria-label={label} className={`min-w-40 max-md:h-10 ${className}`}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {items.map((o) => (
          <SelectItem key={o.value} value={o.value}>
            {o.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

// Thanh chuyển trang: trước, các số trang (… thay chỗ bị bỏ qua), sau
export function AdminPager<T>({
  page,
  busy,
  onPage,
}: {
  page: Page<T>;
  busy: boolean;
  onPage: (n: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(page.total / page.page_size));
  if (pages <= 1) return null;
  return (
    <nav aria-label="Chuyển trang" className="flex flex-wrap items-center justify-between gap-2">
      <span className="text-sm text-muted-foreground tabular-nums">
        Trang {page.page}/{pages}
      </span>
      <div className="flex items-center gap-1">
        <Button
          variant="outline"
          size="icon"
          className="max-md:size-10"
          disabled={busy || page.page <= 1}
          onClick={() => onPage(page.page - 1)}
          aria-label="Trang trước"
        >
          <ChevronLeftIcon />
        </Button>
        {pageItems(page.page, pages).map((p, i) =>
          p === null ? (
            <span key={`gap-${i}`} className="px-1 text-muted-foreground" aria-hidden="true">
              …
            </span>
          ) : (
            <Button
              key={p}
              variant={p === page.page ? "default" : "ghost"}
              size="icon"
              className="tabular-nums max-md:hidden"
              disabled={busy}
              aria-current={p === page.page ? "page" : undefined}
              onClick={() => onPage(p)}
            >
              {p}
            </Button>
          ),
        )}
        <Button
          variant="outline"
          size="icon"
          className="max-md:size-10"
          disabled={busy || page.page >= pages}
          onClick={() => onPage(page.page + 1)}
          aria-label="Trang sau"
        >
          <ChevronRightIcon />
        </Button>
      </div>
    </nav>
  );
}

// Lớp cho <Table> của shadcn: dưới 768px mỗi dòng thành một thẻ, mỗi ô hiện nhãn cột từ `data-label`
// (ô không có data-label thì không hiện nhãn), không cuộn ngang.
export const CARD_TABLE =
  "max-md:[&_thead]:hidden max-md:[&_tbody]:flex max-md:[&_tbody]:flex-col max-md:[&_tbody]:gap-2 " +
  "max-md:[&_tr]:relative max-md:[&_tr]:flex max-md:[&_tr]:flex-col max-md:[&_tr]:gap-1 max-md:[&_tr]:rounded-lg max-md:[&_tr]:border max-md:[&_tr]:bg-card max-md:[&_tr]:p-3 " +
  "max-md:[&_td]:flex max-md:[&_td]:gap-2 max-md:[&_td]:p-0 max-md:[&_td]:whitespace-normal " +
  "max-md:[&_td[data-label]]:before:w-28 max-md:[&_td[data-label]]:before:shrink-0 max-md:[&_td[data-label]]:before:text-muted-foreground max-md:[&_td[data-label]]:before:content-[attr(data-label)]";
