import type { Metadata } from "next";
import Link from "next/link";

import { AuthProvider } from "./components/AuthProvider";
import { DocumentHead } from "./components/DocumentHead";
import { SiteFooter } from "./components/SiteFooter";
import { SiteHeader } from "./components/SiteHeader";

import "./globals.css";

export const metadata: Metadata = {
  title: "Không tìm thấy trang · Hỏi đáp pháp luật lao động",
};

// Trang 404 cho mọi URL không khớp. App có hai root layout ((public) và (admin)) nên không có layout
// chung để ghép not-found.tsx; file này tự dựng cả tài liệu HTML với CSS và khung của trang công khai.
export default function GlobalNotFound() {
  return (
    <html lang="vi" suppressHydrationWarning>
      <DocumentHead />
      <body>
        <AuthProvider>
          <div className="site-shell">
            <SiteHeader />
            <main>
              <div className="page">
                <h1>Không tìm thấy trang</h1>
                <p>Đường dẫn này không có trên trang. Kiểm tra lại địa chỉ hoặc quay về trang chủ.</p>
                <p>
                  <Link href="/">Về trang chủ</Link>
                </p>
              </div>
            </main>
            <SiteFooter />
          </div>
        </AuthProvider>
      </body>
    </html>
  );
}
