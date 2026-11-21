import type { Metadata } from "next";

import { DocumentSearch } from "@/app/components/portal/DocumentSearch";

export const metadata: Metadata = { title: "Tra cứu văn bản · Hỏi đáp pháp luật lao động" };

export default function DocumentsPage() {
  return (
    <div className="page">
      <DocumentSearch />
    </div>
  );
}
