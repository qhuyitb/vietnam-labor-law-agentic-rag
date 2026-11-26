import { useEffect, useId, useRef, useState } from "react";

import { MAX_REASON_CHARS } from "@/lib/labels.ts";

interface DialogProps {
  open: boolean;
  title: string;
  // Hậu quả của thao tác, nói rõ cho người bấm
  description: string;
  confirmLabel: string;
  // Thao tác nguy hiểm (khóa tài khoản, ngừng dùng văn bản): nút xác nhận màu đỏ
  danger?: boolean;
  // Bắt buộc ghi lý do: nút xác nhận tắt khi ô lý do trống
  reasonRequired?: boolean;
  // Ghi chú mẫu, bấm là điền vào ô
  quickNotes?: readonly string[];
  onConfirm: (note: string) => void;
  onClose: () => void;
}

// Hộp thoại xác nhận dùng chung cho các thao tác quản trị, thay window.prompt/confirm. Dùng <dialog>
// với showModal(): trình duyệt tự giữ focus trong hộp và đóng bằng Esc.
export function Dialog(props: DialogProps) {
  const { open, onClose } = props;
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
      className="adm-dialog"
      aria-labelledby="adm-dialog-title"
      // Trình duyệt tự đóng (Esc) thì báo lên để state của trang khớp. Khi trang đã đặt open=false
      // (sau xác nhận), close() trong effect cũng phát sự kiện này: bỏ qua để onClose không bị gọi thừa
      onClose={() => {
        if (open) onClose();
      }}
      onClick={(e) => {
        // Bấm ra nền mờ ngoài hộp thì đóng (phần trong hộp nằm trong .adm-dialog-body)
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {/* Ô ghi chú nằm trong component con: mỗi lần mở là một lần gắn mới nên ô trống lại */}
      {open && <DialogBody {...props} />}
    </dialog>
  );
}

function DialogBody({
  title,
  description,
  confirmLabel,
  danger = false,
  reasonRequired = false,
  quickNotes = [],
  onConfirm,
  onClose,
}: DialogProps) {
  const [note, setNote] = useState("");
  const noteId = useId();
  const blocked = reasonRequired && !note.trim();

  return (
    <form
      className="adm-dialog-body"
      method="dialog"
      onSubmit={(e) => {
        e.preventDefault();
        if (!blocked) onConfirm(note.trim());
      }}
    >
      <h2 id="adm-dialog-title">{title}</h2>
      <p className="muted">{description}</p>
      <label htmlFor={noteId} className="adm-field-label">
        {reasonRequired ? "Lý do (bắt buộc)" : "Ghi chú (không bắt buộc)"}
      </label>
      {quickNotes.length > 0 && (
        <div className="adm-quick-notes" aria-label="Ghi chú mẫu">
          {quickNotes.map((q) => (
            <button
              key={q}
              type="button"
              className="adm-chip"
              aria-pressed={note === q}
              onClick={() => setNote(q)}
            >
              {q}
            </button>
          ))}
        </div>
      )}
      <textarea
        id={noteId}
        rows={3}
        value={note}
        maxLength={MAX_REASON_CHARS}
        onChange={(e) => setNote(e.target.value)}
        required={reasonRequired}
        autoFocus
      />
      <div className="adm-dialog-actions">
        <button type="button" className="secondary" onClick={onClose}>
          Hủy
        </button>
        <button type="submit" className={danger ? "adm-danger" : undefined} disabled={blocked}>
          {confirmLabel}
        </button>
      </div>
    </form>
  );
}
