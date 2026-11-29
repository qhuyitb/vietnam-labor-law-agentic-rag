"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { SESSION_LOST_EVENT, getMe } from "@/lib/api.ts";
import { clearGuestChat } from "@/lib/guestChat.ts";
import type { User } from "@/lib/types.ts";

interface AuthState {
  // null: khách (chưa đăng nhập)
  user: User | null;
  // Đang hỏi backend xem cookie phiên còn hợp lệ không
  loading: boolean;
  setUser: (user: User | null) => void;
}

const AuthContext = createContext<AuthState | null>(null);

// Giữ người đang đăng nhập cho cả app. Phiên nằm trong cookie httpOnly nên JavaScript không đọc được,
// phải hỏi `/auth/me` khi mở trang.
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUserState] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  // Đăng nhập, đăng xuất, mất phiên: bỏ hội thoại khách đang giữ trong sessionStorage (#160). Phiên
  // của khách không chuyển vào tài khoản, nên giữ lại chỉ làm lẫn hai người dùng trên cùng máy.
  const setUser = useCallback((next: User | null) => {
    clearGuestChat();
    setUserState(next);
  }, []);

  useEffect(() => {
    let alive = true;
    getMe()
      .then((me) => {
        if (alive) setUserState(me);
      })
      .catch(() => {
        // backend tắt: coi như khách, các trang tự báo lỗi khi gọi API
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    // Mất phiên giữa chừng (hết hạn, đổi mật khẩu ở máy khác, bị khóa): về trạng thái khách
    const lost = () => setUser(null);
    window.addEventListener(SESSION_LOST_EVENT, lost);
    return () => {
      alive = false;
      window.removeEventListener(SESSION_LOST_EVENT, lost);
    };
  }, [setUser]);

  return (
    <AuthContext.Provider value={{ user, loading, setUser }}>{children}</AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const state = useContext(AuthContext);
  if (!state) throw new Error("useAuth phải nằm trong AuthProvider");
  return state;
}
