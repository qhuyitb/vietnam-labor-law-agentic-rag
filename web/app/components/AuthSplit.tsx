import Link from "next/link";
import type { ReactNode } from "react";

import { BookIcon, ChatIcon, CheckIcon, ScaleIcon } from "./chat/icons";
import { ThemeToggle } from "./ThemeToggle";

// Chỉ ghi điều hệ thống làm được thật; không khẩu hiệu kiểu "hàng đầu"
const POINTS = [
  { icon: <BookIcon />, text: "Trả lời kèm trích dẫn Điều, Khoản để bạn tự kiểm chứng." },
  { icon: <CheckIcon />, text: "Chỉ dùng văn bản còn hiệu lực." },
  { icon: <ChatIcon />, text: "Tài khoản lưu lịch sử hội thoại." },
];

// Chip chỉ để minh họa phạm vi, không bấm được
const TOPICS = [
  "Hợp đồng lao động",
  "Tiền lương",
  "Thử việc",
  "Kỷ luật, sa thải",
  "Bảo hiểm xã hội",
  "Thời giờ làm việc, nghỉ phép",
];

// Khung chia đôi của các trang tài khoản khi chưa đăng nhập (nhóm (auth)): form bên trái, panel nền
// navy có lưới xanh ngọc như hero trang chủ bên phải. Màn hẹp ẩn panel, chỉ còn form.
export function AuthSplit({ children }: { children: ReactNode }) {
  return (
    <div className="auth-split">
      <main className="auth-split-main">
        <div className="auth-split-top">
          <Link href="/" className="brand">
            <span className="brand-mark">
              <ScaleIcon />
            </span>
            Hỏi đáp pháp luật lao động
          </Link>
          <ThemeToggle />
        </div>
        <div className="auth-split-body">{children}</div>
      </main>
      <aside className="auth-split-panel" aria-label="Giới thiệu hệ thống">
        <div className="auth-split-panel-inner">
          <p className="auth-panel-title">Hỏi đáp pháp luật lao động Việt Nam, mỗi ý kèm Điều và Khoản.</p>
          <ul className="auth-points">
            {POINTS.map((p) => (
              <li key={p.text}>
                <span className="auth-point-icon" aria-hidden="true">
                  {p.icon}
                </span>
                {p.text}
              </li>
            ))}
          </ul>
          <p className="auth-topics-label">Chủ đề thường hỏi</p>
          <ul className="auth-topics">
            {TOPICS.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </div>
      </aside>
    </div>
  );
}
