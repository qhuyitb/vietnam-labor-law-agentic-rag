import Link from "next/link";

import { GUEST_QUOTA } from "@/lib/privacy.ts";

import styles from "./guestQuota.module.css";

// Dùng chung cho /chat và cửa sổ chat nhỏ (#160): khách còn ít lượt thì nhắc, hết lượt (429
// guest_quota, #159) thì thay ô nhập bằng thẻ mời đăng nhập. Hội thoại đang có vẫn giữ nguyên.

const LOGIN = "/login?next=/chat";

// Chỉ hiện khi còn từ 2 câu trở xuống cho đỡ rối
export function GuestQuotaLine({ remaining }: { remaining: number | null }) {
  if (remaining === null || remaining > 2) return null;
  return (
    <p className={styles.line}>
      Còn {remaining}/{GUEST_QUOTA} câu hôm nay · <Link href={LOGIN}>Đăng nhập</Link> để hỏi không giới
      hạn
    </p>
  );
}

export function GuestQuotaCard() {
  return (
    <div className={styles.card} role="status">
      <strong>Bạn đã dùng hết {GUEST_QUOTA} câu hỏi miễn phí trong 24 giờ</strong>
      <p>Đăng nhập hoặc tạo tài khoản để hỏi tiếp và lưu lịch sử trò chuyện.</p>
      <div className={styles.actions}>
        <Link href={LOGIN} className="button">
          Đăng nhập
        </Link>
        <Link href="/register" className="button secondary">
          Đăng ký
        </Link>
      </div>
    </div>
  );
}
