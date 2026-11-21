"use client";

import { useEffect, useState } from "react";

import { errorMessage } from "@/lib/api.ts";

interface Loaded<T> {
  // Tham số của lần tải đã xong gần nhất (JSON); khác `key` hiện tại nghĩa là đang tải
  key: string | null;
  data: T | null;
  error: string | null;
}

// Tải dữ liệu theo tham số và tải lại khi tham số đổi. Phản hồi của tham số cũ về muộn bị bỏ qua,
// nên đổi bộ lọc nhanh không làm bảng hiện kết quả của lần lọc trước. `fetcher` phải cố định
// (hàm cấp module như `listUsers`).
export function useLoad<P, T>(params: P, fetcher: (p: P) => Promise<T>) {
  const key = JSON.stringify(params);
  const [state, setState] = useState<Loaded<T>>({ key: null, data: null, error: null });

  useEffect(() => {
    let current = true;
    fetcher(JSON.parse(key) as P).then(
      (data) => {
        if (current) setState({ key, data, error: null });
      },
      (e: unknown) => {
        if (current) setState((s) => ({ key, data: s.data, error: errorMessage(e) }));
      },
    );
    return () => {
      current = false;
    };
  }, [key, fetcher]);

  return {
    data: state.data,
    error: state.error,
    busy: state.key !== key,
    // Sửa dữ liệu đang hiện sau một thao tác (khóa tài khoản, ngừng văn bản...)
    patch: (f: (data: T) => T) => setState((s) => (s.data ? { ...s, data: f(s.data) } : s)),
  };
}
