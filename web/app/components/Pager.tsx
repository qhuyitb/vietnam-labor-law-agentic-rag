import { pageItems } from "@/lib/pagination.ts";
import type { Page } from "@/lib/types.ts";

// Thanh chuyển trang của trang công khai (tra cứu văn bản): trước, các số trang, sau. Khu quản trị dùng
// AdminPager (admin/ui.tsx).
export function Pager<T>({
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
    <nav className="pager" aria-label="Chuyển trang">
      <button
        type="button"
        className="secondary"
        disabled={busy || page.page <= 1}
        onClick={() => onPage(page.page - 1)}
      >
        Trước
      </button>
      <ol className="pager-pages">
        {pageItems(page.page, pages).map((p, i) =>
          p === null ? (
            <li key={`gap-${i}`} className="pager-gap" aria-hidden="true">
              …
            </li>
          ) : (
            <li key={p}>
              <button
                type="button"
                className={p === page.page ? "pager-num current" : "pager-num"}
                disabled={busy}
                aria-current={p === page.page ? "page" : undefined}
                aria-label={`Trang ${p}`}
                onClick={() => p !== page.page && onPage(p)}
              >
                {p}
              </button>
            </li>
          ),
        )}
      </ol>
      <button
        type="button"
        className="secondary"
        disabled={busy || page.page >= pages}
        onClick={() => onPage(page.page + 1)}
      >
        Sau
      </button>
    </nav>
  );
}

export function count(n: number | null): string {
  return n === null ? "không đếm được" : n.toLocaleString("vi-VN");
}
