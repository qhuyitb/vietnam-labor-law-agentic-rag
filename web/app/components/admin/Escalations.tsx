"use client";

import { Fragment, useState } from "react";

import { errorMessage, escalationsCsvUrl, listEscalations, resolveEscalation } from "@/lib/api.ts";
import { formatDateTime } from "@/lib/format.ts";
import { REASON_LABELS, TOOL_LABELS, reasonLabel } from "@/lib/labels.ts";
import type { Escalation, EscalationSort } from "@/lib/types.ts";

import { useLoad } from "../useLoad";
import { Pager } from "./Pager";

type Resolved = "" | "true" | "false";

interface Filters {
  reason: string;
  resolved: Resolved;
  sort: EscalationSort;
  page: number;
}

const fetchPage = (f: Filters) => listEscalations({
    reason: f.reason,
    resolved: f.resolved === "" ? undefined : f.resolved === "true",
    page: f.page,
    sort: f.sort,
  });

const MAX_NOTE_CHARS = 1000;

// Câu hỏi hệ thống không trả lời được (thiếu văn bản, truy xuất trượt, ngoài phạm vi). Quản trị viên
// xem chi tiết (các đoạn Agent đã tìm, công cụ đã gọi) để biết thiếu gì, xử lý xong thì đánh dấu.
export function Escalations() {
  // Mặc định chỉ hiện câu chưa xử lý: hàng đợi là việc cần làm
  const [filters, setFilters] = useState<Filters>({
    reason: "",
    resolved: "false",
    sort: "last_seen",
    page: 1,
  });
  const { data: page, error: loadError, busy, patch } = useLoad(filters, fetchPage);
  const [error, setError] = useState<string | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);

  async function toggle(row: Escalation) {
    let note = "";
    if (!row.resolved) {
      const answer = window.prompt(
        "Đánh dấu đã xử lý. Ghi chú đã làm gì (không bắt buộc), ví dụ đã nạp văn bản nào:",
        "",
      );
      if (answer === null) return;
      if (answer.length > MAX_NOTE_CHARS) {
        return setError(`Ghi chú tối đa ${MAX_NOTE_CHARS} ký tự.`);
      }
      note = answer;
    }
    try {
      const updated = await resolveEscalation(row.id, !row.resolved, note);
      setError(null);
      patch((p) => ({ ...p, items: p.items.map((r) => (r.id === row.id ? updated : r)) }));
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  const set = (patchFilters: Partial<Filters>) =>
    setFilters((f) => ({ ...f, ...patchFilters, page: patchFilters.page ?? 1 }));

  return (
    <section>
      <h2>Hàng đợi leo thang</h2>
      <div className="filters">
        <select
          value={filters.resolved}
          onChange={(e) => set({ resolved: e.target.value as Resolved })}
          aria-label="Trạng thái xử lý"
        >
          <option value="false">Chưa xử lý</option>
          <option value="true">Đã xử lý</option>
          <option value="">Mọi trạng thái</option>
        </select>
        <select value={filters.reason} onChange={(e) => set({ reason: e.target.value })} aria-label="Lý do">
          <option value="">Mọi lý do</option>
          {Object.entries(REASON_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        {/* Cookie phiên đi kèm vì cùng origin nên tải thẳng bằng link */}
        <a
          className="button secondary"
          href={escalationsCsvUrl({
            reason: filters.reason,
            resolved: filters.resolved === "" ? undefined : filters.resolved === "true",
            sort: filters.sort,
          })}
          download
        >
          Xuất CSV
        </a>
        {page && <span className="muted">{page.total.toLocaleString("vi-VN")} câu hỏi</span>}
      </div>

      {(error ?? loadError) && <p className="error">{error ?? loadError}</p>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <SortHeader
                label="Gặp gần nhất"
                sort="last_seen"
                current={filters.sort}
                onSort={(sort) => set({ sort })}
              />
              <th>Lý do</th>
              <th>Câu hỏi</th>
              <SortHeader
                label="Số lần"
                title="Số lần câu hỏi này thất bại (gộp câu trùng)"
                sort="occurrences"
                current={filters.sort}
                onSort={(sort) => set({ sort })}
              />
              <th>Văn bản còn thiếu</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {page?.items.map((row) => (
              <Fragment key={row.id}>
                <tr className={row.resolved ? "resolved" : undefined}>
                  <td className="nowrap">{formatDateTime(row.last_seen_at ?? row.created_at)}</td>
                  <td className="nowrap">{reasonLabel(row.reason)}</td>
                  <td>
                    <button
                      type="button"
                      className="link-button"
                      onClick={() => setOpenId(openId === row.id ? null : row.id)}
                      aria-expanded={openId === row.id}
                      title="Xem chi tiết"
                    >
                      {row.question}
                    </button>
                  </td>
                  <td>{row.occurrences}</td>
                  <td>{row.missing_doc_ref ?? ""}</td>
                  <td className="nowrap">
                    <button
                      type="button"
                      className={row.resolved ? "link-button" : "secondary"}
                      onClick={() => void toggle(row)}
                    >
                      {row.resolved ? "Mở lại" : "Đánh dấu đã xử lý"}
                    </button>
                  </td>
                </tr>
                {openId === row.id && (
                  <tr className="detail-row">
                    <td colSpan={6}>
                      <EscalationDetail row={row} />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
            {page && page.items.length === 0 && (
              <tr>
                <td colSpan={6} className="muted">
                  {filters.resolved === "false"
                    ? "Không còn câu hỏi nào chờ xử lý."
                    : "Không có câu hỏi nào."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {page && <Pager page={page} busy={busy} onPage={(n) => set({ page: n })} />}
    </section>
  );
}

const str = (v: unknown) => (typeof v === "string" ? v : v == null ? "" : JSON.stringify(v));

// Chi tiết một câu leo thang: ghi nhận đầu tiên, xử lý, các đoạn đã tìm và công cụ đã gọi ở lần gần nhất
function EscalationDetail({ row }: { row: Escalation }) {
  return (
    <div className="escalation-detail">
      <dl className="facts">
        <dt>Ghi nhận đầu tiên</dt>
        <dd>{formatDateTime(row.created_at)}</dd>
        {row.resolved && (
          <>
            <dt>Đã xử lý lúc</dt>
            <dd>{row.resolved_at ? formatDateTime(row.resolved_at) : "chưa rõ"}</dd>
            <dt>Ghi chú xử lý</dt>
            <dd>{row.resolution_note ?? "không có"}</dd>
          </>
        )}
      </dl>

      <h4>Các đoạn Agent đã tìm được (lần gần nhất)</h4>
      {row.retrieved_context.length === 0 ? (
        <p className="muted small">Không tìm được đoạn nào.</p>
      ) : (
        <ol className="context-list">
          {row.retrieved_context.map((c, i) => (
            <li key={i}>
              <strong>{str(c.citation) || str(c.passage_id)}</strong>
              {typeof c.score === "number" && (
                <span className="muted small"> · điểm {c.score.toFixed(3)}</span>
              )}
              {str(c.text) && <p className="small pre-wrap">{str(c.text)}</p>}
            </li>
          ))}
        </ol>
      )}

      <h4>Công cụ Agent đã gọi</h4>
      {row.tool_trace.length === 0 ? (
        <p className="muted small">Không gọi công cụ nào.</p>
      ) : (
        <ol className="context-list">
          {row.tool_trace.map((t, i) => (
            <li key={i}>
              <strong>{TOOL_LABELS[str(t.name)] ?? (str(t.name) || "công cụ")}</strong>
              <code className="small"> {str(t.args ?? t.arguments)}</code>
              {typeof t.passages === "number" && (
                <span className="muted small"> · {t.passages} đoạn</span>
              )}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

// Tiêu đề cột bấm được để sắp hàng đợi theo cột đó (giảm dần); cột đang sắp có mũi tên
function SortHeader({
  label,
  title,
  sort,
  current,
  onSort,
}: {
  label: string;
  title?: string;
  sort: EscalationSort;
  current: EscalationSort;
  onSort: (sort: EscalationSort) => void;
}) {
  const active = sort === current;
  return (
    <th aria-sort={active ? "descending" : "none"} title={title}>
      <button
        type="button"
        className={active ? "sort-header active" : "sort-header"}
        onClick={() => onSort(sort)}
      >
        {label}
        <span aria-hidden="true">{active ? " ▾" : ""}</span>
      </button>
    </th>
  );
}
