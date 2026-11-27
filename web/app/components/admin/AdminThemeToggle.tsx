"use client";

import { MoonIcon, SunIcon } from "lucide-react";

import { THEME_KEY } from "@/lib/theme.ts";

import { DropdownMenuItem } from "@/components/ui/dropdown-menu";

import { currentTheme, useResolvedTheme } from "../useResolvedTheme";

// Đổi sáng/tối từ menu tài khoản của trang quản trị. Cùng cơ chế với ThemeToggle của trang công khai
// (data-theme trên <html>, lưu localStorage) nên lựa chọn giữ nguyên khi chuyển giữa hai khu.
export function ThemeMenuItem() {
  const theme = useResolvedTheme();
  const toLight = theme === "dark";

  function toggle() {
    const next = currentTheme() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {
      // chặn lưu (cửa sổ riêng tư): vẫn đổi được trong phiên này
    }
  }

  return (
    <DropdownMenuItem onClick={toggle} closeOnClick={false}>
      {toLight ? <SunIcon /> : <MoonIcon />}
      {toLight ? "Chế độ sáng" : "Chế độ tối"}
    </DropdownMenuItem>
  );
}
