"use client";

import { useState } from "react";

import { listAdminActions, type AdminActionFilters } from "@/lib/api.ts";
import { formatDateTime } from "@/lib/format.ts";
import { ADMIN_ACTION_LABELS, TARGET_TYPE_LABELS, labelOf } from "@/lib/labels.ts";

import { useLoad } from "../useLoad";
import { Pager, count } from "./Pager";

// Nhật ký thao tác quản trị: ai khóa, mở khóa tài khoản nào, ngừng văn bản nào, xử lý câu leo thang
// nào, kể cả lệnh chạy trên máy. Giữ được lịch sử mà trạng thái hiện tại đã xóa (mở khóa xóa lý do khóa).
export function AdminLog() {
  const [filters, setFilters] = useState<AdminActionFilters>({ target_type: "", page: 1 });
  const { data: page, error, busy } = useLoad(filters, listAdminActions);

  return (
    <section>
      <h2>Nhật ký quản trị</h2>
      <div className="filters">
        <select
          value={filters.target_type ?? ""}
          onChange={(e) =>
            setFilters({
              target_type: e.target.value as AdminActionFilters["target_type"],
              page: 1,
            })
          }
          aria-label="Loại đối tượng"
        >
          <option value="">Mọi đối tượng</option>
          {Object.entries(TARGET_TYPE_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        {page && <span className="muted">{count(page.total)} thao tác</span>}
      </div>

      {error && <p className="error">{error}</p>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Thời gian</th>
              <th>Người làm</th>
              <th>Thao tác</th>
              <th>Đối tượng</th>
              <th>Chi tiết</th>
            </tr>
          </thead>
          <tbody>
            {page?.items.map((a) => (
              <tr key={a.id}>
                <td className="nowrap">{formatDateTime(a.created_at)}</td>
                <td>{a.admin_email ?? <span className="muted">lệnh trên máy</span>}</td>
                <td className="nowrap">{labelOf(ADMIN_ACTION_LABELS, a.action)}</td>
                <td>
                  <div>{a.target_label ?? a.target_id}</div>
                  <div className="muted small">{labelOf(TARGET_TYPE_LABELS, a.target_type)}</div>
                </td>
                <td className="pre-wrap">{a.detail ?? ""}</td>
              </tr>
            ))}
            {page && page.items.length === 0 && (
              <tr>
                <td colSpan={5} className="muted">
                  Chưa có thao tác nào.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {page && (
        <Pager page={page} busy={busy} onPage={(n) => setFilters((f) => ({ ...f, page: n }))} />
      )}
    </section>
  );
}
