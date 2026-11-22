"use client";

import { useState, type FormEvent } from "react";

import { errorMessage, listUsers, lockUser, unlockUser, type UserFilters } from "@/lib/api.ts";
import { formatDateTime } from "@/lib/format.ts";
import { MAX_REASON_CHARS, roleLabel } from "@/lib/labels.ts";
import type { AdminUser } from "@/lib/types.ts";

import { Pager } from "./Pager";
import { useLoad } from "../useLoad";

// AD03: xem danh sách tài khoản, khóa và mở khóa. Không khóa được chính mình hay quản trị viên khác
// (backend trả 400); nút tương ứng bị tắt sẵn.
export function Users({ selfId }: { selfId: number }) {
  const [filters, setFilters] = useState<UserFilters>({ status: "all", page: 1 });
  const [draft, setDraft] = useState("");
  const { data: page, error: loadError, busy, patch } = useLoad(filters, listUsers);
  const [actionError, setError] = useState<string | null>(null);
  const error = actionError ?? loadError;

  function search(e: FormEvent) {
    e.preventDefault();
    setFilters((f) => ({ ...f, q: draft.trim(), page: 1 }));
  }

  function replace(updated: AdminUser) {
    setError(null);
    patch((p) => ({ ...p, items: p.items.map((u) => (u.id === updated.id ? updated : u)) }));
  }

  async function lock(u: AdminUser) {
    const reason = window.prompt(
      `Khóa tài khoản ${u.email}? Người này bị đăng xuất khỏi mọi thiết bị.\nLý do (không bắt buộc):`,
      "",
    );
    if (reason === null) return;
    if (reason.trim().length > MAX_REASON_CHARS) {
      return setError(`Lý do tối đa ${MAX_REASON_CHARS} ký tự (bạn nhập ${reason.trim().length}).`);
    }
    try {
      replace(await lockUser(u.id, reason.trim()));
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  async function unlock(u: AdminUser) {
    try {
      replace(await unlockUser(u.id));
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <section>
      <h2>Người dùng</h2>
      <form className="filters" onSubmit={search}>
        <input
          type="search"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Tìm theo email hoặc tên"
          aria-label="Tìm người dùng"
        />
        <select
          value={filters.status}
          onChange={(e) =>
            setFilters((f) => ({ ...f, status: e.target.value as UserFilters["status"], page: 1 }))
          }
          aria-label="Trạng thái"
        >
          <option value="all">Mọi trạng thái</option>
          <option value="active">Đang hoạt động</option>
          <option value="locked">Đang bị khóa</option>
        </select>
        <select
          value={filters.role ?? ""}
          onChange={(e) => setFilters((f) => ({ ...f, role: e.target.value || undefined, page: 1 }))}
          aria-label="Vai trò"
        >
          <option value="">Mọi vai trò</option>
          <option value="user">Người dùng</option>
          <option value="admin">Quản trị viên</option>
        </select>
        <button type="submit" className="secondary">
          Tìm
        </button>
        {page && <span className="muted">{page.total.toLocaleString("vi-VN")} tài khoản</span>}
      </form>

      {error && <p className="error">{error}</p>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Tài khoản</th>
              <th>Vai trò</th>
              <th>Trạng thái</th>
              <th title="Số hội thoại trong lịch sử của tài khoản, kể cả hội thoại có câu hỏi bị lỗi">
                Hội thoại
              </th>
              <th>Đăng nhập gần nhất</th>
              <th>Tạo lúc</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {page?.items.map((u) => {
              const protectedRow = u.id === selfId || u.role === "admin";
              return (
                <tr key={u.id}>
                  <td>
                    <div>{u.display_name}</div>
                    <div className="muted small">{u.email}</div>
                  </td>
                  <td className="nowrap">{roleLabel(u.role)}</td>
                  <td>
                    {u.is_active ? (
                      <span className="badge tone-ok">Hoạt động</span>
                    ) : (
                      <>
                        <span className="badge tone-bad">Đã khóa</span>
                        {u.locked_at && (
                          <div className="muted small">{formatDateTime(u.locked_at)}</div>
                        )}
                        {u.lock_reason && <div className="small">{u.lock_reason}</div>}
                      </>
                    )}
                  </td>
                  <td>{u.conversations.toLocaleString("vi-VN")}</td>
                  <td className="nowrap">
                    {u.last_login_at ? formatDateTime(u.last_login_at) : "chưa"}
                  </td>
                  <td className="nowrap">{formatDateTime(u.created_at)}</td>
                  <td className="nowrap">
                    {u.is_active ? (
                      <button
                        type="button"
                        className="danger"
                        onClick={() => void lock(u)}
                        disabled={protectedRow}
                        title={
                          protectedRow ? "Không khóa được chính mình hoặc quản trị viên" : undefined
                        }
                      >
                        Khóa
                      </button>
                    ) : (
                      <button type="button" className="secondary" onClick={() => void unlock(u)}>
                        Mở khóa
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
            {page && page.items.length === 0 && (
              <tr>
                <td colSpan={7} className="muted">
                  Không có tài khoản nào khớp.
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
