import { AdminShell } from "@/app/components/admin/AdminShell";

// Khung trang quản trị (sidebar các mục). Root layout và CSS của khu quản trị ở app/(admin)/layout.tsx.
// AdminShell chỉ vẽ trang con khi người xem là quản trị viên nên mỗi page.tsx con phải đặt
// `export const instant = false` (xem page.tsx).
export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return <AdminShell>{children}</AdminShell>;
}
