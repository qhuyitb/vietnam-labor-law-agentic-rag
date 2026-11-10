import assert from "node:assert/strict";
import { test } from "node:test";

import { isAwaiting, newSessionId, turnsFromMessages } from "./conversation.ts";
import type { Answer, Message } from "./types.ts";

function answer(patch: Partial<Answer>): Answer {
  return {
    session_id: "s1",
    outcome: "answered",
    awaiting_reply: false,
    final_answer: "trả lời",
    clarify_question: null,
    citations: [],
    warnings: [],
    related_docs: [],
    latency_ms: 1200,
    ...patch,
  };
}

let nextId = 1;
const user = (content: string): Message => ({
  id: nextId++,
  role: "user",
  content,
  answer: null,
  created_at: "2026-11-06T08:00:00",
});
const bot = (content: string, a: Answer | null): Message => ({
  id: nextId++,
  role: "assistant",
  content,
  answer: a,
  created_at: "2026-11-06T08:00:01",
});

test("ghép câu hỏi với câu trả lời ngay sau", () => {
  const turns = turnsFromMessages([
    user("Lương làm thêm giờ?"),
    bot("150%", answer({ final_answer: "150%" })),
    user("Ngày lễ thì sao?"),
    bot("300%", answer({ final_answer: "300%" })),
  ]);
  assert.deepEqual(
    turns.map((t) => [t.kind, t.text, t.answer?.final_answer, t.running]),
    [
      ["ask", "Lương làm thêm giờ?", "150%", false],
      ["ask", "Ngày lễ thì sao?", "300%", false],
    ],
  );
});

test("câu sau một câu hỏi lại là câu bổ sung", () => {
  const messages = [
    user("Tôi bị sa thải có được bồi thường?"),
    bot("Bạn làm ở đâu?", answer({ outcome: "clarify", awaiting_reply: true })),
    user("Công ty tư nhân"),
  ];
  assert.deepEqual(
    turnsFromMessages(messages).map((t) => t.kind),
    ["ask", "reply"],
  );
  // Câu bổ sung chưa có trả lời: lượt trả lời cuối vẫn là câu hỏi lại nên đang chờ
  assert.equal(isAwaiting(messages), true);
  assert.equal(isAwaiting([...messages, bot("Được", answer({ final_answer: "Được" }))]), false);
});

test("lượt trả lời không kèm Answer hiện chữ trơn, không nhãn", () => {
  const [turn] = turnsFromMessages([user("hỏi"), bot("chữ trơn", null)]);
  assert.equal(turn.answer?.final_answer, "chữ trơn");
  assert.equal(turn.answer?.outcome, null);
  assert.equal(isAwaiting([user("hỏi")]), false);
});

test("đánh giá đã gửi đi kèm lượt trả lời", () => {
  const feedback = {
    answer_id: 7,
    rating: "down" as const,
    reasons: ["outdated" as const],
    comment: null,
    updated_at: "2026-11-07T08:00:00",
  };
  const turns = turnsFromMessages([
    user("hỏi"),
    { ...bot("đáp", answer({ answer_id: 7 })), feedback },
    user("hỏi tiếp"),
    bot("đáp tiếp", answer({ answer_id: 8 })),
  ]);
  assert.deepEqual(
    turns.map((t) => [t.answer?.answer_id, t.feedback?.rating ?? null]),
    [
      [7, "down"],
      [8, null],
    ],
  );
});

test("câu hỏi bị ngắt giữa chừng thì không có câu trả lời", () => {
  const turns = turnsFromMessages([user("a"), user("b"), bot("B", answer({ final_answer: "B" }))]);
  assert.deepEqual(
    turns.map((t) => [t.text, t.answer?.final_answer]),
    [
      ["a", undefined],
      ["b", "B"],
    ],
  );
});

test("id hội thoại tự tạo khớp mẫu của backend và không trùng", () => {
  const ids = new Set(Array.from({ length: 100 }, () => newSessionId()));
  assert.equal(ids.size, 100);
  for (const id of ids) assert.match(id, /^[A-Za-z0-9_.:-]{1,64}$/);
});
