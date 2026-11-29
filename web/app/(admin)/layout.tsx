import type { Metadata } from "next";

import { AuthProvider } from "@/app/components/AuthProvider";
import { DocumentHead } from "@/app/components/DocumentHead";

import "./admin.css";

export const metadata: Metadata = {
  title: {
    default: "Quản trị · Hỏi đáp pháp luật lao động",
    template: "%s · Quản trị",
  },
  description: "Trang quản trị hệ thống hỏi đáp pháp luật lao động",
};

// Root layout riêng của trang quản trị: chỉ nạp Tailwind + token shadcn/ui (admin.css), không nạp
// globals.css của trang công khai, nên preflight của Tailwind không chạm tới các trang công khai.
export default function AdminRootLayout({ children }: LayoutProps<"/admin">) {
  return (
    <html lang="vi" suppressHydrationWarning>
      <DocumentHead />
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
