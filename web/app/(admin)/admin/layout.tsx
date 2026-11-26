import type { Metadata } from "next";

import { AdminShell } from "@/app/components/admin/AdminShell";

import "./admin.css";

export const metadata: Metadata = {
  title: {
    default: "Quản trị · Hỏi đáp pháp luật lao động",
    template: "%s · Quản trị",
  },
};

// Trang quản trị có layout riêng (sidebar các mục) nên nằm ở route group (admin), không dùng header
// và footer công khai của nhóm (site). Cùng URL /admin như trước. AdminShell chỉ vẽ trang con khi người
// xem là quản trị viên nên mỗi page.tsx con phải đặt `export const instant = false` (xem page.tsx).
export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return <AdminShell>{children}</AdminShell>;
}
