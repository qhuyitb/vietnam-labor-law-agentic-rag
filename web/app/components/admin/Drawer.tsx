import { useEffect, useRef, type ReactNode } from "react";

import { CloseIcon } from "../chat/icons";

// Khung chi tiết trượt từ phải (master-detail): rộng 480px trên desktop, toàn màn hình trên mobile,
// đóng bằng Esc, nút ✕ hoặc bấm ra nền mờ. Dùng <dialog> + showModal() để trình duyệt giữ focus
// trong khung; bảng phía sau không bị co cột.
export function Drawer({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className="adm-drawer"
      aria-labelledby="adm-drawer-title"
      // Trình duyệt tự đóng (Esc) thì báo lên để state của trang khớp. Khi trang đã đặt open=false
      // (sau xác nhận), close() trong effect cũng phát sự kiện này: bỏ qua để onClose không bị gọi thừa
      onClose={() => {
        if (open) onClose();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {open && (
        <div className="adm-drawer-panel">
          <header className="adm-drawer-head">
            <h2 id="adm-drawer-title">{title}</h2>
            <button type="button" className="icon-button" onClick={onClose} aria-label="Đóng">
              <CloseIcon />
            </button>
          </header>
          <div className="adm-drawer-body">{children}</div>
        </div>
      )}
    </dialog>
  );
}
