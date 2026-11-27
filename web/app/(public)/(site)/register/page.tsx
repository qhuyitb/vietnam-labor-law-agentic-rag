import type { Metadata } from "next";

import { RegisterForm } from "@/app/components/AuthForms";

export const metadata: Metadata = { title: "Đăng ký · Hỏi đáp pháp luật lao động" };

export default function RegisterPage() {
  return (
    <div className="page narrow">
      <RegisterForm />
    </div>
  );
}
