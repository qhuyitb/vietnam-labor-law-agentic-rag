"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiFailure, errorMessage, resumeStream, streamQuestion } from "@/lib/api.ts";
import { newSessionId, type Turn } from "@/lib/conversation.ts";
import { clearGuestChat, loadGuestChat, saveGuestChat } from "@/lib/guestChat.ts";
import type { Answer, AnswerFeedback, StepEvent } from "@/lib/types.ts";

// Trạng thái một hội thoại, đủ để dựng lại khung chat (mở lại từ lịch sử, khôi phục hội thoại khách)
export interface ChatSnapshot {
  sessionId: string | null;
  turns: Turn[];
  awaitingReply: boolean;
}

export interface ChatCallbacks {
  // Có câu trả lời (stream xong, không lỗi)
  onAnswer?: (answer: Answer) => void;
  // Lượt hỏi kết thúc, thành công hay lỗi (ví dụ để tải lại danh sách hội thoại)
  onSettled?: () => void;
}

export interface ChatOptions extends ChatCallbacks {
  // Người dùng là khách: giữ hội thoại đang mở trong sessionStorage (#160 mục 4)
  guest?: boolean;
  // Đã biết người dùng là khách hay tài khoản (AuthProvider tải xong): chỉ nạp lại sau lúc này
  ready?: boolean;
}

export interface Chat extends ChatSnapshot {
  busy: boolean;
  // Khách: số câu còn hỏi được (header X-Guest-Quota-Remaining, #159); null khi chưa biết
  guestQuotaRemaining: number | null;
  // Khách đã dùng hết hạn mức (429 guest_quota): khóa ô nhập, mời đăng nhập
  guestQuotaExceeded: boolean;
  send: (text: string) => Promise<void>;
  stop: () => void;
  reset: () => void;
  hydrate: (snapshot: ChatSnapshot) => void;
  setFeedback: (turnId: number, feedback: AnswerFeedback | null) => void;
}

