import type { Metadata } from "next";
import { Suspense } from "react";

import { Questions } from "@/app/components/admin/Questions";

export const metadata: Metadata = { title: "Câu hỏi" };

// Nội dung chỉ vẽ sau khi AdminShell biết người xem là quản trị viên (xem (panel)/page.tsx)
export const instant = false;

// Suspense bắt buộc vì Questions đọc bộ lọc từ URL (cacheComponents)
export default function QuestionsPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Đang tải…</p>}>
      <Questions />
    </Suspense>
  );
}
