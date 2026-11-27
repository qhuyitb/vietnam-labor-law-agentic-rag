import type { Metadata } from "next";
import { Suspense } from "react";

import { Feedback } from "@/app/components/admin/Feedback";

export const metadata: Metadata = { title: "Đánh giá & góp ý" };

// Nội dung chỉ vẽ sau khi AdminShell biết người xem là quản trị viên (xem (panel)/page.tsx)
export const instant = false;

// Suspense bắt buộc vì Feedback đọc bộ lọc từ URL (cacheComponents)
export default function FeedbackPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Đang tải…</p>}>
      <Feedback />
    </Suspense>
  );
}
