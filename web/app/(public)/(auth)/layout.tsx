import { AuthSplit } from "@/app/components/AuthSplit";

// Đăng nhập, đăng ký, quên mật khẩu: bố cục chia đôi riêng, không có header và footer của site (form
// trái, panel giới thiệu phải). Trang đặt lại mật khẩu và xác minh email vẫn ở nhóm (site).
export default function AuthLayout({ children }: LayoutProps<"/">) {
  return <AuthSplit>{children}</AuthSplit>;
}
