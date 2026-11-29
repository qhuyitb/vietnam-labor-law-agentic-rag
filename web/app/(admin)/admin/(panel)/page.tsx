import type { Metadata } from "next";
import { Suspense } from "react";

import { AdminOverview } from "@/app/components/admin/AdminOverview";

export const metadata: Metadata = { title: "Tổng quan" };

// Nội dung chỉ vẽ sau khi AdminShell biết người xem là quản trị viên (ở trình duyệt), nên lúc prerender
// trang này không được vẽ: tắt kiểm tra instant navigation, không thì dev báo "segment was dropped".
// Mọi trang con của /admin cần dòng này (instant không dùng được trong Client Component).
export const instant = false;

// Suspense bắt buộc vì AdminOverview đọc `?days=` (cacheComponents)
export default function OverviewPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Đang tải…</p>}>
      <AdminOverview />
    </Suspense>
  );
}
