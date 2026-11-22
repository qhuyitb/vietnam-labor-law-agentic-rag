import type { Metadata } from "next";

import { AdminApp } from "@/app/components/admin/AdminApp";

export const metadata: Metadata = { title: "Quản trị · Hỏi đáp pháp luật lao động" };

export default function AdminPage() {
  return (
    <div className="page">
      <h1>Quản trị</h1>
      <AdminApp />
    </div>
  );
}
