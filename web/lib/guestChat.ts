// Hội thoại đang mở của khách (chưa đăng nhập), giữ trong sessionStorage để reload, chuyển trang hay
// bấm "Mở rộng" từ widget sang /chat không mất (#160). Backend không lưu hội thoại của khách, còn
// session_id thì giữ nguyên nên agent vẫn nhớ ngữ cảnh khi hỏi tiếp.
//
// Chỉ sessionStorage, không localStorage: câu hỏi về lao động hay dính chuyện riêng, máy dùng chung
// thì người sau đọc được; đóng tab là mất. Lượt đang stream dở được lưu như lượt đã dừng (không có câu
// trả lời), mở lại thì hiện "chưa có câu trả lời" giống lượt lỗi.

import type { Turn } from "./conversation.ts";

export const GUEST_CHAT_KEY = "lawrag.guestChat";

export interface GuestChat {
  sessionId: string;
  turns: Turn[];
  awaitingReply: boolean;
}

// Chuỗi lưu: bỏ các bước xử lý (nặng, không cần khi xem lại); lượt dở thành lượt đã dừng
export function serializeGuestChat(chat: GuestChat): string {
  const turns = chat.turns.map((t) => ({ ...t, steps: [], running: false }));
  return JSON.stringify({ v: 1, sessionId: chat.sessionId, turns, awaitingReply: chat.awaitingReply });
}

// Đọc lại có kiểm: chuỗi hỏng hay sai dạng (sửa tay, bản cũ) thì coi như không có
export function parseGuestChat(raw: string | null): GuestChat | null {
  if (!raw) return null;
  try {
    const data = JSON.parse(raw) as Partial<GuestChat> & { v?: number };
    if (data.v !== 1 || typeof data.sessionId !== "string" || !Array.isArray(data.turns)) return null;
    const turns = data.turns.filter(
      (t): t is Turn =>
        !!t && typeof t.id === "number" && typeof t.text === "string" && Array.isArray(t.steps),
    );
    if (turns.length === 0) return null;
    return { sessionId: data.sessionId, turns, awaitingReply: data.awaitingReply === true };
  } catch {
    return null;
  }
}

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    // Trình duyệt chặn storage (chế độ riêng tư nghiêm ngặt): chạy như không lưu
    return null;
  }
}

export function loadGuestChat(): GuestChat | null {
  return parseGuestChat(storage()?.getItem(GUEST_CHAT_KEY) ?? null);
}

export function saveGuestChat(chat: GuestChat): void {
  try {
    if (chat.turns.length > 0) storage()?.setItem(GUEST_CHAT_KEY, serializeGuestChat(chat));
  } catch {
    // Hết dung lượng: bỏ qua, chỉ mất khả năng khôi phục khi reload
  }
}

export function clearGuestChat(): void {
  try {
    storage()?.removeItem(GUEST_CHAT_KEY);
  } catch {
    // như trên
  }
}
