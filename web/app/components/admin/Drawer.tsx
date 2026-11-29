import type { ReactNode } from "react";

import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";

// Khung chi tiết trượt từ phải (master-detail): rộng 480px trên desktop, toàn màn hình trên mobile,
// đóng bằng Esc, nút ✕ hoặc bấm ra nền mờ. Dựa trên Sheet của shadcn/ui (giữ focus trong khung);
// bảng phía sau không bị co cột.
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
  return (
    <Sheet open={open} onOpenChange={(o) => !o && onClose()}>
      <SheetContent
        side="right"
        className="w-full gap-0 p-0 data-[side=right]:w-full data-[side=right]:sm:max-w-[480px]"
      >
        <SheetHeader className="border-b pr-12">
          <SheetTitle className="text-base">{title}</SheetTitle>
        </SheetHeader>
        <div className="flex-1 overflow-y-auto p-4">{open && children}</div>
      </SheetContent>
    </Sheet>
  );
}
