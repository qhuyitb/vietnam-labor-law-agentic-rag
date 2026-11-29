import { Suspense } from "react";

import { SiteFooter } from "@/app/components/SiteFooter";
import { SiteHeader } from "@/app/components/SiteHeader";
import { ChatLauncher } from "@/app/components/widget/ChatLauncher";
import { WidgetProvider } from "@/app/components/widget/WidgetProvider";

// Các trang có header và footer chung (trang chủ, giới thiệu, tra cứu, góp ý, tài khoản).
// Khung chat /chat nằm ngoài nhóm này vì có thanh bên riêng chứa tài khoản; tách bằng route group
// thay vì để header tự ẩn theo đường dẫn, vì rẽ nhánh theo đường dẫn làm HTML render sẵn lệch với
// trình duyệt (hydration).
export default function SiteLayout({ children }: LayoutProps<"/">) {
  return (
    // Chatbot ở góc màn hình (#160): provider ở layout nên chuyển trang trong nhóm không mất hội thoại.
    // ChatLauncher đọc usePathname nên cần Suspense (trang /documents/[docId] chưa biết đường dẫn lúc
    // build, cacheComponents)
    <WidgetProvider>
      <div className="site-shell">
        <SiteHeader />
        <main>{children}</main>
        <SiteFooter />
      </div>
      <Suspense fallback={null}>
        <ChatLauncher />
      </Suspense>
    </WidgetProvider>
  );
}
