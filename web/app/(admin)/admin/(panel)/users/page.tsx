import type { Metadata } from "next";
import { Suspense } from "react";

import { Users } from "@/app/components/admin/Users";

export const metadata: Metadata = { title: "Người dùng" };

// Nội dung chỉ vẽ sau khi AdminShell biết người xem là quản trị viên (xem (panel)/page.tsx)
export const instant = false;

// Suspense bắt buộc vì Users đọc bộ lọc từ URL (cacheComponents)
export default function UsersPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Đang tải…</p>}>
      <Users />
    </Suspense>
  );
}
