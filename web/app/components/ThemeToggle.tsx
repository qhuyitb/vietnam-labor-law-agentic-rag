"use client";

import { useEffect, useState } from "react";

import { THEME_KEY } from "@/lib/theme.ts";

import { MoonIcon, SunIcon } from "./chat/icons";

type Theme = "light" | "dark";

// Chế độ đang áp dụng: lựa chọn đã lưu (data-theme do script ở <head> đặt), không có thì theo hệ điều hành
function currentTheme(): Theme {
  const set = document.documentElement.dataset.theme;
  if (set === "light" || set === "dark") return set;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

// Nút chuyển sáng/tối. Chưa biết chế độ lúc render phía máy chủ, nên lần đầu chỉ vẽ khung nút rỗng
// (tránh lệch HTML khi hydrate), biểu tượng hiện ngay sau khi gắn vào trình duyệt.
export function ThemeToggle({ label = false }: { label?: boolean }) {
  const [theme, setTheme] = useState<Theme | null>(null);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- đọc chế độ từ DOM chỉ làm được ở trình duyệt
    setTheme(currentTheme());
  }, []);

  function toggle() {
    const next: Theme = (theme ?? currentTheme()) === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {
      // chặn lưu (cửa sổ riêng tư): vẫn đổi được trong phiên này
    }
    setTheme(next);
  }

  const toLight = theme === "dark";
  const text = toLight ? "Chế độ sáng" : "Chế độ tối";
  return (
    <button
      type="button"
      className="theme-toggle"
      onClick={toggle}
      aria-label={theme ? text : "Đổi chế độ sáng/tối"}
      title={theme ? text : undefined}
    >
      {theme && (toLight ? <SunIcon /> : <MoonIcon />)}
      {label && theme && <span>{text}</span>}
    </button>
  );
}
