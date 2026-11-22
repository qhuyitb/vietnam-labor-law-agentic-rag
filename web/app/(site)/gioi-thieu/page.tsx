import type { Metadata } from "next";

import { AboutPage } from "@/app/components/portal/AboutPage";

export const metadata: Metadata = { title: "Giới thiệu hệ thống · Hỏi đáp pháp luật lao động" };

export default function AboutRoute() {
  return (
    <div className="page">
      <AboutPage />
    </div>
  );
}
