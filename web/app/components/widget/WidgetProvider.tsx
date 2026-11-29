"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { useAuth } from "../AuthProvider";
import { useChat, type Chat } from "../chat/useChat";

// Văn bản người dùng đang xem ở /documents/<id> (#160 mục 5): cửa sổ chat hiện chip "Hỏi về văn bản
// này" mà không phải gọi API thêm
export interface PageDocument {
  id: string;
  docNum: string | null;
  title: string;
  article: string | null;
}

// Câu điền sẵn khi bấm "Hỏi về văn bản này": chưa gửi, người dùng gõ tiếp ý mình hỏi
export function documentDraft(doc: PageDocument): string {
  const name = doc.docNum ?? doc.title;
  return doc.article ? `Điều ${doc.article} ${name} quy định ` : `Văn bản ${name} quy định `;
}

interface WidgetState {
  open: boolean;
  setOpen: (open: boolean) => void;
  // Mở cửa sổ, có thể điền sẵn ô nhập (chưa gửi)
  openWith: (draft?: string) => void;
  chat: Chat;
  input: string;
  setInput: (text: string) => void;
  // Tăng mỗi lần cần đưa con trỏ vào ô nhập (mở cửa sổ, điền sẵn)
  focusKey: number;
  // Có câu trả lời mới khi cửa sổ đang đóng: nút hiện chấm đỏ
  unread: boolean;
  pageDocument: PageDocument | null;
  setPageDocument: (doc: PageDocument | null) => void;
  newConversation: () => void;
}

const WidgetContext = createContext<WidgetState | null>(null);

// Trạng thái của chatbot ở góc màn hình, đặt trong layout (site) để chuyển trang không mất: cửa sổ đang
// mở hay đóng, hội thoại (useChat dùng chung với /chat), câu đang gõ dở. Khách thì hội thoại còn giữ
// trong sessionStorage, chung khóa với /chat.
export function WidgetProvider({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const [open, setOpenState] = useState(false);
  const [input, setInput] = useState("");
  const [focusKey, setFocusKey] = useState(0);
  const [unread, setUnread] = useState(false);
  const [pageDocument, setPageDocument] = useState<PageDocument | null>(null);
  const openRef = useRef(open);
  useEffect(() => {
    openRef.current = open;
  }, [open]);

  const onAnswer = useCallback(() => {
    if (!openRef.current) setUnread(true);
  }, []);
  const chat = useChat({ onAnswer, guest: !user, ready: !loading });

  // Đổi người dùng (đăng nhập, đăng xuất): bắt đầu hội thoại mới, không để lẫn hai người
  const { reset } = chat;
  const lastUser = useRef<number | null | undefined>(undefined);
  useEffect(() => {
    if (loading) return;
    const id = user?.id ?? null;
    const changed = lastUser.current !== undefined && lastUser.current !== id;
    lastUser.current = id;
    if (!changed) return;
    // Hẹn sang lượt sau: setState của reset không chạy đồng bộ trong thân effect
    const timer = setTimeout(reset, 0);
    return () => clearTimeout(timer);
  }, [user, loading, reset]);

  const setOpen = useCallback((next: boolean) => {
    setOpenState(next);
    if (next) {
      setUnread(false);
      setFocusKey((k) => k + 1);
    }
  }, []);

  const openWith = useCallback(
    (draft?: string) => {
      if (draft !== undefined) setInput(draft);
      setOpen(true);
    },
    [setOpen],
  );

  const newConversation = useCallback(() => {
    reset();
    setInput("");
  }, [reset]);

  return (
    <WidgetContext.Provider
      value={{
        open,
        setOpen,
        openWith,
        chat,
        input,
        setInput,
        focusKey,
        unread,
        pageDocument,
        setPageDocument,
        newConversation,
      }}
    >
      {children}
    </WidgetContext.Provider>
  );
}

export function useWidget(): WidgetState {
  const state = useContext(WidgetContext);
  if (!state) throw new Error("useWidget phải nằm trong WidgetProvider");
  return state;
}

// Cho component có thể nằm ngoài layout (site), ví dụ DocumentView dùng lại ở nơi khác
export function useOptionalWidget(): WidgetState | null {
  return useContext(WidgetContext);
}
