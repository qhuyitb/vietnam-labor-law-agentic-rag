import { useId, useState } from "react";

import { MAX_REASON_CHARS } from "@/lib/labels.ts";

import { Button } from "@/components/ui/button";
import {
  Dialog as UIDialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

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

// Hộp thoại xác nhận dùng chung cho các thao tác quản trị, thay window.prompt/confirm. Dựa trên
// Dialog của shadcn/ui (Base UI): giữ focus trong hộp, đóng bằng Esc hoặc bấm ra nền mờ.
export function Dialog(props: DialogProps) {
  const { open, title, description, onClose } = props;
  return (
    <UIDialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        {/* Ô ghi chú nằm trong component con: mỗi lần mở là một lần gắn mới nên ô trống lại */}
        {open && <DialogBody {...props} />}
      </DialogContent>
    </UIDialog>
  );
}

function DialogBody({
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
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (!blocked) onConfirm(note.trim());
      }}
    >
      <Label htmlFor={noteId}>{reasonRequired ? "Lý do (bắt buộc)" : "Ghi chú (không bắt buộc)"}</Label>
      {quickNotes.length > 0 && (
        <div className="flex flex-wrap gap-1.5" aria-label="Ghi chú mẫu">
          {quickNotes.map((q) => (
            <Button
              key={q}
              type="button"
              size="sm"
              variant={note === q ? "default" : "outline"}
              aria-pressed={note === q}
              onClick={() => setNote(q)}
              className="h-auto min-h-7 py-1 whitespace-normal text-left"
            >
              {q}
            </Button>
          ))}
        </div>
      )}
      <Textarea
        id={noteId}
        rows={3}
        value={note}
        maxLength={MAX_REASON_CHARS}
        onChange={(e) => setNote(e.target.value)}
        required={reasonRequired}
        autoFocus
      />
      <DialogFooter className="mt-1">
        <Button type="button" variant="outline" onClick={onClose} className="max-sm:h-10">
          Hủy
        </Button>
        <Button
          type="submit"
          variant={danger ? "destructive" : "default"}
          disabled={blocked}
          className={danger ? "bg-destructive text-white hover:bg-destructive/90 max-sm:h-10" : "max-sm:h-10"}
        >
          {confirmLabel}
        </Button>
      </DialogFooter>
    </form>
  );
}
