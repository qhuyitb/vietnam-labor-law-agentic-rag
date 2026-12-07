"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  ApiFailure,
  deleteConversation,
  errorMessage,
  getConversation,
  listConversations,
  renameConversation,
} from "@/lib/api.ts";
import { isAwaiting, turnsFromMessages, type Turn } from "@/lib/conversation.ts";
import { groupConversations } from "@/lib/history.ts";
import { describeStep } from "@/lib/steps.ts";
import type { AnswerFeedback, ConversationSummary, User } from "@/lib/types.ts";

import { AnswerView } from "../AnswerView";
import { StepList } from "../StepList";
import { CitationPanel } from "./CitationPanel";
import { Composer } from "./Composer";
import { ConfirmDialog } from "./ConfirmDialog";
import { FeedbackBar } from "./FeedbackBar";
import { Mascot } from "../widget/Mascot";
import { BookIcon, MenuIcon } from "./icons";
import { Sidebar } from "./Sidebar";
import { GuestQuotaCard, GuestQuotaLine } from "./GuestQuota";
import { useChat } from "./useChat";

const NEW_TITLE = "Cuộc trò chuyện mới";

interface PanelState {
  open: boolean;
  // Lượt có trích dẫn đang xem; null là lượt có trích dẫn gần nhất
  turnId: number | null;
  index: number | null;
}

const CLOSED: PanelState = { open: false, turnId: null, index: null };

