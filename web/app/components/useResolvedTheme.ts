"use client";

import { useSyncExternalStore } from "react";

export type Theme = "light" | "dark";

const DARK_QUERY = "(prefers-color-scheme: dark)";

// Chế độ đang áp dụng: lựa chọn đã lưu (data-theme trên <html>, do script ở <head> hoặc nút đổi chế độ
// đặt), không có thì theo hệ điều hành.
export function currentTheme(): Theme {
  const set = document.documentElement.dataset.theme;
  if (set === "light" || set === "dark") return set;
  return window.matchMedia(DARK_QUERY).matches ? "dark" : "light";
}

function subscribe(onChange: () => void): () => void {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  const media = window.matchMedia(DARK_QUERY);
  media.addEventListener("change", onChange);
  return () => {
    observer.disconnect();
    media.removeEventListener("change", onChange);
  };
}

// Theo dõi chế độ sáng/tối hiện hành; phía máy chủ chưa biết nên trả null.
export function useResolvedTheme(): Theme | null {
  return useSyncExternalStore(subscribe, currentTheme, () => null);
}
