"use client";

import { Maximize2, X } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useSyncExternalStore } from "react";

import type { Turn } from "@/lib/conversation.ts";
import { saveGuestChat } from "@/lib/guestChat.ts";
import { GUEST_HANDOFF_NOTE } from "@/lib/privacy.ts";
import { describeStep } from "@/lib/steps.ts";
import { TOPICS } from "@/lib/topics.ts";
import type { Citation } from "@/lib/types.ts";

import { AnswerView } from "../AnswerView";
import { useAuth } from "../AuthProvider";
import { Composer } from "../chat/Composer";
import { FeedbackBar } from "../chat/FeedbackBar";
import { GuestQuotaCard, GuestQuotaLine } from "../chat/GuestQuota";
import { Mascot } from "./Mascot";
import { documentDraft, useWidget, type PageDocument } from "./WidgetProvider";
import styles from "./widget.module.css";

// Câu hỏi mẫu khi chưa có tin nhắn: lấy từ các chủ đề ở trang chủ
const SAMPLES = TOPICS.slice(0, 3).map((t) => t.question);

// Màn hẹp (khớp @media trong widget.module.css): cửa sổ là sheet toàn màn hình, trượt từ dưới lên
const NARROW = "(max-width: 639px)";

function subscribeNarrow(onChange: () => void): () => void {
  const query = window.matchMedia(NARROW);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

function useNarrow(): boolean {
  return useSyncExternalStore(
    subscribeNarrow,
    () => window.matchMedia(NARROW).matches,
    () => false,
  );
}

function citationHref(c: Citation): string {
  const article = c.article_number ? `?article=${encodeURIComponent(c.article_number)}` : "";
  return `/documents/${encodeURIComponent(c.doc_id)}${article}`;
}

function citationLabel(c: Citation, index: number): string {
  const where = c.article_number ? `Điều ${c.article_number}` : "";
  return `[${index + 1}] ${[where, c.doc_num ?? ""].filter(Boolean).join(" ")}`.trim();
}

function documentChipLabel(doc: PageDocument): string {
  return doc.article ? `Hỏi về Điều ${doc.article} của văn bản này` : "Hỏi về văn bản này";
}

// Cửa sổ chat nhỏ (#160): dùng chung hội thoại với /chat qua useChat trong WidgetProvider. Không có
// panel căn cứ và danh sách bước như trang to; muốn xem đầy đủ thì bấm "Mở rộng".
export default function ChatWidget() {
  const router = useRouter();
  const { user } = useAuth();
  const w = useWidget();
  const { chat, open, setOpen, input, setInput, focusKey, pageDocument } = w;
  const reduceMotion = useReducedMotion() ?? false;
  const narrow = useNarrow();
  const bottom = useRef<HTMLDivElement>(null);

  // Esc để đóng
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, setOpen]);

  // Thao tác ra ngoài thì tự đóng: bấm chỗ khác, hoặc focus sang ô khác (Tab vào ô tìm kiếm rồi gõ).
  // Cửa sổ và nút robot (ChatLauncher) mang data-chat-widget nên bấm trong đó không tính. Chữ đang gõ dở
  // vẫn giữ trong WidgetProvider, mở lại là còn.
  useEffect(() => {
    if (!open) return;
    const outside = (target: EventTarget | null) =>
      target instanceof Element && !target.closest("[data-chat-widget]");
    const onPointer = (e: PointerEvent) => {
      if (outside(e.target)) setOpen(false);
    };
    const onFocus = (e: FocusEvent) => {
      if (outside(e.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("focusin", onFocus);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("focusin", onFocus);
    };
  }, [open, setOpen]);

  useEffect(() => {
    if (open) bottom.current?.scrollIntoView({ block: "end" });
  }, [chat.turns, open]);

  if (!open) return null;

  function send(text: string) {
    setInput("");
    void chat.send(text);
  }

  // Sang trang to: tài khoản thì mở đúng hội thoại đã lưu ở backend; khách thì ghi hội thoại vào
  // sessionStorage (chung khóa với /chat) rồi chuyển trang
  function expand() {
    if (user) {
      router.push(chat.sessionId && chat.turns.length > 0 ? `/chat?c=${chat.sessionId}` : "/chat");
    } else {
      if (chat.sessionId) {
        saveGuestChat({
          sessionId: chat.sessionId,
          turns: chat.turns,
          awaitingReply: chat.awaitingReply,
        });
      }
      router.push("/chat");
    }
    setOpen(false);
  }

  // Mở cửa sổ: desktop bung từ góc nút (scale + fade, spring), màn hẹp trượt từ dưới lên, giảm chuyển
  // động thì chỉ fade
  const appear = reduceMotion
    ? { initial: { opacity: 0 }, animate: { opacity: 1 }, transition: { duration: 0.15 } }
    : narrow
      ? {
          initial: { y: "100%" },
          animate: { y: 0 },
          transition: { type: "spring" as const, duration: 0.3, bounce: 0 },
        }
      : {
          initial: { opacity: 0, scale: 0.9 },
          animate: { opacity: 1, scale: 1 },
          transition: { type: "spring" as const, duration: 0.25, bounce: 0.2 },
        };

  const empty = chat.turns.length === 0;
  const docChip = pageDocument && (
    <button
      type="button"
      className={`${styles.chip} ${styles.docChip}`}
      onClick={() => w.openWith(documentDraft(pageDocument))}
    >
      {documentChipLabel(pageDocument)}
    </button>
  );

  return (
    <motion.div
      className={styles.window}
      role="dialog"
      aria-label="Trợ lý luật lao động"
      data-chat-widget=""
      {...appear}
    >
      <header className={styles.header}>
        <Mascot size={28} />
        <div className={styles.headerTitle}>
          <strong>Trợ lý luật lao động</strong>
          <span className={styles.status} data-busy={chat.busy ? "" : undefined}>
            {chat.busy ? "Đang tra cứu…" : "Sẵn sàng"}
          </span>
        </div>
        <button type="button" className={styles.headerButton} onClick={expand} title="Mở rộng">
          <Maximize2 size={16} aria-hidden="true" />
          <span>Mở rộng</span>
        </button>
        <button
          type="button"
          className={styles.headerButton}
          onClick={() => setOpen(false)}
          aria-label="Đóng"
        >
          <X size={18} aria-hidden="true" />
        </button>
      </header>

      <div className={styles.body} aria-live="polite">
        {empty && (
          <div className={styles.welcome}>
            <p>
              Chào bạn! Hỏi tôi về pháp luật lao động Việt Nam, câu trả lời kèm Điều, Khoản để bạn tự
              kiểm chứng.
            </p>
            <div className={styles.chips}>
              {docChip}
              {SAMPLES.map((q) => (
                <button
                  key={q}
                  type="button"
                  className={styles.chip}
                  onClick={() => send(q)}
                  disabled={chat.busy || chat.guestQuotaExceeded}
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}
        {/* initial={false}: lượt có sẵn lúc mở cửa sổ (hội thoại cũ) hiện ngay, chỉ lượt mới trượt vào */}
        <AnimatePresence initial={false}>
          {chat.turns.map((t, i) => (
            <WidgetTurn
              key={t.id}
              turn={t}
              pending={chat.awaitingReply && i === chat.turns.length - 1}
              superseded={i < chat.turns.length - 1}
              reduceMotion={reduceMotion}
              onCite={(c) => router.push(citationHref(c))}
              onFeedback={(f) => chat.setFeedback(t.id, f)}
            />
          ))}
        </AnimatePresence>
        <div ref={bottom} />
      </div>

      <footer className={styles.footer}>
        {!empty && pageDocument && <div className={styles.chipsInline}>{docChip}</div>}
        {!user && chat.guestQuotaExceeded ? (
          <GuestQuotaCard />
        ) : (
          <>
            {!user && <GuestQuotaLine remaining={chat.guestQuotaRemaining} />}
            <Composer
              value={input}
              onChange={setInput}
              onSend={send}
              onStop={chat.stop}
              busy={chat.busy}
              awaiting={chat.awaitingReply}
              compact
              focusKey={focusKey}
            />
          </>
        )}
        {!user && (
          <p className={styles.guestNote}>
            <Link href="/login?next=/chat">Đăng nhập để lưu lịch sử trò chuyện</Link>. {GUEST_HANDOFF_NOTE}
          </p>
        )}
        {!empty && (
          <button type="button" className={styles.linkButton} onClick={w.newConversation}>
            Cuộc trò chuyện mới
          </button>
        )}
      </footer>
    </motion.div>
  );
}

function WidgetTurn({
  turn: t,
  pending,
  superseded,
  reduceMotion,
  onCite,
  onFeedback,
}: {
  turn: Turn;
  pending: boolean;
  superseded: boolean;
  reduceMotion: boolean;
  onCite: (c: Citation) => void;
  onFeedback: Parameters<typeof FeedbackBar>[0]["onChange"];
}) {
  const thinking = t.running && !t.answer && !t.error;
  const last = t.steps.length > 0 ? describeStep(t.steps[t.steps.length - 1]).title : null;
  const citations = t.answer?.citations ?? [];
  return (
    // Lượt mới trượt nhẹ lên; giảm chuyển động thì chỉ fade
    <motion.section
      className={styles.turn}
      initial={reduceMotion ? { opacity: 0 } : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
    >
      {t.text && (
        <div className={styles.userBubble}>
          {t.kind === "reply" && <span className={styles.replyTag}>Thông tin bổ sung</span>}
          {t.text}
        </div>
      )}
      <div className={styles.botBubble}>
        {thinking && (
          <div className={styles.thinking} role="status">
            <span className={styles.dots} aria-hidden="true">
              <i />
              <i />
              <i />
            </span>
            <span>{last ? `${last}…` : "Đang phân tích câu hỏi…"}</span>
          </div>
        )}
        {t.answer && (
          <AnswerView
            answer={t.answer}
            onCite={(index) => citations[index] && onCite(citations[index])}
            pending={pending}
            superseded={superseded}
          />
        )}
        {citations.length > 0 && (
          <div className={styles.citations}>
            {citations.map((c, i) => (
              <Link key={`${c.passage_id}-${i}`} href={citationHref(c)} className={styles.citeChip}>
                {citationLabel(c, i)}
              </Link>
            ))}
          </div>
        )}
        {t.answer?.answer_id != null && t.answer.session_id && (
          <FeedbackBar
            answerId={t.answer.answer_id}
            sessionId={t.answer.session_id}
            feedback={t.feedback ?? null}
            onChange={onFeedback}
          />
        )}
        {t.error && <p className="error">{t.error}</p>}
        {!t.running && !t.answer && !t.error && (
          <p className="muted small">Lượt này chưa có câu trả lời. Bạn có thể hỏi lại.</p>
        )}
      </div>
    </motion.section>
  );
}
