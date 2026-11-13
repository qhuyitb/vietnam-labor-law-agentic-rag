"use client";

import { useState } from "react";

import { getCorpusStatus, getReady } from "@/lib/api.ts";
import { formatDate, formatDateTime } from "@/lib/format.ts";
import type { Ready } from "@/lib/types.ts";

import { count } from "./Pager";
import { useLoad } from "../useLoad";

// Tên dịch vụ của /ready cho người đọc
const SERVICES: Record<string, string> = {
  postgres: "PostgreSQL (tài khoản, hội thoại, kho văn bản)",
  qdrant: "Qdrant (chỉ mục tìm kiếm)",
  llm: "Mô hình ngôn ngữ (vLLM trên GPU)",
  reranker: "Reranker (sắp đoạn luật)",
  redis: "Redis (giới hạn số câu hỏi)",
};

const READY_LABELS: Record<Ready["status"], string> = {
  ok: "Trả lời được câu hỏi",
  degraded: "Trả lời được, một dịch vụ phụ đang lỗi",
  down: "Chưa trả lời được câu hỏi",
};

// AD06: trạng thái dữ liệu. Một khối thông tin chứ không phải dashboard (issue #119, review #133):
// việc cần chú ý lên đầu, rồi bảng hai cột cho kho dữ liệu và bảng dịch vụ đang sống hay không.
export function Overview() {
  // Tăng số này là tải lại
  const [round, setRound] = useState(0);
  const { data: status, error, busy } = useLoad(round, getCorpusStatus);
  const { data: ready, error: readyError } = useLoad(round, getReady);

  return (
    <section>
      <div className="section-head">
        <h2>Trạng thái hệ thống</h2>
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
      {status && status.warnings.length > 0 && (
        <div className="warnings">
          <strong>Cần chú ý</strong>
          <ul>
            {status.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="overview-tables">
        <div>
          <h3>Dịch vụ</h3>
          {readyError && <p className="error small">{readyError}</p>}
          {ready && (
            <table className="kv-table">
              <tbody>
                <tr>
                  <th scope="row">Tổng thể</th>
                  <td>
                    <span className={`badge tone-${ready.status === "ok" ? "ok" : ready.status === "degraded" ? "warn" : "bad"}`}>
                      {READY_LABELS[ready.status]}
                    </span>
                  </td>
                </tr>
                {Object.entries(ready.checks).map(([name, c]) => (
                  <tr key={name}>
                    <th scope="row">{SERVICES[name] ?? name}</th>
                    <td>
                      <span className={`badge tone-${c.ok ? "ok" : c.required ? "bad" : "warn"}`}>
                        {c.ok ? "Đang chạy" : "Không trả lời"}
                      </span>
                      {c.detail && <span className="muted small kv-detail">{c.detail}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {status && (
          <div>
            <h3>Kho dữ liệu</h3>
            <table className="kv-table">
              <tbody>
                <Row label="Văn bản" value={count(status.documents)} />
                <Row label="Điều" value={count(status.articles)} />
                <Row label="Khoản" value={count(status.clauses)} />
                <Row
                  label="Đoạn trong chỉ mục Qdrant"
                  value={status.chunks === null ? "không đếm được" : count(status.chunks)}
                />
                <Row label="Văn bản mâu thuẫn hiệu lực" value={count(status.validity_conflicts)} />
                <Row label="Văn bản đang ngừng dùng" value={count(status.disabled_documents)} />
                <Row label="Câu hỏi leo thang chưa xử lý" value={count(status.open_escalations)} />
                <Row
                  label="Ngày snapshot"
                  value={status.snapshot_date ? formatDate(status.snapshot_date) : "chưa có"}
                />
                <Row
                  label="Nạp dữ liệu lần cuối"
                  value={status.last_loaded_at ? formatDateTime(status.last_loaded_at) : "chưa rõ"}
                />
                <Row label="Collection Qdrant" value={status.collection} />
                <tr>
                  <th scope="row">Tình trạng chỉ mục</th>
                  <td>
                    <span className={`badge tone-${status.index_status === "green" ? "ok" : "warn"}`}>
                      {status.index_status ?? "không kết nối được"}
                    </span>
                  </td>
                </tr>
                <Row label="Mã chỉ mục" value={status.index_id ?? "chưa có"} mono />
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}

function Row({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <tr>
      <th scope="row">{label}</th>
      <td className={mono ? "mono" : undefined}>{value}</td>
    </tr>
  );
}