// Logic hội thoại dùng chung cho trang /chat (ChatApp) và cửa sổ chat nhỏ (ChatWidget, #160): gửi câu
// hỏi qua /stream, câu bổ sung khi hệ thống hỏi lại qua /resume/stream, dừng, bắt đầu lại, nạp lại một
// hội thoại có sẵn. Giao diện nằm ở component gọi hook này.
//
// Khách (#160 mục 4): hội thoại đang mở được nạp lại một lần lúc khởi động, lưu sau mỗi lượt xong và
// xóa khi reset(). Widget và trang /chat dùng chung một khóa sessionStorage nên reload, chuyển trang
// hay "Mở rộng" đều thấy cùng hội thoại. Tài khoản thì không đụng tới storage.
export function useChat({
  onAnswer,
  onSettled,
  guest = false,
  ready = true,
}: ChatOptions = {}): Chat {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  // Graph đang dừng ở ask_user: tin nhắn tiếp theo là câu trả lời gửi vào /resume/stream
  const [awaitingReply, setAwaitingReply] = useState(false);
  const [busy, setBusy] = useState(false);
  const [guestQuotaRemaining, setGuestQuotaRemaining] = useState<number | null>(null);
  const [guestQuotaExceeded, setGuestQuotaExceeded] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const nextId = useRef(1);
  // Callback mới nhất mà không cần đưa vào dependency của send
  const callbacks = useRef<ChatCallbacks>({ onAnswer, onSettled });
  useEffect(() => {
    callbacks.current = { onAnswer, onSettled };
  }, [onAnswer, onSettled]);

  // Rời trang thì hủy lượt đang stream
  useEffect(() => () => abort.current?.abort(), []);

  const hydrate = useCallback((snapshot: ChatSnapshot) => {
    nextId.current = snapshot.turns.reduce((max, t) => Math.max(max, t.id), 0) + 1;
    setTurns(snapshot.turns);
    setSessionId(snapshot.sessionId);
    setAwaitingReply(snapshot.awaitingReply);
  }, []);

  // Khách: nạp lại hội thoại đã giữ, một lần
  const restored = useRef(false);
  useEffect(() => {
    if (!ready || !guest || restored.current) return;
    restored.current = true;
    const saved = loadGuestChat();
    if (!saved) return;
    // Hẹn sang lượt sau: setState của hydrate không chạy đồng bộ trong thân effect
    const timer = setTimeout(() => hydrate(saved), 0);
    return () => clearTimeout(timer);
  }, [ready, guest, hydrate]);

  // Khách: lưu sau mỗi lượt xong (lượt dở lúc reload được lưu thành "chưa có câu trả lời")
  useEffect(() => {
    if (!guest || !restored.current || busy || !sessionId) return;
    saveGuestChat({ sessionId, turns, awaitingReply });
  }, [guest, busy, sessionId, turns, awaitingReply]);

  const update = useCallback((id: number, patch: (t: Turn) => Partial<Turn>) => {
    setTurns((all) => all.map((t) => (t.id === id ? { ...t, ...patch(t) } : t)));
  }, []);

  async function send(text: string) {
    const id = nextId.current++;
    const kind = awaitingReply && sessionId ? "reply" : "ask";
    // Hội thoại mới thì tự tạo id trước khi gửi: câu hỏi lỗi thì server không trả id về, có sẵn id
    // mới hỏi lại được trong cùng hội thoại (backend vẫn lưu câu hỏi lỗi của tài khoản)
    const sid = sessionId ?? newSessionId();
    if (!sessionId) setSessionId(sid);
    setTurns((all) => [...all, { id, kind, text, steps: [], running: true }]);
    setBusy(true);
    const controller = new AbortController();
    abort.current = controller;
    const onStep = (step: StepEvent) => update(id, (t) => ({ steps: [...t.steps, step] }));
    try {
      const answer =
        kind === "reply" && sessionId
          ? await resumeStream(sessionId, text, onStep, controller.signal)
          : await streamQuestion(text, sid, onStep, controller.signal, (meta) => {
              if (meta.guestQuotaRemaining !== null) setGuestQuotaRemaining(meta.guestQuotaRemaining);
            });
      setSessionId(answer.session_id);
      setAwaitingReply(answer.awaiting_reply);
      update(id, () => ({ answer, running: false }));
      callbacks.current.onAnswer?.(answer);
    } catch (e) {
      if (e instanceof ApiFailure) {
        // 409: phiên không còn chờ trả lời, tin nhắn sau là câu hỏi mới.
        // 404: hội thoại đã bị xóa (ở tab khác chẳng hạn), câu sau mở hội thoại mới.
        if (e.error.status === 409 || e.error.status === 404) setAwaitingReply(false);
        if (e.error.status === 404) setSessionId(null);
        if (e.error.status === 429 && e.error.code === "guest_quota") {
          setGuestQuotaExceeded(true);
          setGuestQuotaRemaining(0);
        }
      }
      update(id, () => ({ error: errorMessage(e), running: false }));
    } finally {
      abort.current = null;
      setBusy(false);
      callbacks.current.onSettled?.();
    }
  }

  // Các hàm dưới giữ nguyên danh tính giữa các lần render để dùng được trong dependency của effect
  const stop = useCallback(() => abort.current?.abort(), []);

  // Bắt đầu hội thoại mới; bỏ luôn hội thoại khách đang giữ (khóa chỉ chứa hội thoại của khách nên
  // xóa cả khi là tài khoản cũng không mất gì)
  const reset = useCallback(() => {
    abort.current?.abort();
    setTurns([]);
    setSessionId(null);
    setAwaitingReply(false);
    clearGuestChat();
  }, []);

  const setFeedback = useCallback(
    (turnId: number, feedback: AnswerFeedback | null) => update(turnId, () => ({ feedback })),
    [update],
  );

  return {
    turns,
    sessionId,
    awaitingReply,
    busy,
    guestQuotaRemaining,
    guestQuotaExceeded,
    send,
    stop,
    reset,
    hydrate,
    setFeedback,
  };
}
