import type { Metadata } from "next";

import { THEME_KEY } from "@/lib/theme.ts";

import { AuthProvider } from "./components/AuthProvider";
import "./globals.css";

export const metadata: Metadata = {
  title: "Hỏi đáp pháp luật lao động",
  description: "Tra cứu và hỏi đáp pháp luật lao động Việt Nam có trích dẫn văn bản",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="vi" suppressHydrationWarning>
      <head>
        {/* Áp chế độ sáng/tối đã lưu trước khi trang vẽ, để không nháy màu; lỗi đọc thì theo hệ điều hành */}
        <script
          dangerouslySetInnerHTML={{
            __html: `try{var t=localStorage.getItem(${JSON.stringify(THEME_KEY)});if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`,
          }}
        />
        {/* Be Vietnam Pro tải lúc xem trang, không lúc build; mất mạng thì rơi về font hệ thống */}
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        {/* Quy tắc này viết cho pages/_document; đây là root layout nên đã áp cho mọi trang */}
        {/* eslint-disable-next-line @next/next/no-page-custom-font */}
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&display=swap"
        />
      </head>
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
