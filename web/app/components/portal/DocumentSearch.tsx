"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import {
  getDocumentTypes,
  listPublicDocuments,
  type PublicDocumentFilters,
} from "@/lib/api.ts";
import { formatDate } from "@/lib/format.ts";
import { EFFECT_LABELS, effectLabel, effectTone } from "@/lib/labels.ts";

import { Pager, count } from "../Pager";
import { useLoad } from "../useLoad";

// Hiệu lực hay dùng để lọc, theo thứ tự hiện trên cột lọc
const EFFECTS = ["in_force", "expired_partial", "not_yet_in_force", "expired_total"];

// Tra cứu văn bản trong kho cho mọi người (không cần đăng nhập): cột lọc bên trái, kết quả bên phải
export function DocumentSearch() {
  const [filters, setFilters] = useState<PublicDocumentFilters>({ page: 1 });
  const [draft, setDraft] = useState("");
  const { data: page, error, busy } = useLoad(filters, listPublicDocuments);
  const { data: types } = useLoad(0, getDocumentTypes);
  const top = useRef<HTMLElement>(null);
  const active = Boolean(filters.q || filters.doc_type || filters.eff_effect);

  function search(e: FormEvent) {
    e.preventDefault();
    setFilters((f) => ({ ...f, q: draft.trim(), page: 1 }));
  }

  // Đổi trang thì cuộn về đầu danh sách, khỏi phải kéo ngược từ cuối trang
  function goPage(p: number) {
    setFilters((f) => ({ ...f, page: p }));
    top.current?.scrollIntoView({ block: "start" });
  }

  const pick = (key: "doc_type" | "eff_effect", value: string | undefined) =>
    setFilters((f) => ({ ...f, [key]: value, page: 1 }));

  return (
    <div className="portal page-enter">
      <header className="page-head">
        <h1>Tra cứu văn bản</h1>
        <p className="muted">
          Tìm văn bản pháp luật lao động trong kho của hệ thống, xem hiệu lực và đọc nguyên văn từng
          Điều.
        </p>
        <form className="search-bar" onSubmit={search}>
          <input
            type="search"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Số hiệu hoặc tên văn bản, ví dụ 45/2019/QH14 hoặc lương tối thiểu"
            aria-label="Tìm văn bản"
          />
          <button type="submit">Tìm</button>
        </form>
      </header>

      <div className="search-layout">
        <aside className="filter-panel" aria-label="Bộ lọc">
          {/* Số kết quả đứng đầu khung bộ lọc (đổi theo bộ lọc), để cột kết quả bắt đầu ngay bằng thẻ đầu
              tiên, thẳng hàng với khung này */}
          <div className="results-head" aria-live="polite">
            <span>
              {page ? `${count(page.total)} văn bản` : "Đang tải…"}
              {busy && page ? " · đang tải…" : ""}
            </span>
            {active && (
              <button
                type="button"
                className="link-button small"
                onClick={() => {
                  setDraft("");
                  setFilters({ page: 1 });
                }}
              >
                Xóa bộ lọc
              </button>
            )}
          </div>
          {/* Mỗi nhóm đóng/mở được; tên đang chọn hiện ngay trên tiêu đề nên đóng lại vẫn biết đang lọc gì */}
          <details className="filter-group">
            <summary>
              <span>Loại văn bản</span>
              <span className="filter-current">{filters.doc_type ?? "Tất cả"}</span>
            </summary>
            <ul className="filter-list">
              <li>
                <button
                  type="button"
                  className={!filters.doc_type ? "filter-item active" : "filter-item"}
                  onClick={() => pick("doc_type", undefined)}
                >
                  Tất cả
                </button>
              </li>
              {types?.map((t) => (
                <li key={t}>
                  <button
                    type="button"
                    className={filters.doc_type === t ? "filter-item active" : "filter-item"}
                    onClick={() => pick("doc_type", t)}
                  >
                    {t}
                  </button>
                </li>
              ))}
            </ul>
          </details>
          <details className="filter-group" open>
            <summary>
              <span>Hiệu lực</span>
              <span className="filter-current">
                {filters.eff_effect ? EFFECT_LABELS[filters.eff_effect] : "Tất cả"}
              </span>
            </summary>
            <ul className="filter-list">
              <li>
                <button
                  type="button"
                  className={!filters.eff_effect ? "filter-item active" : "filter-item"}
                  onClick={() => pick("eff_effect", undefined)}
                >
                  Tất cả
                </button>
              </li>
              {EFFECTS.map((e) => (
                <li key={e}>
                  <button
                    type="button"
                    className={filters.eff_effect === e ? "filter-item active" : "filter-item"}
                    onClick={() => pick("eff_effect", e)}
                  >
                    <span className={`dot tone-${effectTone(e)}`} aria-hidden="true" />
                    {EFFECT_LABELS[e]}
                  </button>
                </li>
              ))}
            </ul>
          </details>
        </aside>

        <section className="results" ref={top}>
          {error && <p className="error">{error}</p>}

          <ul className="doc-list">
            {page?.items.map((d) => (
              <li key={d.doc_id} className="doc-item">
                <div className="doc-item-top">
                  {d.doc_type && <span className="doc-type">{d.doc_type}</span>}
                  <span className={`badge tone-${effectTone(d.eff_effect)}`}>
                    {effectLabel(d.eff_effect)}
                  </span>
                </div>
                <Link href={`/documents/${encodeURIComponent(d.doc_id)}`} className="doc-title">
                  {d.title}
                </Link>
                <div className="doc-meta">
                  {d.doc_num && <span>Số hiệu: {d.doc_num}</span>}
                  {d.issue_date && <span>Ban hành: {formatDate(d.issue_date)}</span>}
                </div>
              </li>
            ))}
            {page && page.items.length === 0 && (
              <li className="empty-state">
                Không có văn bản nào khớp. Thử từ khóa khác hoặc bỏ bớt bộ lọc.
              </li>
            )}
          </ul>
          {page && <Pager page={page} busy={busy} onPage={goPage} />}
        </section>
      </div>
    </div>
  );
}
