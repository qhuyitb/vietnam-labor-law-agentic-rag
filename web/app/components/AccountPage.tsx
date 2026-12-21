"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { roleLabel } from "@/lib/labels.ts";

import { useAuth } from "./AuthProvider";
import { BackToChat, DeleteAccountForm, PasswordForm, ProfileInfoForm, userKey } from "./AuthForms";
import { Avatar } from "./chat/icons";

// Trang tài khoản (US04) thay cho cửa sổ nổi cũ: cột trái là thẻ tóm tắt và menu dọc, cột phải hiện
// một mục. Mục đang mở nằm trên địa chỉ (`?muc=`) để tải lại trang hay gửi link vẫn đúng mục.
const SECTIONS = [
  { key: "thong-tin", label: "Thông tin cơ bản" },
  { key: "mat-khau", label: "Đổi mật khẩu" },
  { key: "xoa-tai-khoan", label: "Xóa tài khoản" },
] as const;

type SectionKey = (typeof SECTIONS)[number]["key"];

const sectionHref = (key: SectionKey) => (key === "thong-tin" ? "/profile" : `/profile?muc=${key}`);

export function AccountPage() {
  const { user, loading } = useAuth();
  const muc = useSearchParams().get("muc");
  const section: SectionKey = SECTIONS.find((s) => s.key === muc)?.key ?? "thong-tin";
  // Banner thành công gắn với mục vừa lưu; sang mục khác thì không hiện nữa
  const [notice, setNotice] = useState<{ section: SectionKey; text: string } | null>(null);

  if (loading) return <p className="muted">Đang tải…</p>;
  if (!user) {
    return (
      <div className="form-card account-guest">
        <h1>Thông tin cá nhân</h1>
        <p>
          Bạn chưa đăng nhập. <Link href="/login?next=/profile">Đăng nhập</Link> để xem và sửa thông tin tài
          khoản.
        </p>
        <BackToChat />
      </div>
    );
  }

  const name = user.display_name || user.email;
  const saved = (text: string) => setNotice({ section, text });

  // Link quay lại nằm trên cả hai cột để thẻ tóm tắt và khung nội dung bắt đầu cùng một hàng
  return (
    <>
      <BackToChat />
      <div className="account-layout">
        <aside className="account-side" aria-label="Tài khoản">
          <div className="account-summary">
            <Avatar name={name} size={48} />
            <strong>{name}</strong>
            <span className="email">{user.email}</span>
            {user.email_verified ? (
              <span className="badge-verified">Đã xác minh</span>
            ) : (
              <span className="badge-unverified">Chưa xác minh</span>
            )}
            <span className="muted small">Vai trò: {roleLabel(user.role)}</span>
          </div>
          <nav className="account-menu" aria-label="Mục tài khoản">
            {SECTIONS.map((s) => (
              <Link
                key={s.key}
                href={sectionHref(s.key)}
                scroll={false}
                className={s.key === "xoa-tai-khoan" ? "danger-item" : undefined}
                aria-current={s.key === section ? "page" : undefined}
              >
                {s.label}
              </Link>
            ))}
          </nav>
        </aside>
        <div className="account-main">
          {notice?.section === section && (
            <p className="success account-banner" role="status">
              {notice.text}
            </p>
          )}
          {section === "thong-tin" && (
            <section className="form-card">
              <h1>Thông tin cơ bản</h1>
              <ProfileInfoForm key={userKey(user)} user={user} onSaved={saved} />
            </section>
          )}
          {section === "mat-khau" && (
            <section className="form-card">
              <h1>Đổi mật khẩu</h1>
              <PasswordForm key={userKey(user)} onSaved={saved} />
            </section>
          )}
          {section === "xoa-tai-khoan" && (
            <section className="form-card danger-zone">
              <h1>Xóa tài khoản</h1>
              <DeleteAccountForm key={userKey(user)} user={user} />
            </section>
          )}
        </div>
      </div>
    </>
  );
}
