import type { Metadata } from "next";
import { Suspense } from "react";

import { VerifyEmail } from "@/app/components/AuthEmailForms";

export const metadata: Metadata = { title: "Xác minh email · Hỏi đáp pháp luật lao động" };

export default function VerifyEmailPage() {
  return (
    <div className="page narrow">
      {/* Suspense vì trang đọc `?token=` (cacheComponents) */}
      <Suspense fallback={<p className="muted">Đang tải…</p>}>
        <VerifyEmail />
      </Suspense>
    </div>
  );
}