// Màn hình hỏi đáp ba cột: thanh bên (lịch sử, tài khoản), khung chat, panel căn cứ pháp lý.
// Trang cha đặt `key` theo người dùng nên đăng nhập/đăng xuất là dựng lại từ đầu.
export function ChatApp({
  user,
  initialQuestion = null,
  initialConversation = null,
}: {
  user: User | null;
  // Câu hỏi gõ ở trang chủ (`/chat?q=`): gửi ngay một lần khi mở trang
  initialQuestion?: string | null;
  // Hội thoại cần mở ngay (`/chat?c=<id>`, nút "Mở rộng" của cửa sổ chat nhỏ, #160); chỉ với tài khoản
  initialConversation?: string | null;
}) {
  const router = useRouter();
  const askedInitial = useRef(false);
  const [input, setInput] = useState("");
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [listError, setListError] = useState<string | null>(null);
  const [opening, setOpening] = useState<string | null>(null);
  const [panel, setPanel] = useState<PanelState>(CLOSED);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  // cuộc trò chuyện đang chờ xác nhận xóa (hộp ConfirmDialog), và cờ đang gọi API xóa
  const [pendingDelete, setPendingDelete] = useState<ConversationSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);

  const refreshList = useCallback(async () => {
    if (!user) return;
    try {
      setConversations((await listConversations()).items);
      setListError(null);
    } catch (e) {
      setListError(errorMessage(e));
    }
  }, [user]);

  useEffect(() => {
    // Hẹn sang lượt sau: setState của refreshList không chạy đồng bộ trong thân effect
    const timer = setTimeout(() => void refreshList(), 0);
    return () => clearTimeout(timer);
  }, [refreshList]);

  // Panel đang mở thì chuyển sang trích dẫn của câu trả lời mới. Câu hỏi lỗi của tài khoản vẫn được
  // lưu, nên lượt nào xong (thành công hay lỗi) cũng tải lại danh sách để hội thoại hiện ra.
  const onAnswer = useCallback(
    () => setPanel((p) => (p.open ? { open: true, turnId: null, index: null } : p)),
    [],
  );
  const onSettled = useCallback(() => void refreshList(), [refreshList]);
  // Khách: hội thoại đang mở giữ trong sessionStorage, dùng chung với cửa sổ chat nhỏ (#160)
  const chat = useChat({ onAnswer, onSettled, guest: !user });
  const { turns, sessionId, awaitingReply, busy } = chat;
  const openedInitial = useRef(false);

  function send(text: string) {
    setInput("");
    void chat.send(text);
  }

  // Gửi câu hỏi từ trang chủ. Hẹn sang lượt sau (setTimeout) để lần dựng thử của StrictMode, vốn
  // gỡ component ngay và hủy request đang chạy, không nuốt mất câu hỏi. Xóa `?q` khỏi địa chỉ để
  // tải lại trang không gửi lại.
  useEffect(() => {
    if (!initialQuestion || askedInitial.current) return;
    const timer = setTimeout(() => {
      askedInitial.current = true;
      router.replace("/chat");
      send(initialQuestion);
    }, 0);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ chạy theo câu hỏi ban đầu
  }, [initialQuestion]);

  // `/chat?c=<id>`: mở đúng hội thoại của tài khoản khi tải trang hoặc bấm "Mở rộng" từ widget
  useEffect(() => {
    if (!initialConversation || !user || openedInitial.current) return;
    const timer = setTimeout(() => {
      openedInitial.current = true;
      void open(initialConversation);
    }, 0);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ chạy theo hội thoại ban đầu
  }, [initialConversation, user]);

  // Tài khoản đã đăng nhập: giữ `?c=<sessionId>` trên thanh địa chỉ để F5 không nhảy sang hội thoại mới
  useEffect(() => {
    if (!user || typeof window === "undefined") return;
    if (initialConversation && !openedInitial.current) return;
    const target = sessionId && turns.length > 0 ? `/chat?c=${encodeURIComponent(sessionId)}` : "/chat";
    const current = window.location.pathname + window.location.search;
    if (current !== target) window.history.replaceState(null, "", target);
  }, [user, sessionId, turns.length, initialConversation]);

  // Cuộn xuống cuối khi có lượt mới hoặc bước mới
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [turns]);

  const groups = useMemo(() => groupConversations(conversations), [conversations]);
  const title =
    conversations.find((c) => c.id === sessionId)?.title ?? (turns[0]?.text || NEW_TITLE);

  // Trích dẫn đang hiện trong panel: của lượt được chọn, hoặc lượt có trích dẫn gần nhất
  const panelTurn =
    turns.find((t) => t.id === panel.turnId) ??
    [...turns].reverse().find((t) => (t.answer?.citations.length ?? 0) > 0);
  const panelCitations = panelTurn?.answer?.citations ?? [];

  function newConversation() {
    chat.reset();
    setInput("");
    setPanel(CLOSED);
    setSidebarOpen(false);
  }

  async function open(id: string) {
    if (busy || id === sessionId) return setSidebarOpen(false);
    setOpening(id);
    try {
      const detail = await getConversation(id);
      chat.hydrate({
        sessionId: detail.id,
        turns: turnsFromMessages(detail.messages),
        awaitingReply: isAwaiting(detail.messages),
      });
      setInput("");
      setPanel((p) => ({ open: p.open, turnId: null, index: null }));
      setListError(null);
      setSidebarOpen(false);
    } catch (e) {
      setListError(errorMessage(e));
      if (e instanceof ApiFailure && e.error.status === 404) void refreshList();
    } finally {
      setOpening(null);
    }
  }

  async function rename(c: ConversationSummary, newTitle: string): Promise<boolean> {
    try {
      const updated = await renameConversation(c.id, newTitle);
      setConversations((all) => all.map((x) => (x.id === c.id ? { ...x, title: updated.title } : x)));
      setListError(null);
      return true;
    } catch (e) {
      setListError(errorMessage(e));
      return false;
    }
  }

  // Bấm thùng rác: mở hộp xác nhận; xóa thật khi bấm "Xóa" trong hộp
  function remove(c: ConversationSummary) {
    setPendingDelete(c);
  }

  async function confirmRemove() {
    const c = pendingDelete;
    if (!c) return;
    setDeleting(true);
    try {
      await deleteConversation(c.id);
      if (c.id === sessionId) newConversation();
      setConversations((all) => all.filter((x) => x.id !== c.id));
    } catch (e) {
      setListError(errorMessage(e));
    } finally {
      setDeleting(false);
      setPendingDelete(null);
    }
  }

  const cite = (turnId: number) => (index: number) =>
    setPanel({ open: true, turnId, index });

  return (
    <div className={panel.open ? "app-shell with-panel" : "app-shell"}>
      <Sidebar
        user={user}
        groups={groups}
        activeId={sessionId}
        busy={busy}
        opening={opening}
        error={listError}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        onNew={newConversation}
        onOpen={(id) => void open(id)}
        onRename={rename}
        onDelete={(c) => void remove(c)}
      />
      {sidebarOpen && <div className="scrim only-mobile" onClick={() => setSidebarOpen(false)} />}

      {/* Chưa có tin nhắn: ô nhập nằm ngay dưới lời chào cho cân (is-empty); gửi câu đầu thì về đáy */}
      <section className={turns.length === 0 ? "chat-main is-empty" : "chat-main"}>
        <header className="chat-header">
          <button
            type="button"
            className="icon-button only-mobile"
            onClick={() => setSidebarOpen(true)}
            aria-label="Mở lịch sử hội thoại"
          >
            <MenuIcon />
          </button>
          <h1 className="chat-title" title={title}>
            {title}
          </h1>
          <button
            type="button"
            className={panel.open ? "panel-toggle active" : "panel-toggle"}
            onClick={() => setPanel((p) => ({ ...p, open: !p.open }))}
            aria-pressed={panel.open}
          >
            <BookIcon />
            <span className="hide-narrow">Căn cứ pháp lý</span>
            {panelCitations.length > 0 && <span className="count">{panelCitations.length}</span>}
          </button>
        </header>

        <div className="messages" aria-live="polite">
          <div className="messages-inner">
            {turns.length === 0 && <Welcome name={user?.display_name} onPick={setInput} />}
            {turns.map((t, i) => (
              <TurnView
                key={t.id}
                turn={t}
                onCite={cite(t.id)}
                onFeedback={(feedback) => chat.setFeedback(t.id, feedback)}
                // Chỉ lượt cuối mới có thể là câu hệ thống đang chờ bổ sung
                pending={awaitingReply && i === turns.length - 1}
                superseded={i < turns.length - 1}
              />
            ))}
            <div ref={bottom} />
          </div>
        </div>

        <div className="composer-wrap">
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
                busy={busy}
                awaiting={awaitingReply}
              />
            </>
          )}
        </div>
      </section>

      {panel.open && (
        <CitationPanel
          citations={panelCitations}
          active={panel.index}
          onSelect={(index) => setPanel((p) => ({ ...p, turnId: panelTurn?.id ?? null, index }))}
          onClose={() => setPanel((p) => ({ ...p, open: false }))}
        />
      )}

      {pendingDelete && (
        <ConfirmDialog
          title="Xóa cuộc trò chuyện?"
          confirmLabel="Xóa"
          busyLabel="Đang xóa…"
          busy={deleting}
          onConfirm={() => void confirmRemove()}
          onCancel={() => setPendingDelete(null)}
        >
          <p className="confirm-subject">“{pendingDelete.title}”</p>
          <p className="muted">
            Toàn bộ câu hỏi và câu trả lời trong cuộc trò chuyện này sẽ bị xóa, không khôi phục được.
          </p>
        </ConfirmDialog>
      )}
    </div>
  );
}

