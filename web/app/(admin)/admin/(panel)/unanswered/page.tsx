import type { Metadata } from "next";
import { Suspense } from "react";

import { Unanswered } from "@/app/components/admin/Unanswered";

export const metadata: Metadata = { title: "Câu chưa trả lời được" };

// Nội dung chỉ vẽ sau khi AdminShell biết người xem là quản trị viên (xem (panel)/page.tsx)
export const instant = false;

// Suspense bắt buộc vì Unanswered đọc bộ lọc từ URL (cacheComponents)
export default function UnansweredPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Đang tải…</p>}>
      <Unanswered />
    </Suspense>
  );
}
