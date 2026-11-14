// Chuyển lịch sử hội thoại lưu ở backend (GET /conversations/{id}) thành các lượt hiển thị.

import type { Answer, AnswerFeedback, Message, StepEvent } from "./types.ts";

export interface Turn {
  id: number;
  // "reply": câu người dùng trả lời cho câu hỏi lại của hệ thống (gửi vào /resume/stream)
  kind: "ask" | "reply";
  text: string;
  steps: StepEvent[];
  answer?: Answer;
  // Đánh giá người dùng đã gửi cho câu trả lời này
  feedback?: AnswerFeedback | null;
  error?: string;
  running: boolean;
}

// Lượt trả lời không có `answer` (chỉ gặp khi dữ liệu được ghi tay): hiện chữ trơn
function plainAnswer(content: string): Answer {
  return {
    session_id: "",
    outcome: null,
    awaiting_reply: false,
    final_answer: content,
    clarify_question: null,
    citations: [],
    warnings: [],
    related_docs: [],
    latency_ms: 0,
  };
}

// Ghép mỗi lượt người dùng với lượt trả lời ngay sau nó. Lượt người dùng đứng sau một câu trả lời
// có `awaiting_reply` là câu bổ sung cho câu hỏi lại.
export function turnsFromMessages(messages: readonly Message[]): Turn[] {
  const turns: Turn[] = [];
  let awaiting = false;
  for (const m of messages) {
    if (m.role === "user") {
      turns.push({
        id: turns.length + 1,
        kind: awaiting ? "reply" : "ask",
        text: m.content,
        steps: [],
        running: false,
      });
      continue;
    }
    const answer = m.answer ?? plainAnswer(m.content);
    const last = turns[turns.length - 1];
    const feedback = m.feedback ?? null;
    if (last && !last.answer) Object.assign(last, { answer, feedback });
    else {
      turns.push({
        id: turns.length + 1,
        kind: "ask",
        text: "",
        steps: [],
        answer,
        feedback,
        running: false,
      });
    }
    awaiting = answer.awaiting_reply;
  }
  return turns;
}

// Hội thoại có đang chờ người dùng bổ sung không: theo lượt trả lời cuối cùng
export function isAwaiting(messages: readonly Message[]): boolean {
  for (let i = messages.length - 1; i >= 0; i--) {
    if (messages[i].role === "assistant") return messages[i].answer?.awaiting_reply ?? false;
  }
  return false;
}

// Id cho hội thoại mới: 32 ký tự hex ngẫu nhiên, khớp SESSION_ID_PATTERN của backend. Không dùng
// crypto.randomUUID vì hàm đó chỉ có trên HTTPS hoặc localhost, mở giao diện qua IP mạng LAN sẽ lỗi.
export function newSessionId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}