function TurnView({
  turn: t,
  onCite,
  onFeedback,
  pending,
  superseded,
}: {
  turn: Turn;
  onCite: (index: number) => void;
  onFeedback: (f: AnswerFeedback | null) => void;
  pending: boolean;
  superseded: boolean;
}) {
  const thinking = t.running && !t.answer && !t.error;
  const lastStep = t.steps.length > 0 ? describeStep(t.steps[t.steps.length - 1]).title : null;
  // Thời điểm áp dụng do bước intake xác định; lượt mở lại từ lịch sử không có các bước thì để
  // undefined (không biết), không hiện thay vì đoán là "hiện hành"
  const intake = t.steps.find((s) => s.node === "intake");
  const asOf = intake && intake.node === "intake" ? intake.as_of : undefined;
  return (
    <section className="turn">
      {t.text && (
        <div className={`msg-user ${t.kind}`}>
          {t.kind === "reply" && <span className="reply-tag">Thông tin bổ sung</span>}
          {t.text}
        </div>
      )}
      <div className="msg-bot">
        <span className="bot-avatar" aria-hidden="true">
          <Mascot size={24} />
        </span>
        <div className="msg-bot-body">
          {thinking && (
            <div className="thinking" role="status">
              <span className="dots" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              <span>
                {t.kind === "reply"
                  ? "Agent đang tìm tiếp với thông tin bổ sung..."
                  : "Agent đang tìm kiếm văn bản pháp luật..."}
                {lastStep && <span className="muted small thinking-step">{lastStep}</span>}
              </span>
            </div>
          )}
          <StepList steps={t.steps} running={false} latencyMs={t.answer?.latency_ms} />
          {t.answer && (
            <AnswerView
              answer={t.answer}
              onCite={onCite}
              asOf={asOf}
              pending={pending}
              superseded={superseded}
            />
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
            <p className="muted">Lượt này chưa có câu trả lời (hệ thống lỗi hoặc đã dừng). Bạn có thể hỏi lại.</p>
          )}
        </div>
      </div>
    </section>
  );
}

const EXAMPLES = [
  "Thời gian thử việc tối đa đối với công việc cần trình độ cao đẳng trở lên là bao lâu?",
  "Làm thêm giờ vào ngày nghỉ lễ được trả lương thế nào?",
  "Người sử dụng lao động được đơn phương chấm dứt hợp đồng trong trường hợp nào?",
  "Mức lương tối thiểu vùng I hiện nay là bao nhiêu?",
];

function Welcome({ name, onPick }: { name?: string; onPick: (q: string) => void }) {
  return (
    <div className="welcome">
      {/* Robot của trợ lý, cùng hình với nút chatbot ở góc màn hình (lời chào vẫn gọi tên người dùng) */}
      <span className="welcome-icon" aria-hidden="true">
        <Mascot size={38} />
      </span>
      <h2>{name ? `Xin chào, ${name}` : "Hỏi đáp pháp luật lao động"}</h2>
      <p className="muted">
        Đặt câu hỏi về pháp luật lao động Việt Nam. Câu trả lời kèm căn cứ là Điều, Khoản của văn bản
        trong kho, bấm vào để xem đoạn luật gốc.
      </p>
      <div className="examples">
        {EXAMPLES.map((q) => (
          <button key={q} type="button" className="example" onClick={() => onPick(q)}>
            {q}
          </button>
        ))}
      </div>
    </div>
  );
}
