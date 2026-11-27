import type { Metadata } from "next";
import { Suspense } from "react";

import { AdminLogin } from "@/app/components/admin/AdminLogin";

export const metadata: Metadata = { title: "Đăng nhập" };

// Trang đăng nhập riêng của khu quản trị (ngoài khung sidebar ở (panel)). Đọc `?next=` nên cần Suspense.
export default function AdminLoginPage() {
  return (
    <Suspense>
      <AdminLogin />
    </Suspense>
  );
}
