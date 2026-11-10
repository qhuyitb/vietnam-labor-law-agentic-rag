"use client";

import { useState } from "react";

import { getCorpusStatus } from "@/lib/api.ts";
import { formatDate, formatDateTime } from "@/lib/format.ts";

import { count } from "./Pager";
import { useLoad } from "../useLoad";

// AD06: trạng thái dữ liệu (kho văn bản trong PostgreSQL, chỉ mục Qdrant, hàng đợi leo thang)
export function Overview() {
  // Tăng số này là tải lại
  const [round, setRound] = useState(0);
  const { data: status, error, busy } = useLoad(round, getCorpusStatus);

  return (
    <section>
      <div className="section-head">
        <h2>Trạng thái dữ liệu</h2>
        <button
          type="button"
          className="secondary"
          onClick={() => setRound((n) => n + 1)}
          disabled={busy}
        >
          {busy ? "Đang tải…" : "Tải lại"}
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      {status && (
        <>
          {status.warnings.length > 0 && (
            <div className="warnings">
              <strong>Cần chú ý</strong>
              <ul>
                {status.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="stat-grid">
            <Stat label="Văn bản" value={count(status.documents)} />
            <Stat label="Điều" value={count(status.articles)} />
            <Stat label="Khoản" value={count(status.clauses)} />
            <Stat label="Chunk trong Qdrant" value={count(status.chunks)} />
            <Stat label="Văn bản mâu thuẫn hiệu lực" value={count(status.validity_conflicts)} />
            <Stat label="Văn bản đang ngừng dùng" value={count(status.disabled_documents)} />
            <Stat label="Câu hỏi leo thang chưa xử lý" value={count(status.open_escalations)} />
          </div>
          <dl className="facts">
            <dt>Ngày snapshot</dt>
            <dd>{status.snapshot_date ? formatDate(status.snapshot_date) : "chưa có"}</dd>
            <dt>Nạp dữ liệu lần cuối</dt>
            <dd>{status.last_loaded_at ? formatDateTime(status.last_loaded_at) : "chưa rõ"}</dd>
            <dt>Collection Qdrant</dt>
            <dd>{status.collection}</dd>
            <dt>Tình trạng chỉ mục</dt>
            <dd>
              <span className={`badge tone-${status.index_status === "green" ? "ok" : "warn"}`}>
                {status.index_status ?? "không kết nối được"}
              </span>
            </dd>
            <dt>Mã chỉ mục</dt>
            <dd className="mono">{status.index_id ?? "chưa có"}</dd>
          </dl>
        </>
      )}
    </section>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="stat">
      <div className="stat-value">{value}</div>
      <div className="muted small">{label}</div>
    </div>
  );
}
