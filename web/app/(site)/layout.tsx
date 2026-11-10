import { SiteFooter } from "@/app/components/SiteFooter";
import { SiteHeader } from "@/app/components/SiteHeader";

// Các trang có header và footer chung (trang chủ, giới thiệu, tra cứu, góp ý, tài khoản, quản trị).
// Khung chat /hoi-dap nằm ngoài nhóm này vì có thanh bên riêng chứa tài khoản; tách bằng route group
// thay vì để header tự ẩn theo đường dẫn, vì rẽ nhánh theo đường dẫn làm HTML render sẵn lệch với
// trình duyệt (hydration).
export default function SiteLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="site-shell">
      <SiteHeader />
      <main>{children}</main>
      <SiteFooter />
    </div>
  );
}
