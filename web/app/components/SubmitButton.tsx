import type { ReactNode } from "react";

// Nút gửi form dùng chung cho trang công khai: ba trạng thái nhìn khác nhau.
// - Sẵn sàng: màu nút chính.
// - Đang gửi (`busy`): giữ màu, thêm vòng xoay, không bấm lại được (aria-busy; CSS chặn con trỏ). Không
//   dùng `disabled` lúc này để nút không chuyển sang xám như nút bị khóa.
// - Khóa (`ready` = false): nút rỗng viền đứt nét (globals.css), `hint` nói còn thiếu gì.
// Form gọi nút này vẫn phải tự bỏ qua submit khi đang busy (Enter trong ô nhập vẫn gửi form).
export function SubmitButton({
  busy,
  ready,
  busyLabel,
  hint,
  hintId,
  className,
  children,
}: {
  busy: boolean;
  ready: boolean;
  busyLabel?: string;
  hint?: string;
  hintId?: string;
  className?: string;
  children: ReactNode;
}) {
  const showHint = Boolean(hint) && !ready && !busy;
  return (
    <div className="submit-row">
      <button
        type="submit"
        className={className}
        disabled={!ready && !busy}
        aria-busy={busy || undefined}
        aria-describedby={showHint ? hintId : undefined}
      >
        {busy && <span className="spinner" aria-hidden="true" />}
        {busy && busyLabel ? busyLabel : children}
      </button>
      {showHint && (
        <span id={hintId} className="submit-hint small">
          {hint}
        </span>
      )}
    </div>
  );
}
