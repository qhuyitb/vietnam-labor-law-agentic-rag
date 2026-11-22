import type { Metadata } from "next";

import { Profile } from "@/app/components/AuthForms";

export const metadata: Metadata = { title: "Hồ sơ · Hỏi đáp pháp luật lao động" };

export default function ProfilePage() {
  return (
    <div className="page narrow">
      <Profile />
    </div>
  );
}
