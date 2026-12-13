import type { Metadata } from "next";
import { Suspense } from "react";

import { AccountPage } from "@/app/components/AccountPage";

export const metadata: Metadata = { title: "Thông tin cá nhân · Hỏi đáp pháp luật lao động" };

export default function ProfilePage() {
  return (
    <div className="page account-page">
      {/* Suspense vì trang đọc `?muc=` (cacheComponents) */}
      <Suspense fallback={<p className="muted">Đang tải…</p>}>
        <AccountPage />
      </Suspense>
    </div>
  );
}
