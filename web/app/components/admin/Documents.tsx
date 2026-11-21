"use client";

import { useState, type FormEvent } from "react";

import {
  disableDocument,
  enableDocument,
  errorMessage,
  getDocument,
  listDocuments,
  type DocumentFilters,
} from "@/lib/api.ts";
import { formatDate, formatDateTime } from "@/lib/format.ts";
import {
  EFFECT_LABELS,
  MAX_REASON_CHARS,
  effectLabel,
  effectTone,
  relationDirection,
} from "@/lib/labels.ts";
import type { LegalDocument, LegalDocumentDetail } from "@/lib/types.ts";

import { Pager, count } from "./Pager";
import { useLoad } from "../useLoad";

// AD04: xem kho văn bản và cho ngừng/dùng lại một văn bản. Không sửa nội dung văn bản ở đây;
// thêm hay cập nhật văn bản đi qua pipeline nạp dữ liệu (AD05).
export function Documents() {
  const [filters, setFilters] = useState<DocumentFilters>({ disabled: "", page: 1 });
  const [draft, setDraft] = useState("");
  const { data: page, error: loadError, busy, patch } = useLoad(filters, listDocuments);
  const [detail, setDetail] = useState<LegalDocumentDetail | null>(null);
  const [opening, setOpening] = useState<string | null>(null);
  const [actionError, setError] = useState<string | null>(null);
  const error = actionError ?? loadError;

  function search(e: FormEvent) {
    e.preventDefault();
    setFilters((f) => ({ ...f, q: draft.trim(), page: 1 }));
  }

  async function open(docId: string) {
    setOpening(docId);
    try {
      setDetail(await getDocument(docId));
      setError(null);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setOpening(null);
    }
  }

  // Cập nhật dòng trong bảng và khung chi tiết sau khi ngừng/dùng lại
  function apply(updated: LegalDocument) {
    setError(null);
    patch((p) => ({
      ...p,
      items: p.items.map((d) => (d.doc_id === updated.doc_id ? updated : d)),
    }));
    setDetail((d) => (d && d.doc_id === updated.doc_id ? { ...d, ...updated } : d));
  }

  async function toggle(doc: LegalDocument) {
    try {
      if (doc.disabled) {
        apply(await enableDocument(doc.doc_id));
        return;
      }
      const reason = window.prompt(
        `Ngừng sử dụng “${doc.doc_num ?? doc.title}”? Hệ thống sẽ không trích dẫn văn bản này nữa.\nLý do (không bắt buộc):`,
        "",
      );
      if (reason === null) return;
      if (reason.trim().length > MAX_REASON_CHARS) {
        return setError(
          `Lý do tối đa ${MAX_REASON_CHARS} ký tự (bạn nhập ${reason.trim().length}).`,
        );
      }
      apply(await disableDocument(doc.doc_id, reason.trim()));
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <section>
      <h2>Văn bản</h2>
      <form className="filters" onSubmit={search}>
        <input
          type="search"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Tìm theo số hiệu hoặc tên văn bản"
          aria-label="Tìm văn bản"
        />
        <select
          value={filters.eff_effect ?? ""}
          onChange={(e) =>
            setFilters((f) => ({ ...f, eff_effect: e.target.value || undefined, page: 1 }))
          }
          aria-label="Hiệu lực"
        >
          <option value="">Mọi hiệu lực</option>
          {Object.entries(EFFECT_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <select
          value={filters.disabled ?? ""}
          onChange={(e) =>
            setFilters((f) => ({
              ...f,
              disabled: e.target.value as DocumentFilters["disabled"],
              page: 1,
            }))
          }
          aria-label="Tình trạng sử dụng"
        >
          <option value="">Đang dùng và đã ngừng</option>
          <option value="false">Đang dùng</option>
          <option value="true">Đã ngừng dùng</option>
        </select>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={filters.conflict ?? false}
            onChange={(e) => setFilters((f) => ({ ...f, conflict: e.target.checked, page: 1 }))}
          />
          Chỉ văn bản mâu thuẫn hiệu lực
        </label>
        <button type="submit" className="secondary">
          Tìm
        </button>
        {page && <span className="muted">{count(page.total)} văn bản</span>}
      </form>

      {error && <p className="error">{error}</p>}

      <div className={detail ? "split" : undefined}>
        <div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Số hiệu</th>
                  <th>Tên văn bản</th>
                  <th>Ban hành</th>
                  <th>Hiệu lực</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {page?.items.map((d) => (
                  <tr key={d.doc_id} className={detail?.doc_id === d.doc_id ? "selected" : undefined}>
                    <td className="nowrap">{d.doc_num ?? d.doc_id}</td>
                    <td>
                      <button
                        type="button"
                        className="link-button"
                        onClick={() => void open(d.doc_id)}
                        disabled={opening !== null}
                      >
                        {d.title}
                      </button>
                      {opening === d.doc_id && <span className="muted small"> đang mở…</span>}
                    </td>
                    <td className="nowrap">{d.issue_date ? formatDate(d.issue_date) : ""}</td>
                    <td>
                      <span className={`badge tone-${effectTone(d.eff_effect)}`}>
                        {effectLabel(d.eff_effect)}
                      </span>
                      {d.validity_conflict && (
                        <span className="badge tone-warn" title="Dữ liệu hiệu lực của vbpl tự mâu thuẫn">
                          Mâu thuẫn
                        </span>
                      )}
                      {d.disabled && <span className="badge tone-bad">Đã ngừng dùng</span>}
                    </td>
                    <td className="nowrap">
                      <button
                        type="button"
                        className={d.disabled ? "secondary" : "danger"}
                        onClick={() => void toggle(d)}
                      >
                        {d.disabled ? "Dùng lại" : "Ngừng dùng"}
                      </button>
                    </td>
                  </tr>
                ))}
                {page && page.items.length === 0 && (
                  <tr>
                    <td colSpan={5} className="muted">
                      Không có văn bản nào khớp.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          {page && (
            <Pager page={page} busy={busy} onPage={(n) => setFilters((f) => ({ ...f, page: n }))} />
          )}
        </div>

        {detail && (
          <DocumentPanel doc={detail} onClose={() => setDetail(null)} onToggle={toggle} />
        )}
      </div>
    </section>
  );
}

function DocumentPanel({
  doc,
  onClose,
  onToggle,
}: {
  doc: LegalDocumentDetail;
  onClose: () => void;
  onToggle: (doc: LegalDocument) => void;
}) {
  const period = [doc.eff_from && formatDate(doc.eff_from), doc.eff_to && formatDate(doc.eff_to)];
  return (
    <aside className="detail-panel" aria-label="Chi tiết văn bản">
      <div className="section-head">
        <h3>{doc.doc_num ?? doc.doc_id}</h3>
        <button type="button" className="secondary" onClick={onClose} aria-label="Đóng chi tiết">
          Đóng
        </button>
      </div>
      <p>{doc.title}</p>
      {doc.disabled && (
        <div className="warnings">
          <strong>Đang ngừng sử dụng</strong>
          {doc.disabled_at && ` từ ${formatDateTime(doc.disabled_at)}`}
          {doc.disabled_reason && <p>Lý do: {doc.disabled_reason}</p>}
        </div>
      )}
      <dl className="facts">
        <dt>Loại văn bản</dt>
        <dd>{doc.doc_type ?? "chưa rõ"}</dd>
        <dt>Cơ quan ban hành</dt>
        <dd>{doc.agency_name ?? "chưa rõ"}</dd>
        <dt>Ngày ban hành</dt>
        <dd>{doc.issue_date ? formatDate(doc.issue_date) : "chưa rõ"}</dd>
        <dt>Hiệu lực</dt>
        <dd>
          {effectLabel(doc.eff_effect)}
          {doc.eff_status_name && <span className="muted"> ({doc.eff_status_name})</span>}
        </dd>
        <dt>Thời gian hiệu lực</dt>
        <dd>
          {period[0] || period[1] ? `${period[0] || "?"} – ${period[1] || "nay"}` : "chưa rõ"}
          {doc.eff_to_inferred && (
            <span className="muted"> (suy ra hết hiệu lực {formatDate(doc.eff_to_inferred)})</span>
          )}
        </dd>
        <dt>Số Điều / Khoản</dt>
        <dd>
          {count(doc.articles)} / {count(doc.clauses)}
        </dd>
        {doc.is_consolidated && (
          <>
            <dt>Văn bản hợp nhất</dt>
            <dd>Có</dd>
          </>
        )}
        {doc.superseded_by_doc_id && (
          <>
            <dt>Bị thay thế bởi</dt>
            <dd className="mono">{doc.superseded_by_doc_id}</dd>
          </>
        )}
        {doc.validity_conflict_note && (
          <>
            <dt>Ghi chú mâu thuẫn</dt>
            <dd>{doc.validity_conflict_note}</dd>
          </>
        )}
        {doc.validity_hint && (
          <>
            <dt>Gợi ý hiệu lực</dt>
            <dd>{doc.validity_hint}</dd>
          </>
        )}
        <dt>Cập nhật dữ liệu</dt>
        <dd>{doc.updated_at ? formatDateTime(doc.updated_at) : "chưa rõ"}</dd>
      </dl>
      <div className="row-actions">
        {doc.source_url && (
          <a href={doc.source_url} target="_blank" rel="noopener noreferrer">
            Xem trên vbpl.vn ↗
          </a>
        )}
        <button
          type="button"
          className={doc.disabled ? "secondary" : "danger"}
          onClick={() => onToggle(doc)}
        >
          {doc.disabled ? "Dùng lại" : "Ngừng dùng"}
        </button>
      </div>

      <h4>
        Văn bản liên quan ({count(doc.relation_total)}
        {doc.relation_total > doc.relations.length && `, hiện ${doc.relations.length}`})
      </h4>
      {doc.relations.length === 0 ? (
        <p className="muted">Không có quan hệ nào.</p>
      ) : (
        <ul className="relations">
          {doc.relations.map((r, i) => (
            <li key={`${r.direction}-${r.other_doc_id}-${r.label}-${i}`}>
              <span className="muted small">
                {relationDirection(r.direction)} · {r.label}
              </span>
              <div>
                {r.other_doc_num ?? r.other_doc_id}
                {r.other_title && ` – ${r.other_title}`}
                {!r.in_corpus && <span className="badge tone-unknown">Ngoài kho</span>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}
