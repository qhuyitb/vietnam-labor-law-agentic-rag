import type { Metadata } from "next";

import { ForgotPasswordForm } from "@/app/components/AuthEmailForms";

export const metadata: Metadata = { title: "Quên mật khẩu · Hỏi đáp pháp luật lao động" };

export default function ForgotPasswordPage() {
  return (
    <div className="page narrow">
      <ForgotPasswordForm />
    </div>
  );
}
