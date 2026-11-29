"use client";

import { useSearchParams } from "next/navigation";

import { useAuth } from "./AuthProvider";
import { ChatApp } from "./chat/ChatApp";

// Chờ biết ai đang đăng nhập rồi mới dựng Chat; `key` đổi theo người dùng nên đăng nhập hay
// đăng xuất là bỏ hết lượt hỏi đang hiện của người trước. `?q=` là câu hỏi gõ ở trang chủ.
export function Home() {
  const { user, loading } = useAuth();
  const params = useSearchParams();
  const question = params.get("q")?.trim().slice(0, 2000) || null;
  // `?c=<id>`: nút "Mở rộng" của cửa sổ chat nhỏ mở đúng hội thoại của tài khoản (#160)
  const conversation = params.get("c")?.trim().slice(0, 64) || null;
  if (loading) return <p className="muted app-loading">Đang tải…</p>;
  return (
    <ChatApp
      key={user?.id ?? "guest"}
      user={user}
      initialQuestion={question}
      initialConversation={conversation}
    />
  );
}
