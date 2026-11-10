"use client";

import { useEffect, useRef, useState } from "react";

import type { User } from "@/lib/types.ts";

import { PasswordForm, ProfileInfoForm } from "../AuthForms";
import { CloseIcon } from "./icons";

// US04 dạng cửa sổ nổi: tab Thông tin cơ bản và tab Đổi mật khẩu. Esc hoặc bấm nền tối để đóng.
export function ProfileModal({ user, onClose }: { user: User; onClose: () => void }) {
  const [tab, setTab] = useState<"info" | "password">("info");
  const dialog = useRef<HTMLDivElement>(null);
  // Cha truyền `onClose` mới mỗi lần vẽ lại (đang nhận câu trả lời, vừa lưu tên...). Giữ trong ref để
  // effect dưới chỉ chạy một lần khi mở; chạy lại sẽ focus cả cửa sổ và cướp con trỏ khỏi ô đang gõ.
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close.current();
    };
    document.addEventListener("keydown", onKey);
    dialog.current?.focus();
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="profile-title"
        tabIndex={-1}
        ref={dialog}
      >
        <div className="modal-head">
          <h2 id="profile-title">Thông tin cá nhân</h2>
          <button type="button" className="icon-button" onClick={onClose} aria-label="Đóng">
            <CloseIcon />
          </button>
        </div>
        <div className="tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "info"}
            className={tab === "info" ? "tab active" : "tab"}
            onClick={() => setTab("info")}
          >
            Thông tin cơ bản
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "password"}
            className={tab === "password" ? "tab active" : "tab"}
            onClick={() => setTab("password")}
          >
            Đổi mật khẩu
          </button>
        </div>
        <div role="tabpanel" className="modal-body">
          {tab === "info" ? <ProfileInfoForm user={user} /> : <PasswordForm />}
        </div>
      </div>
    </div>
  );
}
