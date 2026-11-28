"use client";

import { type ReactNode, useEffect, useRef } from "react";

// Hộp xác nhận theo giao diện (thay window.confirm của trình duyệt, vốn xám và ghi "localhost cho biết").
// Focus mặc định ở nút Hủy để Enter vội không xóa nhầm; Esc hoặc bấm nền tối = Hủy; Tab chỉ chạy vòng
// trong hộp; đóng thì trả focus về chỗ cũ (nút thùng rác ở thanh bên).
export function ConfirmDialog({
  title,
  children,
  confirmLabel,
  busyLabel,
  busy = false,
  onConfirm,
  onCancel,
}: {
  title: string;
  children: ReactNode;
  confirmLabel: string;
  busyLabel?: string;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const dialog = useRef<HTMLDivElement>(null);
  const cancelBtn = useRef<HTMLButtonElement>(null);
  // giữ hàm mới nhất trong ref để effect chỉ chạy một lần khi mở (xem ProfileModal)
  const cancel = useRef(onCancel);
  const isBusy = useRef(busy);
  useEffect(() => {
    cancel.current = onCancel;
    isBusy.current = busy;
  }, [onCancel, busy]);

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    cancelBtn.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isBusy.current) {
        e.preventDefault();
        cancel.current();
        return;
      }
      if (e.key !== "Tab" || !dialog.current) return;
      const items = [...dialog.current.querySelectorAll<HTMLElement>("button:not(:disabled)")];
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      opener?.focus?.();
    };
  }, []);

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && !busy && onCancel()}>
      <div
        className="modal confirm-dialog"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirm-title"
        aria-describedby="confirm-desc"
        ref={dialog}
      >
        <h2 id="confirm-title">{title}</h2>
        <div id="confirm-desc" className="confirm-desc">
          {children}
        </div>
        <div className="confirm-actions">
          <button type="button" className="secondary" ref={cancelBtn} onClick={onCancel} disabled={busy}>
            Hủy
          </button>
          <button type="button" className="danger" onClick={onConfirm} aria-busy={busy || undefined}>
            {busy && <span className="spinner" aria-hidden="true" />}
            {busy && busyLabel ? busyLabel : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
