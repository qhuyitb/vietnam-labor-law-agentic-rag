import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthProvider } from "@/app/components/AuthProvider";
import { DocumentHead } from "@/app/components/DocumentHead";
import { RouteProgress } from "@/app/components/RouteProgress";

import "../globals.css";

export const metadata: Metadata = {
  title: "Hỏi đáp pháp luật lao động",
  description: "Tra cứu và hỏi đáp pháp luật lao động Việt Nam có trích dẫn văn bản",
};

// Root layout của các trang công khai (trang chủ, tra cứu, hỏi đáp...). Trang quản trị có root layout
// riêng ở (admin) với CSS Tailwind + shadcn/ui, nên hai khu không nạp CSS của nhau; chuyển qua lại
// giữa hai khu là tải lại cả trang (multiple root layouts của Next).
export default function PublicRootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="vi" suppressHydrationWarning>
      <DocumentHead />
      <body>
        {/* thanh tiến trình khi chuyển trang; đọc usePathname, useSearchParams nên cần Suspense */}
        <Suspense fallback={null}>
          <RouteProgress />
        </Suspense>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
