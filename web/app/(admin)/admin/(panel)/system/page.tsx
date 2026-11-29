import type { Metadata } from "next";
import { Suspense } from "react";

import { System } from "@/app/components/admin/System";

export const metadata: Metadata = { title: "Hệ thống" };

// Nội dung chỉ vẽ sau khi AdminShell biết người xem là quản trị viên (xem (panel)/page.tsx)
export const instant = false;

// System không đọc URL nhưng giữ Suspense cho giống các mục khác
export default function SystemPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Đang tải…</p>}>
      <System />
    </Suspense>
  );
}
