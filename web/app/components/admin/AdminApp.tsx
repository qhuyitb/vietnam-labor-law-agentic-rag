"use client";

import Link from "next/link";
import { useState } from "react";

import { useAuth } from "../AuthProvider";
import { AdminLog } from "./AdminLog";
import { Documents } from "./Documents";
import { Escalations } from "./Escalations";
import { Feedback } from "./Feedback";
import { Overview } from "./Overview";
import { Users } from "./Users";

const TABS = [
  { id: "overview", label: "Tổng quan" },
  { id: "users", label: "Người dùng" },
  { id: "documents", label: "Văn bản" },
  { id: "escalations", label: "Hàng đợi leo thang" },
  { id: "feedback", label: "Góp ý & đánh giá" },
  { id: "log", label: "Nhật ký" },
] as const;

type TabId = (typeof TABS)[number]["id"];

// Trang quản trị. Chặn ở giao diện chỉ để khỏi hiện trang trống; quyền thật do backend kiểm
// (`require_admin` trả 401/403 cho mọi API /admin).
export function AdminApp() {
  const { user, loading } = useAuth();
  const [tab, setTab] = useState<TabId>("overview");

  if (loading) return <p className="muted">Đang tải…</p>;
  if (!user) {
    return (
      <p>
        Cần <Link href="/login">đăng nhập</Link> bằng tài khoản quản trị viên.
      </p>
    );
  }
  if (user.role !== "admin") {
    return (
      <p className="error">
        Tài khoản {user.email} không có quyền quản trị. Quản trị viên được cấp bằng lệnh{" "}
        <code>make create-admin</code> trên máy chủ.
      </p>
    );
  }

  return (
    <div className="admin">
      <div className="tabs" role="tablist" aria-label="Mục quản trị">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            className={tab === t.id ? "tab active" : "tab"}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === "overview" && <Overview />}
        {tab === "users" && <Users selfId={user.id} />}
        {tab === "documents" && <Documents />}
        {tab === "escalations" && <Escalations />}
        {tab === "feedback" && <Feedback />}
        {tab === "log" && <AdminLog />}
      </div>
    </div>
  );
}
