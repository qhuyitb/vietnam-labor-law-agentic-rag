import type { Metadata } from "next";
import { Suspense } from "react";

import { LoginForm } from "@/app/components/AuthForms";

export const metadata: Metadata = { title: "Đăng nhập · Hỏi đáp pháp luật lao động" };

export default function LoginPage() {
  return (
    <div className="auth-form">
      {/* Suspense vì form đọc `?next=` (cacheComponents) */}
      <Suspense fallback={<p className="muted">Đang tải…</p>}>
        <LoginForm />
      </Suspense>
    </div>
  );
}
