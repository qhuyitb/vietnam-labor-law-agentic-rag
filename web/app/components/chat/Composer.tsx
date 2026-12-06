"use client";

import { COMPOSER_PRIVACY } from "@/lib/privacy.ts";
import { useEffect, useLayoutEffect, useRef, type FormEvent, type KeyboardEvent } from "react";

import { SendIcon, StopIcon } from "./icons";

const MAX_CHARS = 2000;
const MAX_HEIGHT_PX = 220;

// Ô nhập câu hỏi tự giãn theo nội dung. Enter gửi, Shift+Enter xuống dòng.
export function Composer({
  value,
  onChange,
  onSend,
  onStop,
  busy,
  awaiting,
  compact = false,
  focusKey,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: (text: string) => void;
  onStop: () => void;
  busy: boolean;
  awaiting: boolean;
  // Cửa sổ chat nhỏ (#160): chỉ một dòng cảnh báo ngắn ở chân
  compact?: boolean;
  // Đổi giá trị thì focus vào ô nhập, con trỏ ở cuối (mở cửa sổ, điền sẵn câu hỏi)
  focusKey?: number;
}) {
  const area = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = area.current;
    if (focusKey === undefined || !el) return;
    el.focus();
    el.setSelectionRange(el.value.length, el.value.length);
  }, [focusKey]);

  useLayoutEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT_PX)}px`;
  }, [value]);

  function submit(e: FormEvent) {
    e.preventDefault();
    const text = value.trim();
    if (text && !busy) onSend(text);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) submit(e);
  }

  return (
    <form className="composer" onSubmit={submit}>
      {awaiting && (
        <p className="awaiting">Hệ thống đang chờ bạn bổ sung thông tin cho câu hỏi trên.</p>
      )}
      <div className="composer-box">
        <textarea
          ref={area}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          maxLength={MAX_CHARS}
          rows={1}
          placeholder={
            awaiting
              ? "Nhập thông tin bổ sung…"
              : compact
                ? // cửa sổ chat nhỏ: câu ngắn để không tràn sang dòng thứ hai
                  "Hỏi về hợp đồng, lương, thử việc…"
                : "Nhập câu hỏi về Hợp đồng, Lương, Thử việc, Sa thải..."
          }
          aria-label={awaiting ? "Thông tin bổ sung" : "Câu hỏi"}
        />
        {busy ? (
          <button type="button" className="send-button" onClick={onStop} aria-label="Dừng">
            <StopIcon />
          </button>
        ) : (
          <button
            type="submit"
            className="send-button"
            disabled={!value.trim()}
            aria-label={awaiting ? "Gửi bổ sung" : "Gửi"}
          >
            <SendIcon />
          </button>
        )}
      </div>
      {compact ? (
        <p className="disclaimer disclaimer-compact" role="note">
          Chỉ để tham khảo, không thay thế tư vấn của luật sư.
        </p>
      ) : (
        <p className="disclaimer" role="note">
          Hệ thống chỉ tra cứu và tóm tắt văn bản pháp luật có trong kho, có thể sai hoặc thiếu; không
          thay thế tư vấn pháp lý của luật sư. {COMPOSER_PRIVACY}
        </p>
      )}
    </form>
  );
}
