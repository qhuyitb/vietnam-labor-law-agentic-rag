import type { Metadata } from "next";
import { Suspense } from "react";

import { Home as ChatHome } from "@/app/components/Home";
import { SiteHeader } from "@/app/components/SiteHeader";

export const metadata: Metadata = { title: "Hỏi đáp · Hỏi đáp pháp luật lao động" };

// Header chung ở trên như mọi trang (điều hướng chính cùng một chỗ, review #133), khung chat chiếm
// phần còn lại của màn hình, không có footer. Suspense bắt buộc vì đọc `?q=` từ trang chủ.
export default function ChatPage() {
  return (
    <div className="chat-page">
      <SiteHeader />
      <Suspense fallback={<p className="muted app-loading">Đang tải…</p>}>
        <ChatHome />
      </Suspense>
    </div>
  );
}
