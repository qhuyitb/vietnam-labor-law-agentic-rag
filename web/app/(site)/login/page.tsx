import type { Metadata } from "next";

import { LoginForm } from "@/app/components/AuthForms";

export const metadata: Metadata = { title: "Đăng nhập · Hỏi đáp pháp luật lao động" };

export default function LoginPage() {
  return (
    <div className="page narrow">
      <LoginForm />
    </div>
  );
}
