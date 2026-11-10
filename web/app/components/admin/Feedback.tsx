"use client";

import { useState } from "react";

import {
  errorMessage,
  getFeedbackStats,
  listAnswerFeedback,
  listSiteFeedback,
  setFeedbackStatus,
  type AnswerFeedbackFilters,
  type SiteFeedbackFilters,
} from "@/lib/api.ts";
import { formatDateTime } from "@/lib/format.ts";
import {
  FEEDBACK_REASON_LABELS,
  OUTCOME_LABELS,
  SITE_FEEDBACK_KIND_LABELS,
  labelOf,
} from "@/lib/labels.ts";
import { citationLabel } from "@/lib/markdown.ts";
import type { AnswerFeedbackItem, FeedbackStatus, Outcome } from "@/lib/types.ts";

import { useLoad } from "../useLoad";
import { Pager, count } from "./Pager";

const pct = (part: number, total: number) =>
  total ? `${Math.round((part / total) * 100)}%` : "–";

// Đánh giá câu trả lời và góp ý chung của người dùng
export function Feedback() {
  const [round, setRound] = useState(0);
  const { data: stats, error } = useLoad(round, getFeedbackStats);
  const [view, setView] = useState<"answers" | "site">("answers");
  const refresh = () => setRound((n) => n + 1);

  return (
    <section>
      <h2>Góp ý & đánh giá</h2>
      {error && <p className="error">{error}</p>}
      {stats && (
        <div className="stat-grid">
          <div className="stat">
            <div className="stat-value">{count(stats.answers_total)}</div>
            <div className="muted small">Lượt đánh giá câu trả lời</div>
          </div>
          <div className="stat">
            <div className="stat-value ok-text">{pct(stats.answers_up, stats.answers_total)}</div>
            <div className="muted small">Hữu ích ({count(stats.answers_up)} 👍)</div>
          </div>
          <div className="stat">
            <div className="stat-value error-text">{pct(stats.answers_down, stats.answers_total)}</div>
            <div className="muted small">Chưa tốt ({count(stats.answers_down)} 👎)</div>
          </div>
          <div className="stat">
            <div className="stat-value">{count(stats.answers_new + stats.site_new)}</div>
            <div className="muted small">Chưa xử lý (đánh giá + góp ý)</div>
          </div>
        </div>
      )}
      {stats && stats.answers_down > 0 && (
        <div className="table-wrap reasons-table">
          <table>
            <thead>
              <tr>
                <th>Lý do câu trả lời chưa tốt</th>
                <th>Số lượt</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(stats.down_reasons)
                .sort((a, b) => b[1] - a[1])
                .map(([code, n]) => (
                  <tr key={code}>
                    <td>{labelOf(FEEDBACK_REASON_LABELS, code)}</td>
                    <td>{count(n)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="tabs sub-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={view === "answers"}
          className={view === "answers" ? "tab active" : "tab"}
          onClick={() => setView("answers")}
        >
          Đánh giá câu trả lời{stats ? ` (${count(stats.answers_total)})` : ""}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={view === "site"}
          className={view === "site" ? "tab active" : "tab"}
          onClick={() => setView("site")}
        >
          Góp ý chung{stats ? ` (${count(stats.site_total)})` : ""}
        </button>
      </div>
      {view === "answers" ? <AnswerList onChange={refresh} /> : <SiteList onChange={refresh} />}
    </section>
  );
}

function StatusSelect({
  value,
  onChange,
}: {
  value: FeedbackStatus | "all";
  onChange: (v: FeedbackStatus | "all") => void;
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value as FeedbackStatus | "all")}
      aria-label="Trạng thái xử lý"
    >
      <option value="all">Mọi trạng thái</option>
      <option value="new">Chưa xử lý</option>
      <option value="resolved">Đã xử lý</option>
    </select>
  );
}

function AnswerList({ onChange }: { onChange: () => void }) {
  const [filters, setFilters] = useState<AnswerFeedbackFilters>({ status: "all", page: 1 });
  const { data: page, error: loadError, busy, patch } = useLoad(filters, listAnswerFeedback);
  const [error, setError] = useState<string | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);

  async function toggleStatus(item: AnswerFeedbackItem) {
    const next = item.status === "new" ? "resolved" : "new";
    try {
      const r = await setFeedbackStatus("answers", item.id, next);
      patch((p) => ({
        ...p,
        items: p.items.map((i) => (i.id === item.id ? { ...i, ...r } : i)),
      }));
      setError(null);
      onChange();
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <>
      <div className="filters">
        <select
          value={filters.rating ?? ""}
          onChange={(e) =>
            setFilters((f) => ({ ...f, rating: e.target.value as AnswerFeedbackFilters["rating"], page: 1 }))
          }
          aria-label="Đánh giá"
        >
          <option value="">Hữu ích và chưa tốt</option>
          <option value="up">👍 Hữu ích</option>
          <option value="down">👎 Chưa tốt</option>
        </select>
        <select
          value={filters.reason ?? ""}
          onChange={(e) =>
            setFilters((f) => ({ ...f, reason: e.target.value as AnswerFeedbackFilters["reason"], page: 1 }))
          }
          aria-label="Lý do"
        >
          <option value="">Mọi lý do</option>
          {Object.entries(FEEDBACK_REASON_LABELS).map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        <StatusSelect
          value={filters.status ?? "all"}
          onChange={(status) => setFilters((f) => ({ ...f, status, page: 1 }))}
        />
        {page && <span className="muted">{count(page.total)} đánh giá</span>}
      </div>
      {(error ?? loadError) && <p className="error">{error ?? loadError}</p>}

      <ul className="feedback-list">
        {page?.items.map((item) => (
          <li key={item.id} className={item.status === "resolved" ? "fb-item resolved" : "fb-item"}>
            <div className="fb-head">
              <span className={item.rating === "up" ? "badge tone-ok" : "badge tone-bad"}>
                {item.rating === "up" ? "👍 Hữu ích" : "👎 Chưa tốt"}
              </span>
              {item.reasons.map((r) => (
                <span key={r} className="badge tone-warn">
                  {labelOf(FEEDBACK_REASON_LABELS, r)}
                </span>
              ))}
              <span className="muted small">
                {formatDateTime(item.updated_at)} · {item.user_email ?? "khách"}
              </span>
              <span className="spacer" />
              <button
                type="button"
                className={item.status === "new" ? "secondary" : "link-button"}
                onClick={() => void toggleStatus(item)}
              >
                {item.status === "new" ? "Đánh dấu đã xử lý" : "Mở lại"}
              </button>
            </div>
            <p className="fb-question">
              <strong>Câu hỏi:</strong> {item.question}
            </p>
            {item.comment && <blockquote className="fb-comment">{item.comment}</blockquote>}
            <button
              type="button"
              className="link-button small"
              onClick={() => setOpenId(openId === item.id ? null : item.id)}
              aria-expanded={openId === item.id}
            >
              {openId === item.id ? "Ẩn câu trả lời" : "Xem câu trả lời người dùng đã thấy"}
            </button>
            {openId === item.id && <AnswerSnapshot item={item} />}
          </li>
        ))}
        {page && page.items.length === 0 && <li className="muted">Chưa có đánh giá nào.</li>}
      </ul>
      {page && <Pager page={page} busy={busy} onPage={(n) => setFilters((f) => ({ ...f, page: n }))} />}
    </>
  );
}

function AnswerSnapshot({ item }: { item: AnswerFeedbackItem }) {
  const a = item.answer;
  if (!a) {
    return <p className="muted small">Nhật ký này ghi trước khi hệ thống lưu câu trả lời.</p>;
  }
  return (
    <div className="fb-answer">
      <div className="small muted">
        Kết quả: {labelOf(OUTCOME_LABELS as Record<Outcome, string>, item.outcome)}
      </div>
      <p className="answer-text">{a.final_answer ?? a.clarify_question ?? "(không có nội dung)"}</p>
      {a.citations.length > 0 && (
        <ul className="small">
          {a.citations.map((c, i) => (
            <li key={`${c.passage_id}-${i}`}>
              <strong>{citationLabel(c)}</strong>
              {c.quote && <span className="muted"> — “{c.quote}”</span>}
            </li>
          ))}
        </ul>
      )}
      {a.warnings.length > 0 && <p className="small muted">Cảnh báo: {a.warnings.join("; ")}</p>}
    </div>
  );
}

function SiteList({ onChange }: { onChange: () => void }) {
  const [filters, setFilters] = useState<SiteFeedbackFilters>({ status: "all", page: 1 });
  const { data: page, error: loadError, busy, patch } = useLoad(filters, listSiteFeedback);
  const [error, setError] = useState<string | null>(null);

  async function toggleStatus(id: number, status: FeedbackStatus) {
    try {
      const r = await setFeedbackStatus("site", id, status === "new" ? "resolved" : "new");
      patch((p) => ({ ...p, items: p.items.map((i) => (i.id === id ? { ...i, ...r } : i)) }));
      setError(null);
      onChange();
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <>
      <div className="filters">
        <select
          value={filters.kind ?? ""}
          onChange={(e) =>
            setFilters((f) => ({ ...f, kind: e.target.value as SiteFeedbackFilters["kind"], page: 1 }))
          }
          aria-label="Loại góp ý"
        >
          <option value="">Mọi loại</option>
          {Object.entries(SITE_FEEDBACK_KIND_LABELS).map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        <StatusSelect
          value={filters.status ?? "all"}
          onChange={(status) => setFilters((f) => ({ ...f, status, page: 1 }))}
        />
        {page && <span className="muted">{count(page.total)} góp ý</span>}
      </div>
      {(error ?? loadError) && <p className="error">{error ?? loadError}</p>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Thời gian</th>
              <th>Loại</th>
              <th>Nội dung</th>
              <th>Người gửi</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {page?.items.map((f) => (
              <tr key={f.id} className={f.status === "resolved" ? "resolved" : undefined}>
                <td className="nowrap">{formatDateTime(f.created_at)}</td>
                <td className="nowrap">{labelOf(SITE_FEEDBACK_KIND_LABELS, f.kind)}</td>
                <td className="pre-wrap">{f.content}</td>
                <td>
                  {f.email ?? <span className="muted">khách, không để email</span>}
                  {f.from_account && <div className="muted small">tài khoản</div>}
                </td>
                <td className="nowrap">
                  <button
                    type="button"
                    className={f.status === "new" ? "secondary" : "link-button"}
                    onClick={() => void toggleStatus(f.id, f.status)}
                  >
                    {f.status === "new" ? "Đã xử lý" : "Mở lại"}
                  </button>
                </td>
              </tr>
            ))}
            {page && page.items.length === 0 && (
              <tr>
                <td colSpan={5} className="muted">
                  Chưa có góp ý nào.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {page && <Pager page={page} busy={busy} onPage={(n) => setFilters((f) => ({ ...f, page: n }))} />}
    </>
  );
}
