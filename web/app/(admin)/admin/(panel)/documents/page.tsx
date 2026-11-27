import type { Metadata } from "next";
import { Suspense } from "react";

import { Documents } from "@/app/components/admin/Documents";

export const metadata: Metadata = { title: "Văn bản" };

// Nội dung chỉ vẽ sau khi AdminShell biết người xem là quản trị viên (xem (panel)/page.tsx)
export const instant = false;

// Suspense bắt buộc vì Documents đọc bộ lọc từ URL (cacheComponents)
export default function DocumentsPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Đang tải…</p>}>
      <Documents />
    </Suspense>
  );
}
