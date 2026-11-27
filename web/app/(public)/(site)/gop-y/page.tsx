import type { Metadata } from "next";

import { FeedbackPage } from "@/app/components/portal/FeedbackPage";

export const metadata: Metadata = { title: "Góp ý · Hỏi đáp pháp luật lao động" };

export default function FeedbackRoute() {
  return (
    <div className="page">
      <FeedbackPage />
    </div>
  );
}
