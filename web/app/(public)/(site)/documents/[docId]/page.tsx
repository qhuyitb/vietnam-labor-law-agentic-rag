import type { Metadata } from "next";
import { Suspense } from "react";

import { DocumentView } from "@/app/components/portal/DocumentView";

export const metadata: Metadata = { title: "Văn bản · Hỏi đáp pháp luật lao động" };

// DocumentView đọc mã văn bản và `?article=` (và `?dieu=` của link cũ) phía trình duyệt; Suspense bắt buộc khi đọc search params
export default function DocumentPage() {
  return (
    <div className="page">
      <Suspense fallback={<p className="muted">Đang tải văn bản…</p>}>
        <DocumentView />
      </Suspense>
    </div>
  );
}
