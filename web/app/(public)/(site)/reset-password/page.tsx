import type { Metadata } from "next";
import { Suspense } from "react";

import { ResetPasswordForm } from "@/app/components/AuthEmailForms";

export const metadata: Metadata = { title: "Đặt lại mật khẩu · Hỏi đáp pháp luật lao động" };

export default function ResetPasswordPage() {
  return (
    <div className="page narrow">
      {/* Suspense vì form đọc `?token=` (cacheComponents) */}
      <Suspense fallback={<p className="muted">Đang tải…</p>}>
        <ResetPasswordForm />
      </Suspense>
    </div>
  );
}
