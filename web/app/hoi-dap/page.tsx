import type { Metadata } from "next";
import { Suspense } from "react";

import { Home as ChatHome } from "@/app/components/Home";

export const metadata: Metadata = { title: "Hỏi đáp · Hỏi đáp pháp luật lao động" };

// Khung chat chiếm cả màn hình (không có header chung). Suspense bắt buộc vì đọc `?q=` từ trang chủ.
export default function ChatPage() {
  return (
    <Suspense fallback={<p className="muted app-loading">Đang tải…</p>}>
      <ChatHome />
    </Suspense>
  );
}
