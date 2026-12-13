import { AuthSplit } from "@/app/components/AuthSplit";

// Đăng nhập, đăng ký, quên và đặt lại mật khẩu, xác minh email: bố cục chia đôi riêng, không có
// header và footer của site (form trái, panel giới thiệu phải).
export default function AuthLayout({ children }: LayoutProps<"/">) {
  return <AuthSplit>{children}</AuthSplit>;
}
