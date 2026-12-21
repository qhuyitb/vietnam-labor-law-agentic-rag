"use client";

import { useState, type ChangeEvent } from "react";

import { EyeIcon, EyeOffIcon } from "./chat/icons";

// Lỗi của một ô, ngay dưới ô đó. Ô gắn `aria-describedby` tới id này và `aria-invalid` khi có lỗi để
// trình đọc màn hình đọc lỗi cùng tên ô.
export function FieldError({ id, text }: { id: string; text: string | null | undefined }) {
  if (!text) return null;
  return (
    <p id={id} className="field-error small" role="alert">
      {text}
    </p>
  );
}

// Dòng xác nhận nhỏ dưới ô (ví dụ "Mật khẩu đã khớp"), không phải lỗi
export function FieldOk({ text }: { text: string }) {
  return <p className="field-ok small">{text}</p>;
}

// Ô mật khẩu có nút con mắt ẩn/hiện. Nút là type="button" để không gửi form, có nhãn đổi theo trạng
// thái cho trình đọc màn hình.
export function PasswordInput({
  id,
  value,
  onChange,
  onBlur,
  autoComplete,
  error,
  placeholder,
  required = true,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  onBlur?: () => void;
  autoComplete: "current-password" | "new-password";
  error?: string | null;
  placeholder?: string;
  required?: boolean;
}) {
  const [shown, setShown] = useState(false);
  const errorId = `${id}-error`;
  return (
    <>
      <div className="password-field">
        <input
          id={id}
          type={shown ? "text" : "password"}
          value={value}
          onChange={(e: ChangeEvent<HTMLInputElement>) => onChange(e.target.value)}
          onBlur={onBlur}
          autoComplete={autoComplete}
          placeholder={placeholder}
          required={required}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          spellCheck={false}
          autoCapitalize="off"
        />
        <button
          type="button"
          className="icon-button password-toggle"
          onClick={() => setShown((v) => !v)}
          aria-label={shown ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
          aria-pressed={shown}
          aria-controls={id}
        >
          {shown ? <EyeOffIcon /> : <EyeIcon />}
        </button>
      </div>
      <FieldError id={errorId} text={error} />
    </>
  );
}
